"""Freeze and run one documented-context neutral parity control."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

from e03_schema_render_probe import ROOT, sha
from gguf_speed_trial import save


def main():
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    output = ROOT / 'runs' / ('e05-compaction-parity-' + stamp)
    output.mkdir()
    probes = ROOT / 'official/probes'
    sources = [Path(__file__), ROOT / 'E05-hosted-compaction-parity.md'] + [probes / name for name in
        ('e05_compaction_runner.py', 'e05_compaction_wsl.py', 'e05_compaction_eval.py',
         'e05_compaction_proxy.py', 'e03j_live_key_proxy.py', 'e03j_forward_decoder.py',
         'e03j_owned_process.py', 'e03i_offline_gate_audit.py', 'e03_grammar_mask_canaries.py',
         'e03_live_key_proxy.py', 'e03_declared_key_grammar.py', 'e03_prefix_fidelity.py',
         'http_capture_proxy.py', 'bench_ledger.py', 'gguf_speed_trial.py',
         'e03_schema_render_probe.py')]
    sources += [ROOT / 'official/local-compat-bundle/e03i-live-key-source/tools/server' / name
                for name in ('server-common.cpp', 'server-context.cpp')]
    source_hashes = {str(path): sha(path) for path in sources}
    for path in sources:
        (output / path.name).write_bytes(path.read_bytes())
    pinned = [ROOT / 'benchmarks/dev-v2.json', ROOT / 'submissions/e0-neutral/agent.yaml',
              ROOT / 'submissions/e0-neutral/eval_config.yaml',
              ROOT / 'official/local-compat-bundle/e03i-live-key-runtime/llama-server-impl.dll',
              ROOT / 'runs/gguf-bench-e04-neutral-fastapi_14482-r1-20260926t125357234400z/receipt.json']
    run_name = 'gguf-bench-e05-compaction-fastapi_14482-r1-' + stamp.lower()
    command = [sys.executable, str(probes / 'e05_compaction_runner.py'),
        '--arm', 'compaction-parity', '--submission', 'e0-neutral', '--trial', '1',
        '--run-name', run_name]
    save(output / 'manifest.json', {'experiment': 'E05-hosted-compaction-parity',
        'revision': 1, 'lane': 'harness-capability', 'task': 'fastapi_14482',
        'run_name': run_name, 'command': command, 'source_sha256': source_hashes,
        'pinned_sha256': {str(path): sha(path) for path in pinned},
        'hosted_documented_context': {'events_compaction': {'compaction_interval': 5,
            'overlap_size': 2, 'token_threshold': 14336, 'event_retention_size': 5},
            'context_cache': {'min_tokens': 2048, 'ttl_seconds': 1800, 'cache_intervals': 10}},
        'promotion': False, 'security_workflows': False, 'kaggle_operations': False})
    save(output / 'command.json', command)
    receipt = {'status': 'running', 'run_name': run_name}
    began = time.monotonic()
    print(f'Frozen E05 context-parity receipts: {output}', flush=True)
    try:
        with (output / 'launcher.log').open('w', encoding='utf-8') as log:
            process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW)
            save(output / 'launcher-process.json', {'pid': process.pid})
            try:
                exit_code = process.wait(timeout=820)
            except subprocess.TimeoutExpired:
                owned_output = ROOT / 'runs' / run_name
                if owned_output.is_dir():
                    save(owned_output / 'fatal-contract.json', {'phase': 'screen-watchdog'})
                process.wait(timeout=60)
                raise
        arm = json.loads((ROOT / 'runs' / run_name / 'receipt.json').read_bytes())
        capture = arm.get('http_capture', {})
        context = arm.get('context_evidence', {})
        result = arm.get('wsl', {}).get('result')
        qualified = (exit_code == 0 and arm.get('outcome') == 'one-task-completed'
            and capture.get('requests') == capture.get('records') == capture.get('complete')
            and not capture.get('contract_errors') and not capture.get('http_errors')
            and capture.get('summary_model_calls', 0) > 0
            and capture.get('max_prompt_tokens', 32769) <= 32768
            and context.get('compaction_events', 0) > 0
            and isinstance(result, dict) and result.get('instance_id') == 'fastapi_14482')
        receipt.update(status='context-parity-qualified' if qualified else 'qualification-failed',
            exit_code=exit_code, qualified=qualified, arm_receipt=arm,
            disposition=('qualified-for-separately-frozen-e04-revision-2' if qualified
                         else 'local-context-parity-not-qualified'))
        if not qualified:
            raise RuntimeError('E05 context-parity acceptance gate failed')
    except Exception as error:
        receipt.update(status='qualification-failed', qualified=False,
            disposition='local-context-parity-not-qualified',
            error=f'{type(error).__name__}: {error}')
    finally:
        receipt['sources_unchanged'] = all(sha(Path(path)) == digest
            for path, digest in source_hashes.items())
        receipt['elapsed_seconds'] = time.monotonic() - began
        save(output / 'receipt.json', receipt)
        print(json.dumps({key: receipt.get(key) for key in
            ('status', 'qualified', 'disposition', 'run_name', 'exit_code',
             'sources_unchanged', 'elapsed_seconds', 'error') if key in receipt}, indent=2), flush=True)
    if not receipt.get('qualified'):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
