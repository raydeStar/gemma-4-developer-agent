"""Metadata-only image platform and missing-image repository checks. No pulls."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import requests

ROOT=Path(__file__).resolve().parents[2]
ROSTER=ROOT/'eval/lora/recovery-review-20261012/prospective-roster'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_new(path,value):
    with path.open('x',encoding='utf-8') as stream:
        json.dump(value,stream,indent=2);stream.write('\n')


def read_metadata(url, *, headers=None, cap=1048576):
    with requests.get(url,headers=headers,timeout=40,stream=True) as response:
        response.raise_for_status()
        chunks,size=[],0
        for chunk in response.iter_content(65536):
            size+=len(chunk)
            if size>cap:raise ValueError('Metadata response exceeds cap')
            chunks.append(chunk)
    body=b''.join(chunks)
    return json.loads(body),hashlib.sha256(body).hexdigest()


def main():
    dest=ROSTER/'environment-metadata'
    dest.mkdir(exist_ok=False)
    roster=json.loads((ROSTER/'roster.json').read_text())
    images=json.loads((ROSTER/'image-identities/result.json').read_text())
    rows={r['instance_id']:r for r in roster['selected']}
    plan={'at_utc':datetime.now(timezone.utc).isoformat(),'roster_sha256':sha(ROSTER/'roster.json'),
          'images_sha256':sha(ROSTER/'image-identities/result.json'),'script_sha256':sha(Path(__file__)),
          'operations':'Thirteen image configuration JSONs (project only OS/arch/workdir/rootfs/env names), plus Git tree metadata at the three missing-image base commits. No layers, task bodies, patches, source bodies or containers.',
          'automatic_retry':False,'max_parallel':4,'timeout_seconds':40,'body_cap':1048576}
    write_new(dest/'plan.json',plan)
    token,_=read_metadata('https://auth.docker.io/token?service=registry.docker.io&scope=repository:aweaiteam/scaleswe:pull')
    authorization={'Authorization':'Bearer '+token['token']}

    def check(image):
        iid=image['instance_id'];row=rows[iid]
        result={'instance_id':iid}
        try:
            if image['state']=='MANIFEST_RESOLVED':
                config,digest=read_metadata('https://registry-1.docker.io/v2/aweaiteam/scaleswe/blobs/'+image['config_digest'],headers=authorization)
                if 'sha256:'+digest!=image['config_digest']:raise ValueError('Config digest mismatch')
                settings=config.get('config') or {}
                result.update(state='IMAGE_CONFIG_METADATA_RESOLVED',config_sha256=digest,
                    os=config.get('os'),architecture=config.get('architecture'),
                    working_dir=settings.get('WorkingDir'),declared_task_workdir=row['workdir'],
                    rootfs_diff_ids=config.get('rootfs',{}).get('diff_ids'),
                    environment_variable_names=sorted(v.split('=',1)[0] for v in settings.get('Env') or []),
                    linux_amd64=config.get('os')=='linux' and config.get('architecture')=='amd64')
            else:
                url='https://api.github.com/repos/'+row['repository']+'/git/trees/'+row['parent_commit']
                tree,digest=read_metadata(url,headers={'Accept':'application/vnd.github+json','User-Agent':'Gemma-collection-metadata-audit'})
                result.update(state='BASE_TREE_METADATA_RESOLVED_IMAGE_STILL_UNAVAILABLE',base_commit=row['parent_commit'],
                    api_url=url,body_sha256=digest,tree_sha=tree['sha'],truncated=tree.get('truncated'),
                    root_entries=[{k:e[k] for k in ('path','mode','type','sha') if k in e} for e in tree['tree']],
                    source_bodies_read=0,environment_reconstructed=False)
        except Exception as exc:
            result.update(state='ERROR',exception_type=type(exc).__name__,
                          http_status=getattr(getattr(exc,'response',None),'status_code',None))
        write_new(dest/(iid+'.json'),result)
        return result
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(check,images['rows']))
    summary={'at_utc':datetime.now(timezone.utc).isoformat(),'rows':results,
        'linux_amd64_images':sum(r.get('linux_amd64',False) for r in results),
        'missing_image_base_trees_resolved':sum(r['state']=='BASE_TREE_METADATA_RESOLVED_IMAGE_STILL_UNAVAILABLE' for r in results),
        'errors':sum(r['state']=='ERROR' for r in results),'image_layers_downloaded':0,'task_bodies_read':0,
        'containers_started':0,'environment_controls_passed':0,'campaign_launchable':False,'plan_sha256':sha(dest/'plan.json')}
    write_new(dest/'result.json',summary)
    print(json.dumps({k:summary[k] for k in ('linux_amd64_images','missing_image_base_trees_resolved','errors','campaign_launchable')}))
    for row in results:
        if 'root_entries' in row:
            print(json.dumps({'instance_id':row['instance_id'],'root_paths':[r['path'] for r in row['root_entries']]}))


if __name__=='__main__':main()
