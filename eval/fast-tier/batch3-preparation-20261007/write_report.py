"""Render the preparation report from metadata. Does not launch checks or a batch."""
import datetime as dt
import json
import pathlib
import shutil
import subprocess

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
def read(p):
    return json.loads(pathlib.Path(p).read_text(encoding='utf-8'))
def link(p, label=None, line=None):
    p = pathlib.Path(p)
    if not p.is_absolute():
        p = ROOT / p
    return '[' + (label or p.name) + '](<' + p.as_posix() + (':' + str(line) if line else '') + '>)'
def main():
    free = shutil.disk_usage(ROOT).free / 1024**3
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    audit = read(HERE / 'junit-10-event-audit.json')
    images = read(HERE / 'docker-inventory.json')['images']
    props = read(HERE / 'deletion-proposals.json')
    report = [
        '# Batch 3 preparation — TIER1-PROXY', '',
        f'Checked {now}. **BLOCKED: C: has {free:.2f} GiB free; target is 30 GiB.** Owner approval for the proposed non-runner cache deletion is pending. No GPU inference, model service, task control, Batch 3 launch, upgrade or upload occurred in this preparation. C and D regression therefore remain NOT_RUN; the plan cannot truthfully be called launch-ready.', '',
        '## A. Disk', '',
        '| Consumer | Size | Treatment |', '|---|---:|---|',
        '| Docker data VHDX | 410.70 GiB logical and NTFS allocated | Preserve; no compaction or service shutdown |',
        '| Ubuntu VHDX | 168.63 GiB logical; 163.34 GiB NTFS allocated | Preserve; Linux has about 806.71 GiB filesystem free, which is not C: free |',
        '| All Docker images | 327.8 GB reported by Docker; 181.7 GB reclaimable | Shared layers mean image sizes are not additive reclaim estimates |',
        '| Docker containers / volumes / build cache | 14.65 / 47.6 / 65.28 GB | Other projects; untouched |',
        '| Windows pip HTTP cache | 34.73 GiB | Proposed deletion, pending approval |',
        '| CT model.safetensors | 21.67 GiB | Preserve checkpoint |',
        '| CT download archive | 18.02 GiB | Alternative proposed deletion; no approval |',
        '| Tier 1 Q4_0 model / MTP assistant | 16.44 / 0.325 GiB | Preserve active reusable models |',
        '| Official competition data bundle | 20.88 GiB | Preserve blinded data and assets |',
        '| Ubuntu Hugging Face cache | 32.24 GiB | Other 3D/model work; untouched |',
        '| Two Ubuntu uv caches | 10.60 / 10.05 GiB | Proposed only; preserve installed environments |',
        '| Tier 1 source/control binding cache | 14.16 GiB | Retain reusable blinded bindings |',
        '| Retained CT-PROXY overlay | 2.88 GiB allocated by du | Proposed only; not approximately 25 GiB |', '',
        '**Docker prune result:** zero runner-created/labeled containers or images remain. The runner pulls registry images and does not build images. Eighty-two existing registry images have runner-binding references, but those records do not prove they were newly created/pulled by this runner or exclusively owned. Their exact IDs/tags/digests/sizes and references are listed in ' + link(HERE / 'docker-prune-plan.json') + '. No unrelated container, volume, build cache or image was removed. This is a verified no-op prune, not a claimed reclamation.', '',
        'Largest image objects (logical uncompressed size, shared layers not additive):', '',
        '| Image | GiB |', '|---|---:|']
    for image in images[:7]:
        report.append('| ' + ', '.join(image['tags']) + f" | {image['logical_bytes']/2**30:.2f} |")
    report += ['',
        '**Proposed deletion:** `C:\\Users\\Ayric\\AppData\\Local\\pip\\Cache\\http-v2`, 37,287,321,698 bytes (34.73 GiB). Expected headroom approximately 41.94 GiB at the measured baseline. Cached HTTP downloads only; installed packages, wheels held in the project, checkpoints and evidence remain. Permission is required by the owner\'s explicit rule A: “Do not delete outside runner-created Docker artifacts without owner approval.” No answer has been assumed. No other drive was observed, so no move was performed. Deleting Linux files may require later separately approved reclamation of VHDX space; no WSL/Docker shutdown or compaction was attempted.', '',
        'Detailed ' + link(HERE / 'disk-inventory.json', 'disk inventory') + ', ' + link(HERE / 'vhdx-allocated-size.json', 'allocated VHDX sizes') + ' and ' + link(HERE / 'deletion-proposals.json', 'deletion proposals') + '.', '',
        '## B. Timeout audit and repaired local budgets', '',
        'The one-minute value came from the optional participant evaluation example: ' + link('official/competition/sample_submission/eval_config.yaml', 'eval_config.yaml', 2) + ' explicitly describes optional Stage 1 budgets; lines 4–7 set command 60 seconds, ten counted tool calls, session one minute and fifty turns. ' + link('official/competition/HARNESS_README.md', 'HARNESS_README.md', 98) + ' says this is a participant override, not proof of scoring deployment defaults.', '',
        'Batch 1 copied that tuple into ' + link('tools/fast_tier/config.json', 'Batch 1 config', 19) + ' and ' + link('tools/fast_tier_v3/config.json', 'amended Batch 1 config', 19) + '. Its five graded 50-turn episodes were separately relabelled PROBE. Batch 2 changed only the turn field to 40 while preserving `max_time_minutes: 1` and `max_tool_calls: 10`: ' + link('tools/fast_tier_v4/config.json', 'Batch 2 config', 19) + '. ' + link('tools/fast_tier_v4/worker.py', 'worker.configuration', 45) + ' passes that configuration directly to EvalConfig; ' + link('eval/package-a-prep-20261007T0047Z/source/swegemma/config.py', 'EvalConfig budget merge', 148) + ' constructs the budget. ' + link('eval/package-a-prep-20261007T0047Z/source/swegemma/harness/agent_runner.py', 'session timeout', 429) + ' multiplies the minute value by 60 and wraps execution in `asyncio.timeout`. This was a retained configuration mistake, not a measured hosted one-minute limit.', '',
        '**Prepared v5:** 40 turns; thinking 4,096; maximum output 16,384 tokens; temperature 0.2/top_p 0.95/top_k 64; six unchanged B00 tools; 60-minute safety cap. Tool-call ceiling removed to use the retained wheel default (`None`), command timeout uses its 300-second default. Exact hosted time/tool enforcement remains UNKNOWN and these defaults are named local choices, not certification of hosted parity. Q4_0, llama.cpp, MTP, prefix caching and local Docker isolation remain proxy deviations.', '',
        'The independent 65-second HTTP, 70-second relay subprocess and 180-second episode bridge caps were extended to 3,620 / 3,650 / 3,900 seconds. The harness 3,600-second safety cap governs generation; those outer allowances permit bounded fallback/cleanup. Safety-cap outcomes retain graded patch evidence but are `INCOMPLETE_SAFETY_CAP`, excluded from paired solver rates/tags/calibration and throughput; they do not become infrastructure crashes. Actual episode/model request wall time and token counts are recorded.', '',
        '**All 32 Batch 2 agent episodes** (24 throughput and eight baseline) now have append-only **VOID-TIMEOUT** adjudications, including the six MTP-on episodes that completed under the bad cohort settings. ' + link(HERE / 'batch2-VOID-TIMEOUT-adjudication.json') + ' lists source hashes and original outcomes. No original episode, control or Batch 2 frozen file was rewritten; its full fingerprint and all 32 source hashes passed integrity verification. ' + link(HERE / 'prior-batch2-integrity.json') + '.', '',
        'CPU checks: sixteen synthetic tests passed; Tier 0 PASS in 2.02 seconds, all 143 C01/C02 replay responses and 31 invalid edits covered, zero inference. Pinned compiler checks confirm the sampling/limits/six tools, and the Windows/WSL loopback ADK transport check passed and cleaned up. ' + link(HERE / 'cpu-preflight.json') + ' and ' + link(HERE / 'tier0/receipt.json') + '.', '',
        '## C. Smoke test', '',
        '**NOT_RUN — DISK_TARGET_30_GiB_NOT_MET.** The admission check exited before a model server or task container was started. The cache deletion approval is pending. ' + link(HERE / 'checks-disk-blocked.json') + '.', '',
        '| Scheduled arm | Qualified tasks | Result | Seconds/turn | Tokens/sec |', '|---|---|---|---|---|',
        '| 1 slot, MTP on | marshmallow-1164, seed 17 | NOT_RUN | NOT_MEASURED | NOT_MEASURED |',
        '| 3 slots, MTP off | marshmallow-1164, -1229, -1252; seed 17, concurrently | NOT_RUN for all three | NOT_MEASURED | NOT_MEASURED |', '',
        'Every episode must complete at least one agent turn and one tool call and retain a valid submitted/recovered/empty patch outcome. Safety-cap expiry fails the smoke criteria. All use 40 turns, 4,096 thinking, 16,384 output and 32,768 context per slot. No retries or substitutions are built into the check. Request token counts, measured end-to-end completion tokens/sec, wall seconds/turn, and available raw runtime prefill/decode timing metadata are retained. End-to-end token rate includes prefill; a decode-only rate is reported only if runtime timing evidence exists. These are SMOKE episodes, never baselines or calibration.', '',
        '## D. JUnit and qualification audit', '',
        'Ten sampled events are **MISSING: 10, TRUNCATED: 0, MALFORMED: 0**. Sampling rule: first ten lexically ordered Batch 2 gold ParseError receipts. Their exact recorded error SHA-256 matches `no element found: line 1, column 0`; the parser received no XML. Original raw XML, cat exit status and pytest duration were not retained, so file absence versus an empty/failed read and the underlying cause remain UNKNOWN. No missing-XML event is being relabelled a solver loss.', '',
        'Each control had a 60-second pytest command cap and a separate 600-second outer verifier cap. Controls do not execute the agent session timer. Whole-control wall was below 60 seconds for every sample, proving the pytest 60-second cap was not reached; exact pytest duration is UNKNOWN. Remaining seconds below are a lower bound, not an invented per-command measurement.', '',
        '| pvlib task | Condition / class | Entire control seconds | Pytest cap reached | At least seconds below 60s cap |', '|---|---|---:|---|---:|']
    for item in audit['samples']:
        report.append(f"| {item['instance_id'].split('-')[-1]} | gold / MISSING | {item['total_control_wall_seconds']:.2f} | No | {item['pytest_cap_headroom_lower_bound_seconds']:.2f} |")
    report += ['', link(HERE / 'junit-10-event-audit.json', 'All ten exact receipt references and hashes') + '.', '',
        'The current runner now retains only safe diagnostic metadata: command duration/limit/exit, import/collection error flags, output hashes, XML returned length/read exit/parse position/class, and required-identity status. XML parse failure no longer erases earlier test metadata; no raw XML/test output is printed by this audit. Verifier acceptance and required test identities remain unchanged.', '',
        '**Regression NOT_RUN because C has not passed.** The earlier 23-task study has six primary QUALIFIED tasks and eight Swegemma-qualified tasks; the audit conservatively schedules all eight, including two with divergent native comparators: marshmallow-1343; pydicom-1256/-1694; astroid-1196/-1333/-1978; sqlfluff-1733/-2419. Four burned tasks are gold/empty-control only and remain excluded from solver validation. ' + link(HERE / 'regression-plan.json') + '. Rerun gold and empty through current v5, require all exact required IDs and test roles. Any regression blocks the 225-task resume and must receive a source-supported cause; no 225-task rerun has been launched.', '',
        '## E. Hosted limits — VERIFIED or UNKNOWN', '',
        '| Limit | VERIFIED retained source | Exact hosted deployment |', '|---|---|---|',
        '| Episode time | Wheel EvaluationBudget defaults to 60 minutes; optional sample overrides to 1 minute | UNKNOWN |',
        '| Turns | Wheel turns default None, agent runner fallback 500; optional sample sets 50; owner requests local 40 | UNKNOWN; 40 is not independently proven hosted here |',
        '| Counted tools | Wheel default None/unlimited; optional sample sets 10 | UNKNOWN |',
        '| Single command | Wheel default 300 seconds; optional sample sets 60 | UNKNOWN |',
        '| Thinking / output | Retained sampling 4,096 / 16,384 tokens | Retained starter contract verified; exact scoring enforcement UNKNOWN |', '',
        'Citations: ' + link('eval/package-a-prep-20261007T0047Z/source/swegemma/budget.py', 'EvaluationBudget', 18) + ', ' + link('eval/package-a-prep-20261007T0047Z/source/swegemma/budget.py', 'HarnessLimits', 29) + ', ' + link('eval/package-a-prep-20261007T0047Z/source/swegemma/harness/agent_runner.py', 'turn fallback', 429) + ', ' + link('official/competition/sample_submission/eval_config.yaml', 'optional participant limits', 4) + ', ' + link('official/competition/sample_submission/configs/sampling.yaml', 'sampling', 3) + ', ' + link('eval/package-a-prep-20261007T0047Z/findings.md', 'Package A source identity findings') + '.', '',
        'Official Starter Notebook V2, scriptVersionId 353282641 / wheelhouse V25, is bound only to a retained installation-cell excerpt in ' + link('eval/toolcall-diag/ctproxy-runtime-resume-2026-10-06/starter-procedure.json') + '. A direct read of the [official pinned notebook](https://www.kaggle.com/code/ryanholbrook/getting-started-gemma-4-developer-agent?scriptVersionId=353282641) was inaccessible through the web tool; no alternate-session workaround was attempted. No full hash-bound notebook budget cells or exact scoring wheel/image receipt are available. The one-minute participant example cannot establish hosted scoring limits. B00 agent/archive remains unchanged.', '',
        '## F. Throughput and Batch 3 plan', '',
        '**Completed episodes/hour** = episodes ending by submit, turn budget or agent stop divided by measured solver+grader+cleanup wall hours. Safety caps and infrastructure errors count toward observed elapsed cost but never toward the completed numerator. **Resolved episodes/hour** uses resolved episodes among those completed. Server load/setup wall is reported separately and in the setup-inclusive batch total. All-zero completed arms block winner selection; partial/fallback arms keep their missing denominators explicit. The v5 accounting is covered by synthetic tests; no throughput rate is measured in this preparation.', '',
        'The ' + link(HERE / 'batch3-plan.json', 'prepared Batch 3 plan') + ' is **gated, not launch-ready** until A/C/D pass. In order:', '',
        '1. Obtain approval for the selected disk action and verify >=30 GiB actual C: free. Run only C, then the eight-task D regression. Stop on a smoke failure or qualification regression; diagnose before another frozen comparison.',
        '2. Once preparation passes, obtain the separate Batch 3 launch instruction/window (proposed 12 hours including setup). Freeze all final code/config/model/runtime/cohort evidence once for that batch. Start no batch from this request.',
        '3. Compare identical three tasks × seeds 17/29 at 40 turns: MTP on/one slot versus MTP off/two, three and four slots, 32,768 context per slot. Pick completed episodes/hour, report resolved/hour and all safety caps/errors. Parallel readiness failures are fallbacks, not batch stops; no upgrades or multi-slot MTP rerun.',
        '4. Resume the 135 NOT_RUN qualification tasks with all 225 in the manifest; preserve prior 90 classifications and provenance. Do not silently retry/relabel 84 prior errors. Requalification of affected prior errors needs a pre-outcome root-cause repair plan; report error event and task counts separately by repo/cause.',
        '5. Run fresh B00 seeds 17/29 on qualified validation-eligible tasks with the winner. Exclude all four burned tasks, all Batch 1 PROBEs, all Batch 2 VOID-TIMEOUT episodes, smoke and throughput episodes. Report per-task/per-seed results and invalid calls, turns, patch origin, wall and physical token/call counts. This exposed dev panel is not disjoint promotion validation.', '',
        'The prepared entry point rejects launch unless C/D PASS receipts, verified cleanup, >=30 GiB free, unchanged final preparation fingerprints, an exact authorized plan hash and an explicit new budget origin are supplied. No Kaggle upload path is invoked. Batch stop rules remain Tier 0 failure, in-episode plumbing, classification error, frozen-file change or budget cap.', '',
        '**Cleanup / preservation:** CPU relay exited and its owned-cleanup receipt reports stopped; no model server/task container was created in preparation. Existing unrelated Docker artifacts remain untouched. Full prior Batch 2 fingerprint and all voided episode hashes verified unchanged. ' + link(HERE / 'preparation-frozen-final.json', 'Final preparation fingerprint') + ' supersedes a retained initial draft snapshot after CPU-only safety-cap accounting repairs; neither is a Batch 3 execution record.', '',
        '**Next action:** approve the exact HTTP-cache deletion (or provide an alternative approved disk action), then complete C and D; leave Batch 3 unlaunched.', '',
        'The clock now has a sensible leash; the missing XML still needs a witness, not a guess.'
    ]
    with (HERE / 'report.md').open('x', encoding='utf-8') as f:
        f.write('\n'.join(report) + '\n')
    cids = subprocess.run(['docker', 'ps', '-aq', '--filter', 'label=gemma.fast_tier.batch'], capture_output=True, text=True, check=True).stdout.split()
    with (HERE / 'final-preparation-status.json').open('x', encoding='utf-8') as f:
        json.dump({'utc': now, 'status': 'BLOCKED_DISK_APPROVAL', 'C_free_GiB': free, 'C': 'NOT_RUN', 'D_regression': 'NOT_RUN',
            'inference_calls': 0, 'model_services_started': 0, 'task_controls_run': 0, 'batch3_launched': False,
            'owner_cache_approval': 'PENDING', 'owned_runner_labeled_containers_remaining': cids,
            'cpu_relay_cleanup': read(HERE / 'cpu-relay/cleanup.json'), 'prior_Batch2_files_unchanged': True,
            'report': str(HERE / 'report.md')}, f, indent=2)
    print(json.dumps({'report': str(HERE / 'report.md'), 'status': 'BLOCKED_DISK_APPROVAL', 'C_free_GiB': free, 'C_D': 'NOT_RUN', 'batch3_launched': False}))

if __name__ == '__main__':
    main()
