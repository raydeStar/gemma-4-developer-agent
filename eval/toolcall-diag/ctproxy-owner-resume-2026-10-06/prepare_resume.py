"""Prepare a separately authorized diagnostic; preserve every prior receipt."""
import ast
import hashlib
import json
import pathlib

ROOT = pathlib.Path(r'C:\Users\Ayric\Documents\Codex\2026-10-06\task')
OLD = ROOT / 'ctproxy-textonly-guarded-2026-10-06'
DEST = ROOT / 'ctproxy-owner-resume-2026-10-06'
NAME = DEST.name
DEADLINE = '2026-10-06T22:27:00+00:00'
INCLUSIVE = '2026-10-06T22:32:00+00:00'


def main():
    DEST.mkdir(exist_ok=False)
    prior = {}
    for folder, names in {
        'ctproxy-execution-2026-10-06': ['execution-report.md', 'bounded-task-clock.json', 'A1-bootstrap-warning-receipt.json'],
        'ctproxy-textonly-guarded-2026-10-06': ['report.md', 'launch-denial-receipt.json', 'bounded-task-clock.json', 'cumulative-cost-ledger.json'],
    }.items():
        for name in names:
            file = ROOT / folder / name
            prior[str(file)] = hashlib.sha256(file.read_bytes()).hexdigest()
    plan = {
        'label': 'CT-PROXY', 'started_utc_conservative': '2026-10-06T21:47:00+00:00',
        'evaluation_stop_utc': DEADLINE, 'inclusive_stop_utc': INCLUSIVE,
        'window_minutes_cap': 45, 'cleanup_reporting_reserve_minutes': 5,
        'authorization': 'Direct human owner request in current chat, subject to normal execution review. Prior denial retained. Stop on renewed denial; no alternative route.',
        'lane': 'model-capacity diagnostic; no candidate promotion',
        'hypothesis': 'The installed zero image/video limits omit vision weights and allow the retained compressed text checkpoint to become ready on Hope, optionally with bounded CPU weight offload after verified memory failure.',
        'GPU_only_attempts': 1, 'A2_offload_GiB_order': [4, 8],
        'A2_trigger': 'Actual CUDA OutOfMemoryError or explicit insufficient KV-cache memory error; no timeout/bootstrap inference.',
        'stop_rule': 'First readiness success; any non-memory failure, review denial, unexpected multimodal profiling, missing text weights, or deadline stops the load search.',
        'load_limit_seconds_per_attempt': 300, 'context': 17408,
        'groups': {'failure_originals': 7, 'derived_C01_system_substitutions': 5, 'clean_controls': 5},
        'context_origin': 'LOCAL-ONLY retained contexts; no hosted failure-frequency inference',
        'deviations': ['RTX4090 TP1 local base parity UNKNOWN', 'zero image/video limits text-only', 'eager execution', 'context 17408 versus starter 32768', 'offline one-token raw logprob observations versus starter served harness', 'prefix caching disabled for throughput isolation', 'A2 CPU weight offload only if invoked'],
        'dtype_note': 'bfloat16 is W4A16 activation dtype; checkpoint remains compressed-tensors W4A16, no uncompressed BF16 fallback',
        'prior_artifact_sha256': prior,
        'forbidden': ['GGUF', 'llama.cpp', 'MTP/speculation', 'FP8 KV', 'BF16 checkpoint fallback', 'task tool dispatch', 'graders', 'production edits', 'submissions', 'fingerprint execution'],
        'cleanup': 'Stop only owned process groups. Retain isolated overlay/cache/scripts/checkpoint/wheels for reuse.'
    }
    (DEST / 'plan.json').write_text(json.dumps(plan, indent=2))
    for name in ['setup_linux.py', 'cpu_checks.py', 'source_audit.py', 'runner.py', 'supervisor.py']:
        code = (OLD / name).read_text()
        code = code.replace('ctproxy-textonly-guarded-2026-10-06', NAME)
        code = code.replace('2026-10-06T21:39:33+00:00', DEADLINE)
        if name == 'runner.py':
            code = code.replace("    root = pathlib.Path(", "    offload = float(sys.argv[sys.argv.index('--offload')+1]) if '--offload' in sys.argv else 0\n    assert offload in (0, 4, 8)\n    root = pathlib.Path(")
            code = code.replace("cpu_offload_gb=0,", "cpu_offload_gb=offload,enable_prefix_caching=False,")
            code = code.replace("assert embedding.device.type == head.device.type == 'cuda'", "assert embedding.device.type in ('cuda','cpu') and head.device.type in ('cuda','cpu')")
            code = code.replace("p.device.type == 'cuda' for _, p in packed", "p.device.type in ('cuda','cpu') for _, p in packed")
            code = code.replace("missing_text_meta_parameters=", "text_parameter_devices={device:sum(p.numel() for _,p in params if p.device.type==device) for device in ('cpu','cuda')}, missing_text_meta_parameters=")
            code = code.replace("'viability':'NOT_RUN'", "'viability':'NOT_RUN','offload_GiB':offload")
            code = code.replace("            t=time.monotonic()\n            output=llm.generate([{'prompt_token_ids':prefix}]", "            t=time.monotonic()\n            prefill=llm.generate([{'prompt_token_ids':prefix}],SamplingParams(temperature=0,max_tokens=1,min_tokens=1,ignore_eos=True),use_tqdm=False)[0]\n            prefill_seconds=time.monotonic()-t\n            assert len(prefill.outputs[0].token_ids)==1\n            state['viability'].update(prefill_plus_first_token_seconds=prefill_seconds,prefill_input_tokens_per_second_approx=16384/prefill_seconds,prefix_cache_enabled=False)\n            emit(state)\n            t=time.monotonic()\n            output=llm.generate([{'prompt_token_ids':prefix}]")
            code = code.replace("prefill_decode_rates_separated='UNMEASURED',", "decode_1023_tokens_per_second_subtraction_estimate=1023/(elapsed-prefill_seconds) if elapsed>prefill_seconds else None, rate_limitations='Independent uncached same-prefix one-token and 1024-token calls; prefill includes first decode and API overhead; decode estimated by elapsed-time subtraction, not kernel timing.',")
        if name == 'supervisor.py':
            code = code.replace("    d=pathlib.Path(__file__).resolve().parent", "    import sys\n    parent=pathlib.Path(__file__).resolve().parent\n    offload=int(sys.argv[1])\n    assert offload in (0,4,8)\n    d=parent/('A1-gpu-only' if offload==0 else 'A2-offload-'+str(offload)+'GiB')\n    d.mkdir(exist_ok=False)")
            code = code.replace("(d/'CPU-checks-receipt.json')", "(parent/'CPU-checks-receipt.json')").replace("(d/'source-admission.json')", "(parent/'source-admission.json')").replace("(d/'runner.py')", "(parent/'runner.py')")
            code = code.replace("str(d/'runner.py')],", "str(parent/'runner.py'),'--offload',str(offload)],")
            code = code.replace("t-load_started>=180", "t-load_started>=300").replace('LOAD_PROFILE_180S_INTERRUPTED', 'LOAD_300S_INTERRUPTED')
            code = code.replace("'model_load_attempt_cap':1", "'model_load_attempt_cap':1,'offload_GiB':offload")
        ast.parse(code)
        (DEST / name).write_text(code)
    (DEST / 'prepared-script-sha256.json').write_text(json.dumps({p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in DEST.glob('*.py')},indent=2))
    print(json.dumps({'prepared':str(DEST),'evaluation_deadline':DEADLINE,'inclusive_deadline':INCLUSIVE,'prior_denial_preserved':True}))


if __name__ == '__main__':
    main()
