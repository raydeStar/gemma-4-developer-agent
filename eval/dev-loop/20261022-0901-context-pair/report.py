"""Summarize the frozen test and the separately labeled CPU payload audit."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path

OUT=Path(__file__).parent
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
plan=read(OUT/'plan.json'); gen=read(OUT/'generation-results.json')
primary=read(OUT/'grade-results.json'); secondary=read(OUT/'fence-audit/grade-results.json')
remote=read(OUT/'final-remote-state.json')
run_file=next((OUT/'download').rglob('*.run.json')); run=read(run_file)
download=next((OUT/'download').rglob('context-pair/results.json'))
assert read(download)['rows']==gen['rows']
assert run['modelVersion']['slug']=='google/gemma-4-31b'
assert len(gen['rows'])==len(primary['rows'])==len(secondary['rows'])==8
assert all(r['attempts']==1 for r in gen['rows'])
per_task=[]
for task in plan['rows']:
    iid=task['task']
    arms={r['arm']:r for r in secondary['rows'] if r['task']==iid}
    per_task.append({'task':iid,'historically_resolved':task['historically_resolved'],
                     'windows':arms['windows']['state'],'bodies':arms['bodies']['state'],
                     'both_graded':all(r['state'] in ('PASS','FAIL') for r in arms.values()),
                     'same_patch':bool(arms['windows'].get('patch_sha256')) and arms['windows'].get('patch_sha256')==arms['bodies'].get('patch_sha256')})
quota={q['refillPeriod']:{'used_usd':q.get('quotaUsed',0),'remaining_usd':q['totalQuotaAllowed']-q.get('quotaUsed',0),'refill':q.get('refillTime')} for q in remote['quota']['quotaBalances']}
summary={'at_utc':datetime.now(timezone.utc).isoformat(),'decision':'STOP_NO_ESCALATION',
 'primary':'All eight outputs fail frozen JSON-only contract: four empty and four fenced. No accepted primary patches; no valid primary solve comparison.',
 'secondary':'CPU-only, post-generation fence-wrapper audit: one pass per four scheduled arms in each variant; one jointly graded pair (same patch, tie), three incomplete pairs. No observed rescue.',
 'registration':'Kaggle registration errored because task hard-coded the model instead of kbench.llm. The executed Python run completed eight calls, explicitly identified as google/gemma-4-31b; downloaded outputs match streamed receipts.',
 'model_calls':8,'distinct_tasks':4,'repositories':3,'max_calls_per_arm':1,
 'cost_usd':gen['cost_usd'],'input_tokens':sum(r['usage']['input_tokens'] for r in gen['rows']),
 'output_tokens':sum(r['usage']['output_tokens'] for r in gen['rows']),
 'generation_wall_seconds':sum(r['seconds'] for r in gen['rows']),
 'primary_accepted':0,'secondary_grader_executions':4,'secondary_grade_infrastructure_errors':0,
 'per_task':per_task,'quota_after':quota,
 'promising_gate_passed':False,'primary_thresholds_changed':False,'automatic_model_retries':0,
 'vertex_new_spend_usd':0,'local_gpu_started':False,'colab_started':False,'lora_started':False,'competition_submission':False,
 'next':'Do not repeat this panel or spend on Vertex. First prove the exact API/model/output settings on a tiny synthetic source-edit example, then freeze a new comparison with the transport contract validated. No additional research chat is needed.',
 'limitations':['Exposed, deliberately selected tasks; not validation or broad expected lift.','Generic Kaggle Gemma model; exact competition CT checkpoint/runtime parity unverified.','One-shot code-context restriction is not the normal six-tool agent.','Empty outputs near cap suggest a generation-control issue; thought/output allocation was not fully captured, so root cause remains unproven.','Secondary wrapper extraction is post-generation and cannot rescue the failed primary gate.'],
 'bindings':{p.relative_to(OUT).as_posix():sha(p) for p in [OUT/'plan.json',OUT/'benchmark.py',OUT/'generation-results.json',OUT/'grade-results.json',OUT/'fence-audit/grade-results.json',OUT/'final-remote-state.json',run_file,download]}}
with (OUT/'adjudication.json').open('x') as f:json.dump(summary,f,indent=2)
text=f'''Gemma context diagnostic — 22 October 2026

Decision: stop; no evidence justifying a repeat, GPU escalation or Vertex.

Completed 8 Gemma 4 31B calls on 4 exposed tasks across 3 repositories.
Free Kaggle API spend: ${gen['cost_usd']:.8f}; paid Vertex spend: $0.
Generation took {summary['generation_wall_seconds']/60:.2f} minutes.
No inference retries, competition submission, LoRA training or GPU allocation.

Primary result
Four responses were empty near the 6144-token output cap; four contained
Markdown-fenced JSON. All eight fail the frozen JSON-only contract. Therefore
there is no valid primary solve-rate comparison. The API/settings/transport
smoke should have preceded this repository panel.

Separate CPU payload audit (original verdicts preserved)
Removed only one enclosing JSON Markdown fence from all four fenced responses.
No source edit content was repaired. Applied each payload once with the same
official tools and matched dependency locks, then used the normal verifier.

Task                 Windows context       Whole function bodies
click_2397           Empty response         Empty response
werkzeug_2692        Abstention; FAIL       Empty response
cfn-lint_3947        Empty response         Edit applied; FAIL
cfn-lint_4023        PASS                   PASS — identical source patch

Each arm has one verified pass per four scheduled cases. Only one pair has
two verifier results, and it ties; the other three pairs are incomplete.
Four verifier executions: two pass, two valid fail, zero collection or
infrastructure errors. No observed rescue, and the historical Werkzeug
control was not preserved under this one-shot protocol. Gate fails.

Model and service receipts
Downloaded run metadata identifies google/gemma-4-31b and marks the Python
run completed. All eight downloaded outputs match the streamed receipts.
The outer Kaggle registration was rejected because the source hard-coded
Gemma instead of using kbench.llm; the default outer label was Gemini.
This is a registration error, retained separately from actual model outputs.
The private task and backing notebook remain unpublished. Do not use its
numeric return value of 8 as a performance score: it is the number of calls.

Resources
Kaggle API remaining: ${quota['DAILY']['remaining_usd']:.4f} today,
${quota['MONTHLY']['remaining_usd']:.4f} this month, verified after completion.
Colab Pro+: 186.98 compute units, disconnected; configured A100 High-RAM.
Kaggle GPU: 5.90 quota-hours in this morning's authenticated observation.
Local RTX4090: no model service started for this experiment.
Earlier today: Cloud active credits $215.99; October bill net $0 after credits.
Vertex ledger estimated $122.56–$136.59 against the separate $175 experiment
cap, leaving conservative room of $38.41. Those views are not interchangeable.

Next
Keep Vertex and LoRA parked. Before any further paired repository inference,
prove one tiny synthetic edit using the exact backend and generation controls.
Handle the documented task-registration route and ordinary fenced-output
transport before freezing a new test. Do not infer that context retrieval is
disproved, or that a larger output cap alone is the correct fix. No additional
research chat is needed. No further run is launched by this readout.

Evidence: plan.json; generation-results.json; grade-results.json;
fence-audit/grade-results.json; final-remote-state.json; adjudication.json.
'''
with (OUT/'READOUT.txt').open('x',encoding='utf-8') as f:f.write(text)
print(json.dumps({k:summary[k] for k in ['decision','model_calls','cost_usd','input_tokens','output_tokens','generation_wall_seconds','per_task','quota_after']}))
