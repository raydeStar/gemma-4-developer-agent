"""Close today's diagnostic honestly; evidence is not a competition score."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import subprocess
from prepare import members,BASE,CAND,OUT,ROOT
from readout import gate,TASKS

def load(name):return json.loads((OUT/name).read_text())
def identity(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()
build=load('candidate-build-v2.json')
assert members(BASE)==build['baseline'] and members(CAND)==build['candidate']
assert load('repaired-preflight.json')['ready']
smoke=load('local-smoke/readout.json');close=load('local-closeout.json');runtime=load('local-runtime.json')
assert close['driver_exit']==1
assert not (OUT/'local-screen').exists() and not (OUT/'local-repeat').exists()
assert load('remote-closeout.json')['status']['status']=='COMPLETE'
assert not (OUT/'smoke-run-started.json').exists()
now=datetime.now(timezone.utc)
seconds=datetime.fromisoformat(close['finished_utc']).timestamp()-runtime['start_epoch']
resources=load('browser-resource-refresh.json')
quota=load('remote-closeout.json')['quota']['quotaBalances']
original=load('resources-155113.json')['kaggle_api']['quotaBalances']
additional=max(q['quotaUsed']-next(x['quotaUsed'] for x in original if x['refillPeriod']==q['refillPeriod']) for q in quota)
assert abs(additional)<1e-8
decision={'decision':'INCONCLUSIVE','reason':'Local driver failed during pre-panel exclusion-ledger hash verification: Windows path separators were interpreted literally on WSL. No repository attempt started.',
 'at_utc':now.isoformat(),'backend':'local GGUF Q4_0 stand-in','repository_attempts':0,'graded_pairs':0,'screen':gate([]),'repeat_run':False,'repeated_wins':[],
 'confirmation_authorized_by_results':False,'automatic_relaunch':False,'repair':'CPU verified on real WSL host; path normalization and full preflight before GPU allocation added. No live replay after repair.',
 'candidate_locator_used_in_live_smoke':False,'synthetic_rows':smoke['rows'],
 'resources_used':{'additional_api_usd':additional,'local_owned_seconds':seconds,'local_physical_model_requests':16,'colab_cu':0,'kaggle_gpu_hours':0,'vertex_usd':0},
 'per_task':[{'task':t,'control':'NOT_RUN','candidate':'NOT_RUN'} for t in TASKS],
 'bundle_identity_kind':'SHA256 of sorted canonical JSON member-to-SHA256 map, not a submission ZIP',
 'baseline_manifest_sha256':identity(build['baseline']),'candidate_manifest_sha256':identity(build['candidate']),
 'promotion_or_submission':False,'best_reported_competition_score':0.15}
with (OUT/'local-decision.json').open('x') as f:json.dump(decision,f,indent=2)
rows='\n'.join(f"  {r['task']:18} NOT_RUN / NOT_RUN" for r in decision['per_task'])
report=f'''OCTOBER 22, 2026 — BODY-LOCATOR DIAGNOSTIC
Decision: INCONCLUSIVE. Closed before midnight; no further compute queued.

The experiment did not reach the four-task paired screen. Both eight-request local
synthetic episodes produced passing source patches, but the driver then failed in
its pre-panel exclusion-ledger check. A Windows relative path containing backslashes
was interpreted literally on WSL. The owned model service was released automatically.
This is a runner defect, not a candidate loss or a model-performance result.

The defect is repaired and CPU-verified on WSL, across all four snapshots, dependency
locks, bundle identities and metadata-only exclusion records. The real WSL preflight
now runs before GPU allocation. No inference or job was relaunched after the defect,
in accordance with today's explicit no-relaunch rule.

SCOPE AND BINDINGS
Comparator: unchanged ext-budgetaware-v2. B00 was not modified.
Candidate: v2-locator-bodies-20261022; baseline plus body-returning locator skill
and instruction. Ranking logic retained. Whole bodies have paths/ranges; oversized
bodies receive RANGE_ONLY. Actual output cap is 4,800 characters, safely below the
approved 8,000 maximum and the unchanged run_command 5,000-character transport cap.
Installation and lookup consume normal tools; there are no free locator calls.

Baseline content-manifest SHA256: {decision['baseline_manifest_sha256']}
Candidate content-manifest SHA256: {decision['candidate_manifest_sha256']}
Individual file hashes: candidate-build-v2.json. These are content-manifest hashes,
not competition archive hashes. No archive was selected for submission.

Eligible exposed roster and final states (control / candidate):
{rows}
Distinct task pairs graded: 0 of 4; repository agent attempts: 0 of 8.
Wins/losses/ties and repeated wins: not evaluated, denominator zero.
Repeat and competition-runtime confirmation: not earned; not run.
This same exposed roster would not constitute disjoint validation.

READINESS EVIDENCE
16 unit cases passed: 10 locator/transport/budget cases plus 6 gate cases.
Two deterministic official-harness mock episodes passed, including actual skill
installation, complete-body lookup, source edit and final verification.
Two additional mock budget episodes each executed 28 calls and rejected four more;
the candidate's installation and lookup were included in the 28. The first assertion
misclassified the skill wrapper's status=success as different from command status=ok;
the correction reread preserved traces without rerunning those episodes.
Independent Windows cutoff was exercised on an owned sleeping CPU child and passed.
The gate requires the exact frozen order and checks all three cost ratios separately
for every jointly solved pair; averaging cannot conceal one expensive regression.

KAGGLE API READINESS
Private task gemma-body-agent-smoke-20261022 version 1 registered a no-op kernel
using the platform's default-model metadata. Its code made ZERO model requests;
neither Gemini nor Gemma inference was dispatched by this task today.
The kernel and downloaded run artifact completed, but benchmark registration
remained RUNNING after 30 minutes. The single authorized fallback was taken at
10:32 MDT, before the noon latest cutoff. This was an early bounded readiness exit,
not a switch prompted by any repository-task outcome. No registration was relaunched.
Underlying kernel raydestar/new-benchmark-task-c94ac is confirmed COMPLETE.
Evidence: smoke-status-163156.json, remote-closeout.json, remote-output/5342949/.
Official route documentation:
https://github.com/Kaggle/kaggle-cli/blob/main/docs/benchmarks.md

LOCAL LIVE SMOKE
Control: PASS, 8 model requests, 666 output tokens, first edit at tool 4,
14.10 seconds agent time. Candidate: PASS, 8 requests, 723 output tokens,
first edit at tool 5, 16.11 seconds agent time. Both hit the eight-turn smoke limit;
both final patches passed the synthetic verifier. Neither had transport/protocol errors.
The candidate did NOT use the locator. Thus the live smoke establishes normal-tool
transport and grading, not locator adoption or a retrieval benefit. The deterministic
CPU episode establishes helper functionality. Neither supports a solve-rate claim.

Serving was local llama.cpp Q4_0 with the hashed Gemma 4 31B file and MTP assistant,
not the competition QAT W4A16/vLLM stack. Native metadata reports 30,697,345,596
parameters and Q4_0. The alias matches the harness but does not imply checkpoint parity.
Recorded requests: temperature 0.2, top_p 0.95, max output 8192, streaming off.
Server configuration: thinking budget 4096, context 32768, one slot. Server defaults
include top_k 64 and min_p 0.05; these are serving differences. Responses contain
reasoning_content and draft-token timings. Model/template/server hashes and observed
settings are in local-runtime.json and local-serving-observation.json.
Pinned harness: swegemma 0.2.11, adk-submission 0.2.13, adk-eval-core 0.1.0,
google-adk 1.36.1, litellm 1.82.4. Repository panel limits remain 28 tools/eight minutes,
80 turns and concurrency one; no repository inference reached those settings today.

RESOURCES AND CLOSEOUT
Additional Kaggle API spend: $0.00000 of the $2 allowance. Morning's separate
$0.02943165 experiment remains recorded; it is not charged twice here.
Current Kaggle API room: $9.97056835 daily, $79.682146745 monthly.
Owned local GPU allocation: {seconds:.2f} seconds ({seconds/60:.2f} minutes),
including loading and teardown, against four hours. Sixteen model requests total.
New Kaggle GPU, Colab and Vertex use: zero. Colab: 186.98 CU and zero active sessions.
Google Cloud: $211.04 active credits ($171.04 trial + $40 developer benefit).
October displayed gross usage: $114.52; credits/savings: $114.52; net bill: $0.
Separate Vertex experiment ledger: $122.56–$136.59 estimated used of $175,
conservative room $38.41, zero active jobs. Billing/credits/job estimates can lag
and must not be equated. Today's Vertex allocation remains zero.

The GPU process and its listener are gone; local-closeout.json records memory
returned to 1,860 MiB. No cloud confirmation/runtime was allocated. No automatic
retry, new model service, submission, promotion, LoRA run or protected-task use
is pending. All earlier failures and the original traceback are retained.

NEXT JUSTIFIED ACTION / RESTART NOTE
Use a fresh, explicitly authorized continuation for the unchanged four-task screen
after the repaired WSL preflight. Preserve the candidate/comparator hashes, order,
budgets and gates; do not repeat the smoke merely to obtain a prettier result.
The current launcher intentionally refuses a second allocation. The locator's
non-use in the toy smoke is a mechanism caveat to track, not evidence of a gain.
No separate research chat is needed. Tidy and LoRA remain parked. Best reported
competition score remains 0.15; this diagnostic provides no leaderboard improvement.

Saved UTC: {now.isoformat()}
The denominator remains zero, however well polished the silver.
'''
with (OUT/'READOUT_2026-10-22.txt').open('x',encoding='utf-8') as f:f.write(report)
inventory={str(p.relative_to(OUT)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(OUT.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.name!='evidence-hashes.json'}
with (OUT/'evidence-hashes.json').open('x') as f:json.dump(inventory,f,indent=2)
status=ROOT/'STATUS.md';text=status.read_text(encoding='utf-8')
old=next(line for line in text.splitlines() if '10:05 MDT (Codex)' in line)
new='**2026-10-22 10:40 MDT (Codex) — CLOSED: [body-locator readout](eval/dev-loop/20261022-0947-body-agent/READOUT_2026-10-22.txt).** Inconclusive: 2 synthetic passes, zero repository attempts; WSL preflight path bug repaired on CPU, no relaunch. Added API/Vertex/Colab spend $0; GPU released, next step requires a new authorized continuation.'
status.write_text(text.replace(old,new),encoding='utf-8',newline='\n')
print(json.dumps({'decision':decision['decision'],'repository_attempts':0,'additional_api_usd':additional,'local_gpu_seconds':seconds,'evidence_files':len(inventory),'report':str(OUT/'READOUT_2026-10-22.txt')}))
