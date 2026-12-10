"""Reconcile the completed synthetic study and preserve a short restart pointer."""
from datetime import datetime, timezone
import json
import socket
import subprocess
from prepare_activation import OUT, ROOT, members, save, sha


def main():
    plan = json.loads((OUT / 'plan.json').read_text())
    readout = json.loads((OUT / 'synthetic-readout.json').read_text())
    runtime = json.loads((OUT / 'local-runtime.json').read_text())
    closeout = json.loads((OUT / 'local-closeout.json').read_text())
    assert closeout['state'] == 'FINISHED' and closeout['driver_exit'] == 0
    for arm in ['old', 'new']:
        assert members(ROOT / plan[arm + '_bundle']) == plan[arm + '_members']
    assert members(ROOT / 'submissions/ext-budgetaware-v2') == plan['unchanged_baseline']
    for name, digest in json.loads((OUT / 'code-freeze.json').read_text()).items():
        assert sha(OUT / name) == digest
    end = datetime.fromisoformat(closeout['finished_utc']).timestamp()
    seconds = end - runtime['start_epoch']
    today = plan['prior_gpu_seconds_today'] + seconds
    assert today <= 14400
    with socket.socket() as sock:
        released = sock.connect_ex(('172.27.176.1', 8022)) != 0
    assert released, 'Owned server port still open'
    final = {'at_utc':datetime.now(timezone.utc).isoformat(), 'decision':readout['decision'],
             'activation_proven_on_synthetic':readout['activation_proven_on_synthetic'], 'local_gpu_seconds_this_test':seconds,
             'local_gpu_seconds_today':today, 'local_gpu_remaining_seconds':14400-today, 'additional_api_usd':0, 'vertex_usd':0,
             'colab_cu':0, 'kaggle_gpu_hours':0, 'owned_compute_released':released, 'repository_attempts':0,
             'scheduled_synthetic_attempts':4, 'completed_synthetic_attempts':len(readout['rows']), 'candidate_path':plan['new_bundle'],
             'candidate_manifest_sha256':__import__('hashlib').sha256(json.dumps(plan['new_members'],sort_keys=True).encode()).hexdigest(),
             'plan_sha256':sha(OUT/'plan.json'), 'next_action':'Re-freeze the original four-task repository panel with the new activation candidate only after this synthetic proof passes, refresh metadata-only exclusions, and apply unchanged daily deadlines and repeat gates.'}
    lines = []
    for row in readout['rows']:
        calls = row['first_three']
        lines.append(f"{row['fixture']:6} {row['arm']:3} grade={row['state']:4} startup={row['startup_sequence']} lookup_before_edit={row['locator_before_edit']} requests={row['physical_model_calls']} output_tokens={row['output_tokens']} agent_seconds={row['agent_seconds']:.2f} first_edit={row['first_edit_call']} agent_termination={row['agent_error']!r}")
    report = f'''October 22, 2026: locator activation diagnostic

Decision: {readout['decision']}. Synthetic activation proof only; no repository
screen, competition checkpoint confirmation, promotion or submission performed.

Diagnosis
The prior candidate's actual first requests contained a two-call install/lookup
instruction, while the skill framework separately required load_skill before
proceeding. The installation path was absent from all four initial requests.
All four prior repository attempts made zero load_skill and run_skill_script
calls. They began with ordinary searches or reproduction commands. The hard
workspace-only rule also conflicted with executing the installed /tmp helper.
These are concrete integration defects; traces alone do not prove which one
caused the model's choices.

Change
New version: {plan['new_bundle']}.
Placed an explicit load -> install -> lookup sequence at the top of the system
prompt, aligned the call plan and skill instructions, and allowed execution of
the installed helper while keeping source inspection inside the repository.
This costs three startup tool calls, not the old instruction's advertised two.
Locator implementation/ranking, tool declarations, sampling, limits, old candidate,
ext-budgetaware-v2 and B00 were preserved. No forced tool_choice or response repair.

Predeclared test
Two artificial fixtures: one names widget.py; the other names only a function
in a small package with a distractor file. These are narrow activation checks,
not two independent competition tasks. Alternating order old/new then new/old;
eight model requests per episode, 28-tool ceiling, eight-minute ceiling,
concurrency one, zero retries. Full task snapshots restored for each attempt.
CPU scripted episodes both passed the real load/install/lookup/edit/verifier path.
Live new-arm acceptance required both graded passes plus the first three calls
being load/install/lookup, successful body retrieval before an edit, and zero
protocol/transport failures. No gates were relaxed after outcomes.

Live outcomes
{chr(10).join(lines)}

All termination messages above are retained. A patch can grade PASS at the
eight-request cap; that is not evidence of graceful completion or useful
repository-scale performance. This study tests the activation change as a whole,
not each wording change separately. The local Q4_0 llama.cpp/MTP stand-in and
32K context differ from competition QAT/vLLM; model, draft, binary and template
hashes and actual serving defaults are in local-runtime.json and
local-serving-observation.json.

Resources and restart
This allocation: {seconds/60:.2f} minutes. Cumulative owned local GPU today:
{today/60:.2f} / 240 minutes; remaining {((14400-today)/60):.2f} minutes.
Additional API $0; Vertex $0; Colab 0 CU; Kaggle GPU 0 hours.
Owned model service stopped and its port verified closed. No automatic relaunch.
No new repository attempts were made by this diagnostic. Original four-task
screen and repeat gates/deadlines remain unchanged; no small synthetic success
is a leaderboard gain. Best reported competition score remains 0.15.

Next justified action: {final['next_action']}
Evidence: diagnosis.json, plan.json, code-freeze.json, cpu-proof.json,
synthetic-readout.json, per-episode transport/trace/patch/result files,
local-runtime.json, local-closeout.json and evidence-hashes.json.
'''
    save(OUT / 'adjudication.json', final)
    with (OUT / 'READOUT_2026-10-22.txt').open('x', encoding='utf-8') as f:
        f.write(report)
    save(OUT / 'evidence-hashes.json', {p.relative_to(OUT).as_posix():sha(p) for p in sorted(OUT.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.name != 'evidence-hashes.json'})
    status = ROOT / 'STATUS.md'
    s = status.read_text(encoding='utf-8')
    stamp = datetime.now().strftime('%H:%M')
    pointer = f'**2026-10-22 {stamp} MDT (Codex) — CLOSED: [locator activation proof](eval/dev-loop/20261022-1250-locator-activation/READOUT_2026-10-22.txt).** {readout["decision"]}; four synthetic episodes, zero repository attempts; local GPU released, Vertex/API spend $0. Next: fresh four-task freeze only if activation gate passed.\n\n'
    assert '20261022-1250-locator-activation' not in s
    status.write_text(s.replace('## Lanes\n\n', '## Lanes\n\n' + pointer, 1), encoding='utf-8', newline='\n')
    print(json.dumps(final, indent=2))


if __name__ == '__main__':
    main()
