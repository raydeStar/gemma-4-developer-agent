"""Prepare a loader-only repair; inference remains behind a fresh CPU gate."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import urllib.request

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
OLD = ROOT / 'eval/dev-loop/20261022-1640-retained-control'


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(8*1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()


def save(name, value):
    with (OUT/name).open('x', encoding='utf-8') as f:
        json.dump(value, f, indent=2)


def main():
    binding = json.loads((OLD/'source-binding.json').read_text())
    for name, record in binding.items():
        dest = OUT/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        assert not dest.exists()
        shutil.copyfile(ROOT/record['source'], dest)
        assert sha(dest) == record['sha256']
    for name in ['run_retained.py', 'preflight.py']:
        shutil.copyfile(OLD/name, OUT/name)
        binding[name] = {'source':(OLD/name).relative_to(ROOT).as_posix(), 'sha256':sha(OLD/name)}
    save('source-binding.json', binding)
    previous = json.loads((OLD/'adjudication.json').read_text())
    plan = json.loads((OLD/'continuation.json').read_text())
    plan.update(created_utc=datetime.now(timezone.utc).isoformat(),
        authority='User authorized fixing the draft loader and one frozen retained-source control if checks pass; backend unchanged.',
        prior_gpu_seconds_today=previous['owned_gpu_minutes_today']*60,
        execution_change='Only server loader allocation explicitly uses tensor-split 1 on the sole GPU; verbosity 4 records loading. Same model, draft, binary/DLLs, GPU layers, MTP, KV, context, sampling and frozen diagnostic. No repeat or backend switch.',
        max_server_launches=1, max_agent_episodes=1,
        fix_flags=['--tensor-split','1','-lv','4'])
    save('continuation.json', plan)
    launch = (OLD/'launch.py').read_text()
    launch = launch.replace("assert used < 4096", "assert used < 2048")
    launch = launch.replace("plan = load(OUT / 'continuation.json')", "plan = load(OUT / 'continuation.json')\n    assert load(OUT / 'loader-cpu-checks.json')['ready']\n    for rel, digest in load(OUT / 'loader-cpu-checks.json')['verified_backend_files'].items():\n        assert sha(ROOT / rel) == digest, rel\n    gpu_ids = subprocess.check_output(['nvidia-smi', '--query-gpu=index', '--format=csv,noheader,nounits'], text=True).splitlines()\n    assert gpu_ids == ['0'], 'Explicit split repair applies only to this single GPU'")
    launch = launch.replace("save(OUT / 'local-runtime.json', runtime)", "runtime['original_command'] = list(runtime['command'])\n    runtime['command'] = runtime['command'] + plan['fix_flags']\n    runtime['loader_fix'] = 'Explicit single-device split; same successful placement, bypasses zero-free-memory normalization'\n    save(OUT / 'local-runtime.json', runtime)")
    launch = launch.replace("observed = {'props': get('props'), 'v1/models': get('v1/models')}", "observed = {'props': get('props'), 'v1/models': get('v1/models')}\n        loaded = (OUT / 'local-server.log').read_text(errors='replace')\n        assert 'failed to load' not in loaded and 'model loaded' in loaded\n        assert 'offloaded 61/61 layers to GPU' in loaded and 'offloaded 5/5 layers to GPU' in loaded, 'Verify frozen target and draft GPU placement before inference'\n        save(OUT / 'loader-readiness.json', {'ready': True, 'target_gpu_layers': '61/61', 'draft_gpu_layers': '5/5', 'model_requests': 0})")
    (OUT/'launch.py').write_text(launch)
    source_dir = OUT/'upstream-source'
    source_dir.mkdir()
    sources = {}
    for rel in ['src/llama-model.cpp','common/speculative.cpp','common/arg.cpp']:
        url = 'https://raw.githubusercontent.com/ggml-org/llama.cpp/b11146/'+rel
        dest = source_dir/rel.replace('/','_')
        with urllib.request.urlopen(url, timeout=30) as response:
            dest.write_bytes(response.read())
        sources[rel] = {'url':url, 'path':dest.relative_to(ROOT).as_posix(), 'sha256':sha(dest)}
    save('loader-research.json', {'upstream_reports':['https://github.com/ggml-org/llama.cpp/issues/27454','https://github.com/ggml-org/llama.cpp/issues/28964'],
        'sources':sources, 'hypothesis':'Recorded failure is consistent with zero-free-memory normalization producing an out-of-range device index. Earlier failed run has no stack or at-load CUDA memory sample, so attribution remains probable, not directly proven.',
        'workaround':'Explicit tensor-split 1 is inherited by the draft and equals automatic normalized allocation on a healthy single-device system. No offload/context/MTP change.'})
    print('Loader repair prepared. One GPU needs no division of the kingdom.')


if __name__ == '__main__':
    main()
