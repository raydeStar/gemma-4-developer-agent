"""Save the completed CT-PROXY ladder without starting a model or changing packages."""
import datetime
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import zipfile


def main():
    workspace = pathlib.Path(__file__).resolve().parent
    root = pathlib.Path(r'C:\Users\Ayric\Documents\Codex\2026-10-06\task')
    evidence = root / workspace.name
    linux_evidence = '/mnt/c/Users/Ayric/Documents/Codex/2026-10-06/task/' + workspace.name
    terminal = json.loads((evidence / 'ladder-terminal.json').read_text())
    plan = json.loads((evidence / 'plan.json').read_text())
    assert terminal['status'] == 'OFFLOAD_12_GiB_CEILING_WITHOUT_17408_READINESS'
    assert len(terminal['rungs']) == 7 and terminal['highest_ready_context'] is None
    wheel = next((root / 'ctproxy-runtime-2026-10-06/wheelhouse-v25').glob('vllm-0.19.1-*.whl'))
    with zipfile.ZipFile(wheel) as archive:
        member = 'vllm/v1/worker/utils.py'
        source_bytes = archive.read(member)
        startup_source_sha256 = hashlib.sha256(source_bytes).hexdigest()
        source = source_bytes.decode().splitlines()
        index = next(i for i, line in enumerate(source) if 'is less than desired GPU memory utilization' in line)
        selected = range(max(0, index - 23), min(len(source), index + 12))
        excerpt = 'Exact V25 wheel: ' + wheel.name + '\nMember: ' + member + '\n\n'
        excerpt += '\n'.join(f'{i + 1}: {source[i]}' for i in selected) + '\n'
        caller = archive.read('vllm/v1/worker/gpu_worker.py').decode().splitlines()
        caller_index = next(i for i, line in enumerate(caller) if 'self.requested_memory = request_memory(' in line)
        excerpt += '\nMember: vllm/v1/worker/gpu_worker.py\n\n'
        excerpt += '\n'.join(f'{i + 1}: {caller[i]}' for i in range(caller_index-12,caller_index+9)) + '\n'
        old_excerpt = workspace / 'V25-startup-reservation-source.txt'
        if old_excerpt.exists():
            shutil.copy2(old_excerpt, evidence / 'V25-memory-reporting-source.txt')
        (evidence / 'V25-startup-reservation-source.txt').write_text(excerpt, encoding='utf-8')
        mm_member = 'vllm/model_executor/models/gemma4_mm.py'
        mm_source = archive.read(mm_member).decode().splitlines()
        indexes = [i for i, line in enumerate(mm_source) if any(needle in line for needle in ('StageMissingLayer', 'get_limit_per_prompt', 'get_mm_mapping', 'vision_tower.', 'embed_vision.'))]
        selected_mm = sorted({j for i in indexes for j in range(max(0, i - 7), min(len(mm_source), i + 9))})
        (evidence / 'V25-text-only-source.txt').write_text('Exact V25 wheel: ' + wheel.name + '\nMember: ' + mm_member + '\n\n' + '\n'.join(f'{i + 1}: {mm_source[i]}' for i in selected_mm) + '\n', encoding='utf-8')

    # Inspection and signal-zero probes only. The butler starts no new engine.
    cleanup_code = '''import datetime, hashlib, json, os, pathlib, subprocess, sys
directory = pathlib.Path(sys.argv[1])
sys.dont_write_bytecode = True
sys.path.insert(0, str(directory))
import preflight, ladder_manager
preflight.verify(directory)
startup_source = pathlib.Path(sys.prefix)/'lib/python3.12/site-packages/vllm/v1/worker/utils.py'
assert hashlib.sha256(startup_source.read_bytes()).hexdigest() == sys.argv[2]
terminal = json.loads((directory/'ladder-terminal.json').read_text())
groups = []
for row in terminal['rungs']:
    receipt = json.loads((directory/row['name']/'terminal-receipt.json').read_text())
    pgid = receipt['owned_pgid']
    try:
        os.killpg(pgid, 0)
        absent = False
    except ProcessLookupError:
        absent = True
    groups.append({'name':row['name'],'pgid':pgid,'absent':absent})
assert all(row['absent'] for row in groups)
try:
    os.kill(terminal['owner_pid'], 0)
    manager_absent = False
except ProcessLookupError:
    manager_absent = True
assert manager_absent
gpu = ladder_manager.baseline_gpu()
overlay = pathlib.Path('/tmp/ctproxy-owner-resume-2026-10-06')
overlay_size = int(subprocess.run(['du','-sb',str(overlay)],capture_output=True,text=True,check=True).stdout.split()[0])
result = {'label':'CT-PROXY','at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'immutable_guard':'PASS','additional_startup_source_equal_exact_V25':'vllm/v1/worker/utils.py','owned_groups':groups,'manager_pid':terminal['owner_pid'],'manager_absent':manager_absent,'GPU':gpu,'overlay_retained':str(overlay),'overlay_logical_bytes':overlay_size,'signals_sent_during_final_check':0,'unrelated_processes_signaled':0,'new_model_loads_during_finalization':0}
(directory/'cleanup-confirmation.json').write_text(json.dumps(result,indent=2)+'\\n')
print(json.dumps({'immutable_guard':'PASS','all_owned_groups_absent':True,'manager_absent':True,'GPU_used_MiB':gpu['used_MiB'],'overlay_logical_bytes':overlay_size}))
'''
    result = subprocess.run(['wsl.exe', '-d', 'Ubuntu-22.04', '--', 'env', 'PYTHONDONTWRITEBYTECODE=1',
                             '/tmp/ctproxy-owner-resume-2026-10-06/env/bin/python', '-c', cleanup_code, linux_evidence, startup_source_sha256],
                            capture_output=True, text=True, timeout=55)
    assert result.returncode == 0, (result.stdout, result.stderr)
    cleanup = json.loads((evidence / 'cleanup-confirmation.json').read_text())
    rows = []
    for rung in terminal['rungs']:
        receipt = json.loads((evidence / rung['name'] / 'terminal-receipt.json').read_text())
        log = (evidence / rung['name'] / 'terminal.log').read_text()
        match = re.search(r'ValueError: Free memory on device cuda:0 \(([^\n]+)', log)
        assert match, rung['name']
        assert not receipt['ready'] and receipt['memory_failure'] and not receipt['actual_OOM_established']
        assert receipt['framework_reported_loading_GiB'] is None
        rows.append(dict(rung, baseline_MiB=receipt['baseline']['used_MiB'], achieved_context=None,
                         root_failure='ValueError: Free memory on device cuda:0 (' + match.group(1),
                         failure_stage='GPU_STARTUP_RESERVATION_BEFORE_WEIGHT_LOADING'))
    conflict_source = root / 'ctproxy-owner-resume-2026-10-06/overlay-pip-check.log'
    shutil.copy2(conflict_source, evidence / 'retained-overlay-pip-check.log')
    prior = json.loads((root / 'ctproxy-owner-resume-2026-10-06/cumulative-cost-ledger.json').read_text())
    now = datetime.datetime.now(datetime.timezone.utc)
    started = datetime.datetime.fromisoformat(plan['started_utc'])
    assert now < datetime.datetime.fromisoformat(plan['inclusive_deadline_utc'])
    ledger = {
        'label': 'CT-PROXY', 'window_started_utc': plan['started_utc'], 'reported_utc': now.isoformat(),
        'inclusive_deadline_utc': plan['inclusive_deadline_utc'], 'wall_seconds_through_report': (now-started).total_seconds(),
        'new_attempts': 7, 'new_GPU_constructor_supervision_seconds': sum(row['seconds'] for row in rows),
        'new_successful_weight_loads': 0, 'new_inference_requests': 0, 'cloud_launches': 0,
        'prior_ledger_verbatim': prior, 'prior_records_reset': False, 'monetary_cost': 'UNMEASURED',
    }
    (evidence / 'cumulative-cost-ledger.json').write_text(json.dumps(ledger, indent=2) + '\n')
    cohort_file = root / 'ctproxy-execution-2026-10-06/CT-rendered-cohort.json'
    cohort = json.loads(cohort_file.read_text())
    provenance = {
        'label': 'CT-PROXY', 'cohort_path': str(cohort_file),
        'cohort_sha256': hashlib.sha256(cohort_file.read_bytes()).hexdigest(),
        'template_sha256': '94899c0f917d93f6fe81c95744d1e8ddab2d21d39228d2e4aec1fb2a25bff413',
        'tokenizer_sha256': 'cc8d3a0ce36466ccc1278bf987df5f71db1719b9ca6b4118264f45cb627bfe0f',
        'source_status': 'LOCAL-ONLY', 'groups': plan['groups'], 'observed_rows': 0,
        'cohort_metadata': {key:value for key,value in cohort.items() if key != 'rows'},
        'rows': [{key:value for key,value in row.items() if key not in ('prompt', 'input_ids', 'rendered_prompt', 'messages')} for row in cohort['rows']],
    }
    # Preserve exact retained row provenance by reference; do not republish context bodies.
    (evidence / 'replay-not-run-provenance.json').write_text(json.dumps(provenance, indent=2) + '\n')
    report = {
        'label': 'CT-PROXY', 'status': terminal['status'], 'reported_utc': now.isoformat(),
        'completed': ['normal owner-authorized execution', 'CPU import/spawn checks', 'coverage hook removed',
                      'fresh checkpoint hashes and V25 precedence/source checks', 'seven guarded startup attempts',
                      'final immutable guard and owned-process cleanup'],
        'exact_failure': rows[0]['root_failure'], 'rungs': rows,
        'framework_startup_memory_GiB': {'free':22.45, 'total':23.99, 'requested_at_0_97':23.27},
        'actual_OOM_established': False, 'successful_checkpoint_weight_loads': 0, 'highest_ready_context': None,
        'offload_source_support': 'SUPPORTED_SOURCE_PATH', 'offload_runtime_readiness': 'UNPROVEN',
        'coverage_hook': 'REMOVED_ENTIRELY', 'text_only_static_source_admission': 'PASS',
        'text_only_runtime_inspection': 'NOT_REACHED', 'no_missing_text_weights_runtime_proof': 'NOT_REACHED',
        'groups': {key:{'retained':count,'scored':0,'status':'NOT_EXECUTED'} for key,count in plan['groups'].items()},
        'prefill_tokens_per_second': None, 'decode_tokens_per_second': None,
        'observed_peak_whole_device_MiB': max(row['NVML_peak_MiB'] for row in rows),
        'supported_context': None, 'episode_run': False, 'episode_estimate_seconds': None,
        'episode_token_arithmetic': {'turns':40,'thinking_per_turn':4096,'thinking_total':163840,
                                    'optional_answer_per_turn':1024,'thinking_plus_answers':204800,
                                    'hypothetical_input_per_turn':16384,'input_total':655360,
                                    'seconds_formula':'655360/P + 204800/D; P and D unmeasured; illustrative fixed-size turn assumption'},
        'deviations': plan['deviations'], 'cleanup': cleanup, 'accounting': ledger,
        'recommendation': 'STOP under fixed 0.97 reservation. A separately authorized lower reservation (e.g. starter 0.90) is the concrete next diagnostic; no readiness or offload viability promise.',
    }
    (evidence / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    def link(name, label=None):
        return f'[{label or name}](<{workspace / name}>)'
    table = '\n'.join(f"| {i+1} | {r['offload_GiB']} | 17,408 / none | {r['seconds']:.3f} | {r['baseline_MiB']:.0f} | {r['NVML_peak_MiB']:.0f} | not reached | startup memory rejection |" for i,r in enumerate(rows))
    owner_table = '\n'.join(f"| {r['offload_GiB']} | " + ', '.join(f"{owner['pid']} {owner['name'].split(chr(92))[-1]}" for owner in json.loads((evidence/r['name']/'terminal-receipt.json').read_text())['baseline']['Windows_owners']) + ' |' for r in rows)
    body = f'''# CT-PROXY load ladder — 2026-10-06

**Stopped at the authorized 12 GiB offload ceiling without readiness.** Seven attempts at configured context 17,408 all failed before checkpoint loading. The exact blocker was:

```
{rows[0]['root_failure']}
```

This is a verified startup memory-reservation error. It does not establish a CUDA OOM, an unsupported compressed-tensors offload path, a sysmem crawl, or an inadequate model context. The 97% setting requests 23.27 GiB while vLLM sees 22.45 GiB free of 23.99 GiB. Its check occurs during worker device initialization, before model construction/loading; offload cannot affect this check. See exact V25 {link('V25-startup-reservation-source.txt', 'startup-check source')} and per-rung terminal logs. All results are **CT-PROXY**; hosted exactness is not claimed.

## Completed stages and admission

- The direct owner run-through authorization executed normally. No renewed approval denial or manual approval prompt surfaced. The earlier delegated-approval denial remains unchanged and bound in the immutable-file guard. See {link('execution-authorization-receipt.json')}.
- The retained isolated overlay was reused. No installation or package modifications were made in this ladder. Its previous recreation followed the saved starter install procedure with V25 before the shared base. Fresh preflight verified all 41 V25 versions resolve from the isolated overlay, all eight checkpoint files by SHA-256 and size, and 13 installed vLLM source members against the exact V25 wheel. Critical pins remain vLLM 0.19.1, transformers 5.13.1, compressed-tensors 0.15.0.1, xgrammar 0.2.5.post1. Shared base metadata/records, prior receipts, parsers, scripts, plan and cohort passed the final immutable guard. The local Torch 2.10.0+cu128/base environment has unproven Kaggle parity. See {link('preflight-receipt.json')} and {link('immutable-files.json')}.
- **Coverage option: removed entirely.** The default V25 worker/loader has no diagnostic load hook. The postprocessed inspection returns names, booleans, numeric counts, shapes, dtype/device strings and containers of that metadata; it retains no parameter/tensor references. Its temporary loop reference is deleted. This inspection was never reached; removal cannot be assigned a causal memory benefit from these attempts. See {link('runner.py')}.
- The main guard, empty CPU import and synthetic spawn passed. Only the parent constructed the synthetic launcher; spawned children performed zero startup calls and zero receipt writes. Actual ladder receipts came from the sole manager; runners emitted events. See {link('CPU-checks-receipt.json')}.
- Installed-source inspection confirms zero image/video limits route vision tower/projection construction to `StageMissingLayer` and skip the corresponding checkpoint prefixes while retaining the text model path. Exact checkpoint hashes establish artifact completeness; the required post-load inspection for text parameters, meta tensors and vision exclusion was **not reached**. The older 360 apparent missing attention scale/zero-point placeholders were adjudicated separately as temporary initialized/deleted parameters, not demonstrated missing checkpoint text weights. See {link('V25-text-only-source.txt')} and the unchanged prior weight-coverage adjudication.

## Offload support source citation

The exact vLLM 0.19.1 wheel provides a source-supported `cpu_offload_gb` path for this quantized model. Gemma4 passes `quant_config` into layers; layer construction wraps modules with the selected offloader. Positive `cpu_offload_gb` selects UVA, whose budget is `gb * 1024**3`; its generic parameter handling has a functional-call fallback. Quantized weight postprocessing uses a device-loading context that moves CPU-offloaded parameters onto the GPU for repacking, then restores CPU/UVA placement. The W4A16 scheme invokes its quantized kernel postprocessing. No incompatible-model prohibition was found in that inspected path. This is source support, **not demonstrated runtime W4A16 readiness**: none of the attempts reached weights or offloader execution.

Sources are retained exact-wheel excerpts with original source line numbers: {link('vllm__model_executor__models__gemma4.py__full.txt', 'Gemma4 947–956')}, {link('vllm__model_executor__models__utils.py__full.txt', 'make_layers 626–658')}, {link('vllm__model_executor__offloader__base.py.txt', 'offloader selection 114–148')}, {link('vllm__model_executor__offloader__uva.py.txt', 'UVA handling 24–29 and 67–133')}, {link('vllm__model_executor__model_loader__utils.py.txt', 'quantization context 98–107')}, {link('vllm__model_executor__model_loader__utils.py__full.txt', 'restore placement 126–168')}, {link('vllm__model_executor__layers__quantization__compressed_tensors__schemes__compressed_tensors_wNa16.py__full.txt', 'W4A16 kernel 220–228')}.

## Per-rung results

Every rung used image/video limits zero, eager execution, one sequence, prefix caching disabled, chunked prefill enabled with 2,048-token batches, GPU utilization 0.97, speculation off, default auto KV dtype, unchanged compressed W4A16 checkpoint, TP=1, and retained LoRA settings (8/rank128). All initialization guards were 900 seconds. No guard timed out; the 5-minute operational crawl condition was never triggered. CPU offload values are GiB by vLLM's argument implementation.

| Rung | Offload GiB | Configured / achieved context | Seconds | Baseline MiB | NVML peak MiB | Framework weight-load GiB | Outcome |
|---|---:|---|---:|---:|---:|---|---|
{table}

NVML peaks are whole-device observations sampled about every two seconds, including display/background usage; they are not framework allocation or exact continuous peaks. Framework startup free/total/requested GiB are 22.45/23.99/23.27 in every terminal log. Framework weight-load allocation was unavailable because weight loading never began. Exact durations and full sampled telemetry are in each terminal receipt and {link('report.json')}.

Each baseline recorded Linux compute processes (empty) and Windows GPU owners. WDDM reports owner resident MiB as N/A; no exact per-process physical residency was inferred. The owner list by offload rung follows; full paths/table snapshots are in each baseline receipt.

| Offload GiB | GPU owners: PID and process |
|---:|---|
{owner_table}

The pre-launch Windows process-memory counter snapshot listed Explorer 174.70 MiB, Claude 54.75 MiB, Discord 18.67 MiB and Docker Desktop GUI 18.66 MiB, apart from ChatGPT 103.41 MiB and system/display processes. Those counters do not reconcile with physical NVML memory and cannot be added as resident VRAM. The DWM counter's 1,744.73 MiB is particularly unsuitable for that inference. No apps were closed or killed. See {link('display-memory-owner-snapshot.json')}.

## Replay, throughput and context

| Retained group | Scored | Result |
|---|---:|---|
| Seven failure originals | 0 / 7 | not executed |
| Five derived C01 prompt substitutions | 0 / 5 | not executed |
| Five clean controls | 0 / 5 | not executed |

The 32,768-context stage, raw top-20 logprob replay, prefill/decode probes and 16,384-input/1,024-output probe were not reached. No readiness or supported context was established. There are no measured tokens/sec or episode-time estimates. The frozen replay remains grouped and referenced by exact token/context/template provenance; its sources are LOCAL-ONLY and support no hosted failure-frequency inference. Cohort SHA-256 `{plan['cohort_sha256']}`, template `{provenance['template_sha256']}`, tokenizer `{provenance['tokenizer_sha256']}`. See {link('replay-not-run-provenance.json')}.

No episode ran. Forty turns at a 4,096-token thinking budget represent 163,840 thinking tokens. Adding 1,024 answer tokens per turn gives 204,800 generated tokens. A hypothetical fixed 16,384-token input at every turn totals 655,360 input tokens, yielding the illustrative time formula `655360/P + 204800/D` seconds, where P and D are measured prefill/decode rates. Both are unknown; context growth and offload transfer overhead are also unknown, so this is token arithmetic, not a viability estimate.

## Named starter deviations and dependency conflicts

Deviations: local RTX4090/WSL/TP1 with shared local base of unproven hosted parity; text-only limits; eager execution; utilization 0.97 instead of starter 0.90; prefix caching disabled; configured 17,408 context before any 32,768 readiness; CPU weight-offload settings on A2. The planned replay used offline raw next-token observations with one-token outputs instead of the served tool/harness flow. Starter Gemma4 tool/reasoning parser sources were preserved and CPU imported. Retained temperature 0.2/top_p0.95 and LOCAL-ONLY top_k64/seed0 provenance remain explicitly distinguished in plan.json; sampling was never reached.

**Chunked prefill at 2,048 tokens is recorded as the owner-designated negligible deviation.** Its actual performance impact remains unmeasured. There is no numerical equivalence claim.

The retained isolated installation has dependency conflicts; no pins were changed to repair them. Full previous `pip check` output is preserved in {link('retained-overlay-pip-check.log')}: xgrammar requires transformers<5 but V25 pins5.13.1; google-genai/google-adk have websocket, MCP, OpenTelemetry and Starlette version conflicts; several hosted/dispatch/evaluation extras are absent. No task dispatch or grader was used. Runtime compatibility beyond the reached startup check remains unknown.

## Accounting, cleanup and recommendation

Window began conservatively {plan['started_utc']}; report saved {now.isoformat()}, {(now-started).total_seconds()/60:.2f} minutes later, below the inclusive two-hour deadline {plan['inclusive_deadline_utc']}. Seven GPU constructor attempts total {ledger['new_GPU_constructor_supervision_seconds']:.6f} seconds of supervised attempt time. Successful weight loads and inference requests: zero. The previous ledger and all previous failures, clocks and denial receipts remain separate and unchanged; no accounting was reset. See {link('cumulative-cost-ledger.json')}.

All seven owned process groups and the manager were confirmed absent. Final physical GPU usage was {cleanup['GPU']['used_MiB']:.0f} MiB at {cleanup['at_utc']}; Linux compute-process query was empty. Final immutable guard passed. No unrelated processes were signaled. The reusable overlay `{cleanup['overlay_retained']}` remains ({cleanup['overlay_logical_bytes']:,} logical bytes), with checkpoint, wheels, scripts and receipts retained. See {link('cleanup-confirmation.json')}.

**Recommendation: stop with the fixed 0.97 setting.** A separately authorized lower reservation, such as the retained starter 0.90, is the concrete next diagnostic because it would address this startup check; it would not establish model or offload viability by itself. No utilization flag was relaxed, no ceiling exceeded, and no Kaggle submission or production change was made. The butler has kept every receipt; the GPU has supplied no model answer.
'''
    (evidence / 'report.md').write_text(body, encoding='utf-8')
    shutil.copy2(pathlib.Path(__file__), evidence / 'finalize_report.py')
    for source_file in evidence.rglob('*'):
        if source_file.is_file() and '__pycache__' not in source_file.parts:
            target = workspace / source_file.relative_to(evidence)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_file, target)
    manifest = []
    for file in sorted(workspace.rglob('*')):
        if file.is_file() and file.name != 'artifact-copy-manifest.json' and '__pycache__' not in file.parts:
            retained = evidence / file.relative_to(workspace)
            if retained.exists():
                digest = hashlib.sha256(file.read_bytes()).hexdigest()
                assert digest == hashlib.sha256(retained.read_bytes()).hexdigest(), file
                manifest.append({'relative_path':str(file.relative_to(workspace)), 'bytes':file.stat().st_size, 'sha256':digest})
    finish = datetime.datetime.now(datetime.timezone.utc)
    assert finish < datetime.datetime.fromisoformat(plan['inclusive_deadline_utc'])
    copy_receipt = {'label':'CT-PROXY','finished_utc':finish.isoformat(),'inclusive_wall_seconds':(finish-started).total_seconds(),'files':manifest,'status':'ALL_ARTIFACT_COPIES_EQUAL'}
    for directory in (evidence, workspace):
        (directory / 'artifact-copy-manifest.json').write_text(json.dumps(copy_receipt,indent=2)+'\n')
    print(json.dumps({'status':report['status'],'report':str(workspace/'report.md'),'rungs':len(rows),'all_owned_groups_absent':True,'GPU_used_MiB':cleanup['GPU']['used_MiB'],'artifact_copies':len(manifest),'inclusive_wall_minutes':(finish-started).total_seconds()/60}))


if __name__ == '__main__':
    main()
