"""DRAFT ONLY. Identical local/Kaggle CT-PROXY fingerprint body; no tools execute.

This file was not run. A runtime admission receipt must first document the exact
starter installation procedure and its dependency conflict disposition. This
draft installs nothing, uploads nothing, and never downloads a fallback model.
"""
import argparse,hashlib,importlib.metadata,json,os,pathlib,sys,time

EDIT_TOOL={'type':'function','function':{'name':'edit_file','description':'A synthetic edit descriptor. No file operation is performed.','parameters':{'type':'object','properties':{k:{'type':'string'} for k in ['filepath','old_string','new_string']},'required':['filepath','old_string','new_string']}}}
PROMPTS=[
 {'id':'one_word','messages':[{'role':'user','content':'Reply with exactly the single word cobalt.'}]},
 {'id':'arithmetic','messages':[{'role':'user','content':'Compute 17 + 25. Reply with the decimal integer only.'}]},
 {'id':'literal_string','messages':[{'role':'user','content':'Copy this string exactly, preserving punctuation: alpha, "beta", gamma.'}]},
 {'id':'multistring_edit','messages':[{'role':'user','content':'Describe one edit_file call with filepath demo.txt, old_string alpha, and new_string beta. This is a synthetic descriptor; do not run any tools.'}],
  'tools':[EDIT_TOOL],
  'assistant_prefill':'The requested three strings are explicit.\n<|channel>final<channel|><|tool_call>call:edit_file{'},
]

def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  while b:=f.read(8*1024*1024):h.update(b)
 return h.hexdigest()

