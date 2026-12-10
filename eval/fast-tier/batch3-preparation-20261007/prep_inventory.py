"""Metadata-only disk and provenance inventory; no model calls or patch contents."""
import collections
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CONTRACT = pathlib.Path('C:/Users/Ayric/Documents/Codex/2026-10-05/task-2/gemma-eval-contract-2026-10-05')

def run(args):
    p = subprocess.run(args, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=180)
    if p.returncode:
        raise RuntimeError(str(args[:2]) + ':' + p.stderr[:500])
    return p.stdout

def save(name, value):
    with (HERE / name).open('x', encoding='utf-8') as f:
        json.dump(value, f, indent=2)

def windows_sizes(base):
    totals, largest = collections.Counter(), []
    for directory, dirs, files in os.walk(base, followlinks=False):
        dirs[:] = [d for d in dirs if not pathlib.Path(directory, d).is_symlink()]
        for name in files:
            p = pathlib.Path(directory, name)
            try:
                size = p.stat().st_size
            except OSError:
                continue
            key = str(p.relative_to(base).parts[0])
            totals[key] += size
            if size > 1024**3:
                largest.append({'path': str(p), 'logical_bytes': size})
    return {'path': str(base), 'by_child_logical_bytes': dict(totals.most_common()),
            'largest_files': sorted(largest, key=lambda r: -r['logical_bytes'])[:25]}

def main():
    docker_df = run(['docker', 'system', 'df', '-v'])
    (HERE / 'docker-df-before.txt').write_text(docker_df, encoding='utf-8')
    ids = run(['docker', 'image', 'ls', '-q', '--no-trunc']).split()
    images = []
    ids = sorted(set(ids))
    for pos in range(0, len(ids), 40):
        images += json.loads(run(['docker', 'image', 'inspect', *ids[pos:pos+40]]))
    images = [{'id': x['Id'], 'tags': x.get('RepoTags', []), 'digests': x.get('RepoDigests', []),
               'logical_bytes': x['Size'], 'labels': x['Config'].get('Labels', {}), 'created': x['Created']}
              for x in images]
    cids = run(['docker', 'ps', '-aq', '--no-trunc']).split()
    containers = json.loads(run(['docker', 'inspect', *cids])) if cids else []
    containers = [{'id': x['Id'], 'name': x['Name'], 'image_id': x['Image'],
                   'labels': x['Config'].get('Labels', {}), 'state': x['State']['Status']}
                  for x in containers]
    prior = json.loads((CONTRACT / 'eval/phase0/control-summary.json').read_text(encoding='utf-8'))
    regression = [{'instance_id': x['instance_id'], 'repo': x['repo'],
                   'sg_qualified': x['qualification_flags']['sg_qualified'],
                   'primary_qualified': not any(x['qualification_flags'][k] for k in ['infrastructure', 'oracle', 'divergent'])}
                  for x in prior['details'] if x['qualification_flags']['sg_qualified']]
    save('regression-plan.json', {'source': str(CONTRACT / 'eval/phase0/control-summary.json'),
          'tasks': regression, 'reason': 'All eight Swegemma-qualified tasks, including divergent/native cases; four burned tasks are control-only.'})
    manifests = list((ROOT / 'eval/fast-tier').glob('*/qualified-panel-manifest.json'))
    references = collections.defaultdict(list)
    for p in manifests:
        data = json.loads(p.read_text(encoding='utf-8'))
        for row in data.get('tasks', []):
            image = row.get('binding', {}).get('image_id')
            if image:
                references[image].append({'task': row['instance_id'], 'manifest': str(p)})
    for x in images:
        x['runner_references'] = references.get(x['id'], [])
        x['container_references'] = [c['id'] for c in containers if c['image_id'] == x['id']]
    save('docker-inventory.json', {'images': sorted(images, key=lambda x: -x['logical_bytes']), 'containers': containers})
    owned_containers = [c for c in containers if c['labels'] and 'gemma.fast_tier.batch' in c['labels']]
    owned_images = [x for x in images if x['labels'] and 'gemma.fast_tier.batch' in x['labels']]
    save('docker-prune-plan.json', {'runner_created_containers': owned_containers, 'runner_created_images': owned_images,
          'runner_referenced_registry_images': [x for x in images if x['runner_references']],
          'ownership_note': 'The runner pulls registry images, not builds. Mere use does not prove exclusive ownership or creation; unlabeled/pre-existing images are proposed only.'})
    linux = run(['wsl.exe', '-d', 'Ubuntu-22.04', '--', 'bash', '-lc',
        'du -B1 -s /tmp/ctproxy-owner-resume-2026-10-06 /home/raydestar/gemma4-fast-tier/data /home/raydestar/gemma4-recon/uv-cache /home/raydestar/.cache/uv /home/raydestar/.cache/huggingface /home/raydestar/.cache/torch; df -B1 /'])
    vhds = [pathlib.Path(os.environ['LOCALAPPDATA']) / 'Docker/wsl/disk/docker_data.vhdx',
            pathlib.Path(os.environ['LOCALAPPDATA']) / 'Packages/CanonicalGroupLimited.Ubuntu22.04LTS_79rhkp1fndgsc/LocalState/ext4.vhdx']
    save('disk-inventory.json', {'utc': dt.datetime.now(dt.timezone.utc).isoformat(),
        'C_free_bytes': shutil.disk_usage(ROOT).free, 'target_free_bytes': 30 * 1024**3,
        'vhdx_logical_bytes': {str(p): p.stat().st_size for p in vhds if p.exists()},
        'linux_du_and_df': linux, 'windows': [windows_sizes(ROOT / 'official'), windows_sizes(ROOT / 'eval/toolcall-diag'),
            windows_sizes(pathlib.Path(os.environ['LOCALAPPDATA']) / 'pip/Cache')],
        'other_drive': 'No other mounted filesystem drive observed; no move performed.'})
    print(json.dumps({'C_free_GiB': shutil.disk_usage(ROOT).free / 1024**3,
        'runner_created_images': len(owned_images), 'runner_created_containers': len(owned_containers),
        'runner_referenced_images': sum(bool(x['runner_references']) for x in images), 'regression_tasks': len(regression)}))

if __name__ == '__main__':
    main()
