"""Frozen E04 neutral/candidate/repeat admission; no benchmark promotion."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

from e03_schema_render_probe import ROOT, sha
from gguf_speed_trial import save
from audit_patch_quality import patch_entries


def main():
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    output = ROOT / 'runs' / ('e04-required-args-' + stamp)
    output.mkdir()
    probes = ROOT / 'official/probes'
    sources = [Path(__file__), ROOT / 'E04-required-argument-discipline.md'] + [probes / name for name in
        ('e04_prompt_discipline_runner.py', 'e04_prompt_discipline_wsl.py', 'e03j_live_key_proxy.py',
         'e03j_forward_decoder.py', 'e03j_owned_process.py', 'e03i_offline_gate_audit.py',
         'e03_grammar_mask_canaries.py', 'e03_live_key_proxy.py',
         'e03_declared_key_grammar.py', 'e03_prefix_fidelity.py', 'http_capture_proxy.py',
         'audit_patch_quality.py', 'bench_ledger.py', 'gguf_speed_trial.py', 'e03_schema_render_probe.py')]
    sources += [ROOT / 'official/local-compat-bundle/e03i-live-key-source/tools/server' / name
                for name in ('server-common.cpp', 'server-context.cpp')]
    source_hashes = {str(path): sha(path) for path in sources}
    for path in sources:
        (output / path.name).write_bytes(path.read_bytes())
    schedule = [
        {'arm': 'neutral', 'submission': 'e0-neutral', 'trial': 1, 'task': 'fastapi_14482',
         'run_name': 'gguf-bench-e04-neutral-fastapi_14482-r1-' + stamp.lower()},
        {'arm': 'tool-discipline', 'submission': 'e04-required-args', 'trial': 2, 'task': 'fastapi_14482',
         'run_name': 'gguf-bench-e04-tool-discipline-fastapi_14482-r2-' + stamp.lower()},
        {'arm': 'tool-discipline', 'submission': 'e04-required-args', 'trial': 3, 'task': 'fastapi_14482',
         'run_name': 'gguf-bench-e04-tool-discipline-fastapi_14482-r3-' + stamp.lower()},
    ]
    pinned = [ROOT / 'benchmarks/dev-v2.json', ROOT / 'submissions/e0-neutral/agent.yaml',
              ROOT / 'submissions/e0-neutral/eval_config.yaml',
              ROOT / 'submissions/e04-required-args/agent.yaml',
              ROOT / 'submissions/e04-required-args/eval_config.yaml',
              ROOT / 'official/local-compat-bundle/e03i-live-key-runtime/llama-server-impl.dll']
    save(output / 'manifest.json', {'experiment': 'E04-required-argument-discipline', 'revision': 1,
        'lane': 'harness-capability', 'schedule': schedule, 'source_sha256': source_hashes,
        'pinned_sha256': {str(path): sha(path) for path in pinned},
        'repeat_admission': 'candidate strict pass and clean transport/arguments/patch guardrails',
        'promotion': False, 'security_workflows': False, 'kaggle_operations': False})
    receipt = {'status': 'running', 'rows': []}
    began = time.monotonic()
    print(f'Frozen task-screen receipts: {output}; no moving goalposts in the pantry.', flush=True)
    try:
        for item in schedule:
            if time.monotonic() - began > 720:
                receipt['status'] = 'partial-admission-budget'
                break
            if item['trial'] == 3 and not receipt['rows'][1]['candidate_gate_passed']:
                receipt['status'] = 'rejected-task-gate-no-repeat'
                break
            if any(sha(Path(path)) != digest for path, digest in source_hashes.items()):
                raise RuntimeError('Frozen implementation changed between arms')
            command = [sys.executable, str(probes / 'e04_prompt_discipline_runner.py'),
                '--arm', item['arm'], '--submission', item['submission'], '--trial', str(item['trial']),
                '--run-name', item['run_name']]
            print(f"Starting {item['trial']}: {item['arm']} on the frozen smoke task.", flush=True)
            save(output / f"{item['trial']}-command.json", command)
            with (output / f"{item['trial']}-launcher.log").open('w', encoding='utf-8') as log:
                process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                                           creationflags=subprocess.CREATE_NO_WINDOW)
                save(output / f"{item['trial']}-launcher-process.json", {'pid': process.pid})
                try:
                    exit_code = process.wait(timeout=820)
                except subprocess.TimeoutExpired:
                    owned_output = ROOT / 'runs' / item['run_name']
                    if owned_output.is_dir():
                        save(owned_output / 'fatal-contract.json', {'phase': 'screen-watchdog'})
                    process.wait(timeout=60)
                    raise
            arm_output = ROOT / 'runs' / item['run_name']
            arm_receipt = json.loads((arm_output / 'receipt.json').read_bytes())
            capture = arm_receipt.get('http_capture', {})
            transport_clean = (capture.get('requests', 0) == capture.get('records', -1)
                == capture.get('complete', -2) and not capture.get('contract_errors')
                and not capture.get('http_errors') and capture.get('model_calls', 0) > 0)
            if arm_receipt['outcome'] == 'infrastructure-or-contract-failure' or not transport_clean:
                receipt['rows'].append({**item, 'exit_code': exit_code, 'arm_receipt': arm_receipt})
                raise RuntimeError('Task infrastructure/transport contract failed; no further admission')
            result = arm_receipt['wsl']['result']
            strict = result['resolved'] is True and result['test_exit_code'] == 0 and not result.get('error')
            patch = arm_output / 'smoke/patches/fastapi_14482.patch'
            entries = patch_entries(patch) if patch.is_file() and patch.stat().st_size else []
            dirty = [entry for entry in entries if entry['tool_text_in_path'] or any(
                marker in entry['path'] for marker in ('<|', '<channel|>', '<tool_call|>'))]
            args_clean = not capture['argument_errors']
            row = {**item, 'exit_code': exit_code, 'strict_pass': strict,
                'argument_guard_passed': args_clean, 'patch_paths': entries, 'dirty_patch_paths': dirty,
                'transport_clean': transport_clean, 'patch_present': bool(entries),
                'candidate_gate_passed': strict and args_clean and not dirty and bool(entries),
                'result': result, 'run_elapsed_seconds': arm_receipt['elapsed_seconds'],
                'model_calls': capture['model_calls'], 'receipt_sha256': sha(arm_output / 'receipt.json')}
            receipt['rows'].append(row)
            save(output / 'receipt.json', receipt)
            print(json.dumps(row), flush=True)
        else:
            receipt['status'] = 'completed-task-control-repeat'
        receipt['disposition'] = ('task-qualified-for-disjoint-validation-only'
            if len(receipt['rows']) == 3 and all(row.get('candidate_gate_passed') for row in receipt['rows'][1:])
            else 'not-qualified-task-rescue')
    except Exception as error:
        receipt.update(status='infrastructure-or-contract-inconclusive', error=f'{type(error).__name__}: {error}')
    finally:
        receipt['elapsed_seconds'] = time.monotonic() - began
        save(output / 'receipt.json', receipt)
        print(json.dumps(receipt, indent=2), flush=True)
    if receipt['status'] == 'infrastructure-or-contract-inconclusive':
        raise SystemExit(1)


if __name__ == '__main__':
    main()