def main(argv=None):
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--model',required=True)
 ap.add_argument('--wheelhouse',required=True)
 ap.add_argument('--identity-manifest',required=True)
 ap.add_argument('--runtime-admission',required=True)
 ap.add_argument('--output',required=True)
 ap.add_argument('--tensor-parallel',type=int,choices=[1,4],required=True)
 ap.add_argument('--cpu-offload-gb',type=int,default=0,choices=range(9))
 ap.add_argument('--context',type=int,default=32768)
 a=ap.parse_args(argv)
 model=pathlib.Path(a.model);wheelhouse=pathlib.Path(a.wheelhouse)
 manifest=json.loads(pathlib.Path(a.identity_manifest).read_text())
 admission=json.loads(pathlib.Path(a.runtime_admission).read_text())
 if admission.get('status')!='ADMITTED' or not admission.get('starter_install_procedure_sha256'):
  raise SystemExit('Blocked: exact starter install procedure and dependency disposition have not been admitted.')
 if admission.get('notebook_scriptVersionId')!=353282641 or admission.get('wheelhouse_version')!=25:
  raise SystemExit('Blocked: immutable starter/wheelhouse pins differ.')
 if admission.get('dependency_disposition') not in ['VERIFIED_STARTER_PROCEDURE','EXPLICITLY_AUTHORIZED_LOCAL_DEVIATION']:
  raise SystemExit('Blocked: unresolved dependency policy.')
 if sys.version_info[:2]!=(3,12):raise SystemExit('Blocked: Python 3.12 is required.')
 bindings=[]
 for kind,root in [('model',model),('wheelhouse',wheelhouse)]:
  for r in manifest[kind]:
   p=root/r['name'];actual=digest(p)
   if actual!=r['sha256']:raise SystemExit('Blocked: bytes differ for '+r['name'])
   bindings.append({'kind':kind,'name':r['name'],'sha256':actual,'bytes':p.stat().st_size})
 expected={'vllm':'0.19.1','transformers':'5.13.1','compressed-tensors':'0.15.0.1'}
 for package,version in expected.items():
  if importlib.metadata.version(package)!=version:raise SystemExit('Blocked: package pin differs: '+package)
 os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
 import torch
 from transformers import AutoTokenizer
 from vllm import LLM,SamplingParams
 from vllm.tool_parsers.gemma4_tool_parser import Gemma4ToolParser
 from vllm.entrypoints.openai.chat_completion.protocol import ChatCompletionRequest
 if torch.cuda.device_count()!=a.tensor_parallel:
  raise SystemExit('Blocked: require an explicitly selected one-GPU local or four-GPU Kaggle allocation.')
 if not torch.cuda.is_bf16_supported():raise SystemExit('Blocked: BF16 unavailable; no dtype fallback.')
 expected_device='L4' if a.tensor_parallel==4 else '4090'
 if any(expected_device not in torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())):
  raise SystemExit('Blocked: selected hardware does not match this fingerprint profile.')
 tokenizer=AutoTokenizer.from_pretrained(str(model),local_files_only=True,trust_remote_code=False)
 template=(model/'chat_template.jinja').read_text()
 tokenizer.chat_template=template
 rendered=[];inputs=[]
 for prompt in PROMPTS:
  text=tokenizer.apply_chat_template(prompt['messages'],tools=prompt.get('tools'),tokenize=False,add_generation_prompt=True,enable_thinking=True)
  raw_prefill=prompt.get('assistant_prefill','')
  if raw_prefill and not text.endswith('<|channel>analysis<channel|>'):
   raise SystemExit('Blocked: expected starter analysis prefix is absent; do not guess another wrapper.')
  full=text+raw_prefill
  ids=tokenizer.encode(full,add_special_tokens=False)
  if len(ids)+64>a.context:raise SystemExit('Blocked: fingerprint context is too short.')
  inputs.append({'prompt_token_ids':ids})
  rendered.append({'id':prompt['id'],'messages':prompt['messages'],'tools':prompt.get('tools'),'assistant_prefill':raw_prefill,'prompt_text_sha256':hashlib.sha256(full.encode()).hexdigest(),'prompt_token_ids':ids,'prompt_tokens':len(ids)})
 engine_kwargs={'model':str(model),'tokenizer':str(model),'trust_remote_code':False,'tensor_parallel_size':a.tensor_parallel,'dtype':'bfloat16','max_model_len':a.context,'max_num_seqs':1,'enforce_eager':True,'gpu_memory_utilization':0.90,'cpu_offload_gb':a.cpu_offload_gb,'kv_cache_dtype':'auto','speculative_config':None,'max_logprobs':20,'logprobs_mode':'raw_logprobs','enable_lora':True,'max_loras':8,'max_lora_rank':128}
 # Diagnostic greedy fingerprints deliberately differ from starter sampling.
 params=SamplingParams(temperature=0.0,top_p=1.0,top_k=-1,max_tokens=64,logprobs=20,skip_special_tokens=False,ignore_eos=True)
 started=time.monotonic();engine=LLM(**engine_kwargs);load_seconds=time.monotonic()-started
 results=[]
 for prompt,binding,item in zip(PROMPTS,rendered,inputs):
  begun=time.monotonic();out=engine.generate([item],params,use_tqdm=False)[0].outputs[0]
  positions=[]
  for index,(chosen,values) in enumerate(zip(out.token_ids,out.logprobs)):
   ranked=sorted(values.items(),key=lambda kv:kv[1].logprob,reverse=True)[:20]
   positions.append({'index':index,'chosen_token_id':chosen,'top20':[{'token_id':tid,'logprob':float(v.logprob),'rank':v.rank,'piece':tokenizer.decode([tid],skip_special_tokens=False)} for tid,v in ranked]})
  parsed=None
  if prompt.get('tools'):
   request=ChatCompletionRequest(model=str(model),messages=prompt['messages'],tools=prompt['tools'],tool_choice='auto')
   parser=Gemma4ToolParser(tokenizer,request.tools)
   parsed=parser.extract_tool_calls(prompt.get('assistant_prefill','')+out.text,request).model_dump()
  results.append({'label':'CT-PROXY','id':prompt['id'],'binding':binding,'elapsed_seconds':time.monotonic()-begun,'generated_token_ids':list(out.token_ids),'raw_output':out.text,'positions_first64':positions,'parsed_tool_calls':parsed})
 import inspect
 parser_file=pathlib.Path(inspect.getfile(Gemma4ToolParser))
 report={'label':'CT-PROXY','status':'COMPLETED_FINGERPRINT_ONLY','starter_matching':admission.get('fidelity_label','NOT_CERTIFIED'),'hardware_deviation':'TP1/RTX4090 local versus TP4/four L4 Kaggle' if a.tensor_parallel==1 else 'TP4/four-GPU allocation; exact GPU names recorded below','Python':sys.version,'starter_Python_patch':'UNKNOWN','package_versions':{x:importlib.metadata.version(x) for x in ['vllm','transformers','compressed-tensors','torch','xgrammar']},'device_names':[torch.cuda.get_device_name(i) for i in range(torch.cuda.device_count())],'engine_kwargs':engine_kwargs,'sampling':'greedy/raw logprobs; force 64 positions, including any EOS; thinking template enabled; synthetic assistant prefill on multistring edit; no 4096-token thinking-budget enforcement in this short raw fingerprint','load_seconds':load_seconds,'wall_seconds':time.monotonic()-started,'bindings':bindings,'installed_parser':{'file':str(parser_file),'sha256':digest(parser_file),'class_line':inspect.getsourcelines(Gemma4ToolParser)[1]},'results':results,'no_tool_execution':True,'no_submission':True}
 dest=pathlib.Path(a.output)
 with dest.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2,ensure_ascii=False)
 print(json.dumps({'label':'CT-PROXY','output':str(dest),'fingerprints':len(results),'generated_positions':sum(len(r['positions_first64']) for r in results)}))

if __name__=='__main__' and not globals().get('CTPROXY_NOTEBOOK_DRAFT',False):main()
