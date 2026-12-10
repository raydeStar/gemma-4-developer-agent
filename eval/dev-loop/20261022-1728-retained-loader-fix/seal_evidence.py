"""Seal already-finished evidence and write the dated decision; CPU only."""
from datetime import datetime, timezone
import json
from common import OUT, ROOT, load, save, sha, members


def main():
    comparison = load(OUT/'comparison.json')
    retained = comparison['rows'][1]['metrics']
    assert retained['state'] == 'PASS' and retained['recovery_pass']
    assert retained['physical_model_calls'] == 7 and not retained['transport_errors']
    for rel,digest in load(OUT/'code-freeze.json').items():
        assert sha(ROOT/rel) == digest, rel
    for name,record in load(OUT/'source-binding.json').items():
        assert sha(OUT/name) == record['sha256'] == sha(ROOT/record['source']), name
    for name in ['20261022-1625-actual-compaction', '20261022-1640-retained-control']:
        prior = ROOT/'eval/dev-loop'/name
        for rel,digest in load(prior/'evidence-hashes.json').items():
            assert sha(prior/rel) == digest, str(prior/rel)
    plan = load(OUT/'plan.json')
    assert members(ROOT/plan['bundle']) == plan['bundle_members']
    assert members(ROOT/'submissions/v2-locator-activation-20261022') == plan['parked_candidate_members']
    assert members(OUT/'fixture') == plan['fixture_members']
    release = json.loads((OUT/'release-final.json').read_text(encoding='utf-8-sig'))
    assert not release['owned_alive'] and not release['listeners']
    runtime = load(OUT/'local-runtime.json')
    previous_runtime = load(ROOT/'eval/dev-loop/20261022-1625-actual-compaction/local-runtime.json')
    assert runtime['original_command'] == previous_runtime['command']
    assert runtime['command'] == previous_runtime['command']+['--tensor-split','1','-lv','4']
    previous_obs = load(ROOT/'eval/dev-loop/20261022-1625-actual-compaction/local-serving-observation.json')
    current_obs = load(OUT/'local-serving-observation.json')
    assert previous_obs['props']['default_generation_settings'] == current_obs['props']['default_generation_settings']
    model_log = (OUT/'local-server.log').read_text(encoding='utf-8', errors='replace')
    assert 'statistics        draft-mtp' in model_log and '#acc tokens =  1088' in model_log
    assert 'offloaded 61/61 layers to GPU' in model_log and 'offloaded 5/5 layers to GPU' in model_log
    # Timing is contaminated by desktop overlap; do not turn it into a speed claim.
    overlap = json.loads((OUT/'runtime-resource-events.jsonl').read_text(encoding='utf-8-sig'))
    save(OUT/'resource-overlap.json', {'observed_event':overlap, 'timing_comparison_valid':False,
        'first_prefill_seconds':86.6328, 'note':'Unreal started after initial GPU admission and overlapped the first model request. User paused it; it was absent at completion. No unrelated process was stopped. Do not attribute measured timing solely to the experimental condition.'})
    gpu_minutes = comparison['owned_gpu_minutes_today']
    remaining = comparison['remaining_gpu_minutes_today']
    report = f'''Retained-source control with loader repair — October 22, 2026

Result: RETAINED CONTROL PASS; COMPACTION CONTRIBUTION PLAUSIBLE
One previously missing retained-source episode ran, once. No agent retries,
server relaunches after allocation, second condition, full panel, cloud or Vertex.
The frozen fixture, agent bundle, episode/proxy/evaluator code and caps remained
unchanged. The earlier failed startup and compacted result are preserved.

Loader repair and proof
The b11146 source uses free-memory weights for default GPU splitting. At zero
free memory the sum is zero, producing NaN and an out-of-range device index.
This is a documented upstream failure matching the old draft-loader symptom:
https://github.com/ggml-org/llama.cpp/issues/27454
https://github.com/ggml-org/llama.cpp/issues/28964
The old log lacks a stack or CUDA free-memory sample at draft load, so that
historical root-cause attribution remains probable, not directly observed.
Exact tag source and hashes are saved in loader-research.json/upstream-source/.

The launcher now adds --tensor-split 1 and -lv 4. The former explicitly sets the
same single-GPU allocation produced by a healthy default calculation; the latter
only increases logging. No model, draft, quantization, executable/DLL, device,
GPU-layer count, KV type, context, MTP, thread count or sampling change was made.
58 backend/model file entries were checked; installed binaries and DLLs match
the original hashed release archives and the failed attempt's DLL snapshot.
A compiled CPU test reproduced the zero-free failure, proved explicit selection
safe, and matched healthy placement in 264 layer/free-memory comparisons.
Startup then loaded target 61/61 and draft 5/5 layers on CUDA0. Serving defaults
matched the prior run. Live MTP generated 1308 draft tokens and accepted 1088;
MTP was not disabled as a workaround. One successful startup does not prove that
all future loader failures are eliminated.

The first CPU source scan hit Windows default encoding; UTF-8 was made explicit
before inference and the failure receipt is kept. A host-resource check deferred
startup while Unreal was active, before any GPU allocation or model request.
CPU receipt refresh was made safe without rewriting the original receipt.

Frozen comparison: one synthetic task, two observed conditions, zero repeats
                                    Compacted (earlier)       Retained (new)
Source present at first live call   no                       yes, both source tools
Real compaction requests            2                        0
First successful source edit        none                     call 22
Executed source edits               0                        calls 22 and 23
Agent verification after edit       none                     call 24, all six pass
Submitted source patch              empty                    two source files
Independent grade                   5 fail / 1 pass          6 pass / 0 fail
Physical requests                   12                       7
Output tokens                       9433                     1524
Input tokens                        99503                    140606
Harness state                       INFRASTRUCTURE_ERROR     PASS

Both episodes executed the same 20 scripted read/search tools against the same
clean synthetic snapshot. Those setup calls count against 28 charged tool calls.
The retained condition kept exact source in context and did not reread it after
the prelude. It ran baseline tests at 21, successfully replaced exact source at
22 and 23, verified at 24, inspected the diff at 25 and submitted at 26. The
seventh live request produced the terminal response. There were no rejected
edits, protocol errors, transport errors or request-cap denials. The patch removes
exactly the five redundant scopes; tests and unrelated diagnostic code are intact.

The earlier compacted episode reread both source files at 22 and 23, then kept
inspecting until its charged tool budget was gone. It submitted an empty patch
before its later 13th-request denial. Its infrastructure classification remains;
this is not relabeled as a clean complete paired screen. The longer Werkzeug
fabricated-old_string/rejected-edit chain was not reproduced in either live arm.

Interpretation and next action
The retained condition avoided the no-edit loop in this observed continuation and
enabled exact edits from the existing history. This supports compaction as a
contributor to the earlier failure. Disabling compaction changes summaries,
history length and attention as well as source availability; those mechanisms
are not isolated here. The compacted model also had the source again by call 23,
so source absence alone is not a sufficient explanation for its later decisions.
One fixed-order synthetic pair with stochastic generation, a scripted prelude
and a local Q4_0/MTP stand-in does not prove broad causality or competition lift.
No locator promotion, permanent compaction disable, backend switch or larger
panel is justified. Cheapest next evidence: a separately authorized exact
synthetic pair on the repaired launcher, preserving caps and recording all errors.
No repeat is launched by this readout.

Resource overlap and release
Unreal was absent and GPU use below 2 GiB at admission. It reopened after that
check and overlapped the first request; the user's follow-up gave this diagnostic
priority. No unrelated process was stopped. First prefill took 86.63 seconds;
do not use wall-time differences as a speed result. The episode itself finished
in 111.22 seconds, inside its original eight-minute cap, and passed independent
verification. The 15-minute process-handle release guard stayed armed throughout.
New owned GPU allocation: 135.34 seconds (2.26 minutes).
Today: {gpu_minutes:.2f}/240 minutes; {remaining:.2f} minutes remain.
Additional API/Vertex/cloud cost: $0. No new Kaggle or Colab use.
Owned server/guard exited, no port 8022 listener remains, GPU memory returned to
desktop levels. Full panel stays PARK. Evidence and restart instructions are
saved locally; nothing depends on overnight execution.

The loader has been given explicit directions; the denominator remains one.
'''
    (OUT/'READOUT_2026-10-22.txt').write_text(report, encoding='utf-8')
    save(OUT/'completion.json', {'at_utc':datetime.now(timezone.utc).isoformat(), 'decision':comparison['decision'],
        'retained_scheduled':1,'retained_attempted':1,'retained_passed':1,'repeats':0,
        'loader_workaround_verified_once':True,'timing_comparison_valid':False,'full_panel_parked':True,
        'owned_gpu_minutes_today':gpu_minutes, 'remaining_gpu_minutes_today':remaining,
        'owned_processes_released':True,'additional_vertex_usd':0,'additional_api_usd':0})
    manifest = members(OUT)
    save(OUT/'evidence-hashes.json',manifest)
    assert all(sha(OUT/rel)==digest for rel,digest in manifest.items())
    save(OUT/'final-verification.json', {'files_verified':len(manifest), 'execution_freeze_valid':True,
        'original_evidence_unchanged':True,'bundles_and_fixture_unchanged':True,'serving_defaults_match':True,
        'new_control_pass':True,'owned_processes_released':True,'manifest_sha256':sha(OUT/'evidence-hashes.json')})
    print(json.dumps(load(OUT/'completion.json')))
    print('Evidence sealed. The engine is parked and the butler has counted every minute.')


if __name__ == '__main__':
    main()
