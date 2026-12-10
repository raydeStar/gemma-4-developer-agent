"""Build a private, bounded Kaggle task. No model calls happen on this machine."""
from pathlib import Path
import hashlib
import json

OUT=Path(__file__).parent
plan=json.loads((OUT/'plan.json').read_text())
prompts=json.loads((OUT/'prompts.json').read_text())
assert hashlib.sha256((OUT/'prompts.json').read_bytes()).hexdigest()==plan['prompts_sha256']
ordered=[next(p for p in prompts if (p['task'],p['arm'])==(r['task'],r['arm'])) for r in plan['schedule']]
source='''import dataclasses
import hashlib
import json
import time
from pathlib import Path
import kaggle_benchmarks as kbench

PROMPTS = json.loads(PROMPTS_LITERAL)

@kbench.task(name="gemma-context-pair-20261022-0901", description="Private bounded source-context diagnostic; no leaderboard claim.")
def context_pair(llm) -> int:
    assert llm.model == "google/gemma-4-31b", "Wrong model; no substitute inference."
    llm.client = llm.client.with_options(max_retries=0, timeout=300)
    dest=Path("/kaggle/working/context-pair")
    dest.mkdir(parents=True,exist_ok=False)
    records=[]; spent=0.0
    for p in PROMPTS:
        if spent+0.125>1.0:
            break
        assert len(p["prompt"])<=60000
        assert hashlib.sha256(p["prompt"].encode()).hexdigest()==p["sha256"]
        row={"task":p["task"],"arm":p["arm"],"prompt_sha256":p["sha256"],"attempts":1}
        t=time.perf_counter()
        try:
            with kbench.chats.new(p["task"]+"-"+p["arm"]) as chat:
                answer=llm.prompt(p["prompt"],extra_api_params={"max_tokens":6144})
                row["response"]=answer
                row["usage"]=dataclasses.asdict(chat.usage) if dataclasses.is_dataclass(chat.usage) else vars(chat.usage)
                usage=row["usage"]
                costs=[usage.get("input_tokens_cost_nanodollars"),usage.get("output_tokens_cost_nanodollars")]
                if any(v is None for v in costs):
                    row["state"]="MISSING_COST_STOP"
                else:
                    row["cost_usd"]=sum(costs)/1e9
                    spent+=row["cost_usd"]
                    row["state"]="GENERATED"
        except Exception as exc:
            row["state"]="INFERENCE_ERROR"
            row["error_type"]=type(exc).__name__
            row["error"]=str(exc)[:1000]
        row["seconds"]=time.perf_counter()-t
        records.append(row)
        (dest/(p["task"]+"-"+p["arm"]+".json")).write_text(json.dumps(row,indent=2,default=str))
        print("DIAGNOSTIC_RESULT "+json.dumps(row,default=str),flush=True)
        if row["state"]!="GENERATED" or row.get("cost_usd",1)>0.125:break
    (dest/"results.json").write_text(json.dumps({"rows":records,"cost_usd":spent},indent=2,default=str))
    print("DIAGNOSTIC_SUMMARY "+json.dumps({"attempted":len(records),"cost_usd":spent}),flush=True)
    return len(records)

context_pair.run(kbench.llms["google/gemma-4-31b"])
'''.replace('PROMPTS_LITERAL',repr(json.dumps(ordered)))
compile(source,'benchmark.py','exec')
with (OUT/'benchmark.py').open('x',encoding='utf-8',newline='') as f:f.write(source)
with (OUT/'remote-binding.json').open('x') as f:
    json.dump({'plan_sha256':hashlib.sha256((OUT/'plan.json').read_bytes()).hexdigest(),
               'benchmark_sha256':hashlib.sha256(source.encode()).hexdigest(),
               'creation_can_execute':True,'dispatch_once':'Push once; inspect creation outputs before considering any run command. No automatic second execution.',
               'privacy':'Private benchmark, no publish or competition submission'},f,indent=2)
print(json.dumps({'ready':True,'calls':8,'source_bytes':len(source.encode())}))
