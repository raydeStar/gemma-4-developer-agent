"""CPU-only admission for actual-compaction synthetic diagnosis."""
import importlib.metadata as md
import inspect
import py_compile
import sys
from common import OUT, ROOT, PRIOR, load, save, sha, members


def main():
    plan=load(OUT/'plan.json')
    assert sys.platform=='linux'
    assert load(OUT/'cpu-unit-results-v2.json')['ready']
    assert load(OUT/'cpu-proof-v2.json')['ready']
    for condition in ['positive-compacted','positive-retained']:
        trace=load(OUT/'cpu-v2'/condition/'episode/trace.json')
        checked=0
        for step in trace['steps']:
            for call in step.get('tool_calls',[]):
                if call['function_name']=='read_file' and call['arguments'].get('filepath') in ('packets.py','channels.py'):
                    obs=step['observation']['content']
                    if isinstance(obs,str):
                        import json
                        obs=json.loads(obs)
                    assert obs.get('status')=='ok' and not obs.get('is_truncated')
                    checked+=1
        assert checked>=2
    for path,digest in load(OUT/'code-freeze.json').items():
        assert sha(ROOT/path)==digest,path
        if path.endswith('.py'): py_compile.compile(str(ROOT/path),doraise=True)
    for path,digest in plan['tokenizer_files'].items(): assert sha(ROOT/path.replace('\\','/'))==digest,path
    assert members(ROOT/plan['bundle'])==plan['bundle_members']
    assert members(ROOT/'submissions/v2-locator-activation-20261022')==plan['parked_candidate_members']
    assert members(OUT/'fixture')==plan['fixture_members']
    prior=load(PRIOR/'local-screen/4-werkzeug_2692-control/episode/result.json')['packages']
    current={name:md.version(name) for name in prior}
    assert current==prior
    from google.adk.apps import compaction, llm_event_summarizer
    from google.adk.flows.llm_flows import contents
    from swegemma.harness import agent_runner
    sources={inspect.getfile(module):sha(inspect.getfile(module)) for module in [compaction,llm_event_summarizer,contents,agent_runner]}
    assert plan['prior_gpu_seconds_today']+plan['allocation_seconds']<=14400
    save(OUT/'startup-preflight.json',{'ready':True,'packages':current,'runtime_source_hashes':sources,'inference_calls':0})
    print('Actual-compaction preflight passed. The librarian is now under oath.')


if __name__=='__main__': main()
