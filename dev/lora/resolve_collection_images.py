"""Resolve only public container manifest metadata for the frozen 16-task roster."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/'eval/lora/recovery-review-20261012/prospective-roster'
REGISTRY = 'https://registry-1.docker.io/v2/aweaiteam/scaleswe/manifests/'
ACCEPT = ', '.join(['application/vnd.docker.distribution.manifest.v2+json',
                   'application/vnd.oci.image.manifest.v1+json',
                   'application/vnd.docker.distribution.manifest.list.v2+json',
                   'application/vnd.oci.image.index.v1+json'])


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_new(path, data):
    with path.open('x',encoding='utf-8') as stream:
        json.dump(data,stream,indent=2);stream.write('\n')


def main():
    roster = json.loads((OUT/'roster.json').read_text())
    assert roster['state']=='METADATA_ROSTER_FROZEN' and len(roster['selected'])==16
    dest = OUT/'image-identities'
    dest.mkdir(exist_ok=False)
    plan = {'at_utc':datetime.now(timezone.utc).isoformat(),'roster_sha256':sha(OUT/'roster.json'),
            'script_sha256':sha(Path(__file__)),'tasks':[r['instance_id'] for r in roster['selected']],
            'operations':'Anonymous Docker Hub token plus manifest GETs only; no configs, blobs, layers or Docker daemon.',
            'max_parallel':4,'timeout_seconds_per_get':40,'max_response_bytes':1048576,
            'automatic_retry':False,'platform':'linux/amd64'}
    write_new(dest/'plan.json',plan)
    with urllib.request.urlopen('https://auth.docker.io/token?service=registry.docker.io&scope=repository:aweaiteam/scaleswe:pull',timeout=40) as response:
        token=json.load(response)['token']

    def get_manifest(reference):
        request=urllib.request.Request(REGISTRY+reference,headers={'Accept':ACCEPT,'Authorization':'Bearer '+token})
        with urllib.request.urlopen(request,timeout=40) as response:
            body=response.read(1048577)
            if len(body)>1048576:raise ValueError('Manifest too large')
            digest='sha256:'+hashlib.sha256(body).hexdigest()
            if response.headers.get('Docker-Content-Digest') != digest:
                raise ValueError('Registry manifest digest mismatch')
        return json.loads(body),body,digest

    def resolve(row):
        iid=row['instance_id']
        try:
            manifest,body,digest=get_manifest(iid)
            index_digest=None
            if 'manifests' in manifest:
                index_digest=digest
                matches=[m for m in manifest['manifests'] if m.get('platform',{}).get('os')=='linux'
                         and m.get('platform',{}).get('architecture')=='amd64']
                if len(matches)!=1:raise ValueError('No unique linux/amd64 manifest')
                manifest,body,digest=get_manifest(matches[0]['digest'])
                if digest!=matches[0]['digest']:raise ValueError('Platform manifest digest mismatch')
            with (dest/(iid+'.manifest.json')).open('xb') as stream:stream.write(body)
            result={'instance_id':iid,'state':'MANIFEST_RESOLVED','tag':row['image_url'],
                    'image_digest':digest,'index_digest':index_digest,
                    'config_digest':manifest['config']['digest'],
                    'layers':[{'digest':r['digest'],'compressed_bytes':r['size']} for r in manifest['layers']],
                    'compressed_layer_bytes':sum(r['size'] for r in manifest['layers']),
                    'runtime_platform_verified':False,'layers_downloaded':False,'environment_verified':False}
        except Exception as exc:
            result={'instance_id':iid,'state':'ERROR','exception_type':type(exc).__name__,'error':str(exc)}
        write_new(dest/(iid+'.receipt.json'),result)
        return result

    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(resolve,roster['selected']))
    unique_layers={layer['digest']:layer['compressed_bytes'] for r in results for layer in r.get('layers',[])}
    receipt={'at_utc':datetime.now(timezone.utc).isoformat(),'rows':results,
             'resolved':sum(r['state']=='MANIFEST_RESOLVED' for r in results),'scheduled':len(results),
             'distinct_layer_compressed_bytes':sum(unique_layers.values()),
             'total_layer_compressed_bytes':sum(r.get('compressed_layer_bytes',0) for r in results),
             'installed_disk_bytes':'UNKNOWN: compressed manifest sizes do not establish installed space',
             'plan_sha256':sha(dest/'plan.json'),'model_calls':0,'images_pulled':0,
             'containers_started':0,'environment_controls_passed':0,'campaign_launchable':False}
    write_new(dest/'result.json',receipt)
    print(json.dumps({k:receipt[k] for k in ['resolved','scheduled','distinct_layer_compressed_bytes','images_pulled','campaign_launchable']}),flush=True)


if __name__=='__main__':
    main()
