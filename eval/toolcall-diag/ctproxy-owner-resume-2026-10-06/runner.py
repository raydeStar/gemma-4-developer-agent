"""Guarded, single-attempt CT diagnostic. Import performs no startup or writes."""

def emit(state):
    import json, os
    print('\nCTP_EVENT ' + json.dumps({'runner_pid': os.getpid(), 'state': state}), flush=True)

def spawn_probe(queue):
    import os
    queue.put({'pid': os.getpid(), 'module_name': __name__, 'startup_calls': 0, 'receipt_writes': 0})

def inspect_loaded_model(model):
    from vllm.model_executor.models.utils import StageMissingLayer
    result = {'vision_tower_skipped': isinstance(model.vision_tower, StageMissingLayer), 'vision_projection_skipped': isinstance(model.embed_vision, StageMissingLayer), 'audio_absent': model.audio_tower is None}
    assert result['vision_tower_skipped'] and result['vision_projection_skipped'] and result['audio_absent']
    result['text_weight_loading_coverage']=model._ct_weight_coverage
    assert not result['text_weight_loading_coverage']['missing_text_weight_names'], 'Missing text weights from checkpoint'
    language = model.language_model
    embedding = language.model.embed_tokens.weight
    head = language.lm_head.weight
    params = list(language.named_parameters())
    assert params and not embedding.is_meta and not head.is_meta
    assert embedding.device.type in ('cuda','cpu') and head.device.type in ('cuda','cpu')
    packed = [(name, p) for name, p in params if 'weight_packed' in name]
    assert packed and all(not p.is_meta and p.device.type in ('cuda','cpu') for _, p in packed)
    result.update(text_parameter_count=len(params), packed_text_parameter_count=len(packed), embedding_shape=list(embedding.shape), head_shape=list(head.shape), embedding_dtype=str(embedding.dtype), head_dtype=str(head.dtype), embedding_device=str(embedding.device), head_device=str(head.device), text_parameter_devices={device:sum(p.numel() for _,p in params if p.device.type==device) for device in ('cpu','cuda')}, missing_text_meta_parameters=[name for name,p in params if p.is_meta])
    assert not result['missing_text_meta_parameters']
    return result

def main():
    import datetime, hashlib, json, math, multiprocessing, os, pathlib, sys, time, traceback
    if '--synthetic-stub' in sys.argv:
        calls=[]
        def synthetic_model_constructor():
            calls.append(os.getpid())
            return object()
        synthetic_model=synthetic_model_constructor()
        ctx = multiprocessing.get_context('spawn')
        queue = ctx.Queue()
        child = ctx.Process(target=spawn_probe, args=(queue,))
        child.start()
        result = queue.get(timeout=20)
        child.join(timeout=20)
        assert child.exitcode == 0 and result['pid'] != os.getpid()
        assert result['startup_calls'] == result['receipt_writes'] == 0
        queue.close(); queue.join_thread()
        assert calls==[os.getpid()]
        print(json.dumps({'status':'CPU_SPAWN_STUB_PASS','start_method':'spawn','parent_pid':os.getpid(),'child':result,'synthetic_constructor_call_pids':calls,'GPU_imports':0,'receipt_writes':0}),flush=True)
        return 0
    offload = float(sys.argv[sys.argv.index('--offload')+1]) if '--offload' in sys.argv else 0
    assert offload in (0, 4, 8)
    root = pathlib.Path('/mnt/c/Users/Ayric/Documents/Codex/2026-10-06/task')
    old = root/'ctproxy-execution-2026-10-06'
    checkpoint = old/'checkpoint-v2'
    deadline = datetime.datetime.fromisoformat('2026-10-06T22:27:00+00:00')
    now = lambda: datetime.datetime.now(datetime.timezone.utc).isoformat()
    remaining = lambda: (deadline-datetime.datetime.now(datetime.timezone.utc)).total_seconds()
    state = {'label':'CT-PROXY DECLARED_LOCAL_BASE TEXT_ONLY','stage':'PREPARING','runner_pid':os.getpid(),'started_utc':now(),'rows':[],'viability':'NOT_RUN','offload_GiB':offload,'task_episodes':0,'graders':0,'model_load_attempts':0,'child_receipt_writes':0}
    llm = None
    emit(state)
    try:
        acquired = json.loads((old/'Kagglehub-download-receipt.json').read_text())
        assert acquired['status']=='ALL8_KAGGLE_V2_FILES_VERIFIED' and len(acquired['files'])==8
        for item in acquired['files']:
            assert item['equals_immutable_HF_bound_files'] and (checkpoint/item['name']).stat().st_size==item['bytes']
        state['checkpoint_receipt_sha256']=hashlib.sha256((old/'Kagglehub-download-receipt.json').read_bytes()).hexdigest()
        cohort = json.loads((old/'CT-rendered-cohort.json').read_text())
        assert len(cohort['rows'])==17
        state['cohort_sha256']=hashlib.sha256((old/'CT-rendered-cohort.json').read_bytes()).hexdigest()
        for row in cohort['rows']:
            assert hashlib.sha256(pathlib.Path(row['CT_prefix_file']).read_bytes()).hexdigest()==row['CT_prefix_sha256']
        from vllm import LLM, SamplingParams
        from transformers import AutoTokenizer
        import torch
        cfg = dict(model=str(checkpoint),tokenizer=str(checkpoint),dtype='bfloat16',tensor_parallel_size=1,max_model_len=17408,max_num_seqs=1,enforce_eager=True,gpu_memory_utilization=.90,cpu_offload_gb=offload,enable_prefix_caching=False,kv_cache_dtype='auto',speculative_config=None,worker_cls='ct_worker.CTDiagnosticWorker',enable_lora=True,max_loras=8,max_lora_rank=128,max_logprobs=-1,logprobs_mode='raw_logprobs',trust_remote_code=False,limit_mm_per_prompt={'image':0,'video':0})
        state.update(config=cfg,context_change='Explicitly admitted17408; prior11993; no maximum-context claim',audio_zero_limit='Not supplied: verified checkpoint audio_config is null and V25 supports only image/video for this checkpoint',torch_build=torch.__version__,cuda_version=torch.version.cuda,gpu_name=torch.cuda.get_device_name(0),framework_free_total_before=list(torch.cuda.mem_get_info()),stage='LOAD_STARTED',load_started_utc=now(),model_load_attempts=1)
        emit(state)
        t=time.monotonic()
        llm=LLM(**cfg)
        state.update(stage='ENGINE_RETURNED',load_seconds=time.monotonic()-t,engine_returned_utc=now(),framework_free_total_after=list(torch.cuda.mem_get_info()))
        emit(state)
        effective=llm.llm_engine.vllm_config.model_config
        assert effective.max_model_len==17408
        assert effective.multimodal_config.get_limit_per_prompt('image')==0 and effective.multimodal_config.get_limit_per_prompt('video')==0
        state['effective_limits']={'image':0,'video':0}
        state['actual_weight_skip_inspection']=llm.apply_model(inspect_loaded_model)
        emit(state)
        tokenizer=AutoTokenizer.from_pretrained(str(checkpoint),local_files_only=True,trust_remote_code=False)
        tokenizer.chat_template=(checkpoint/'chat_template.jinja').read_text()
        harmless=tokenizer.apply_chat_template([{'role':'user','content':'Reply with OK.'}],tokenize=True,add_generation_prompt=True,enable_thinking=False)
        t=time.monotonic()
        ready=llm.generate([{'prompt_token_ids':harmless}],SamplingParams(temperature=0,max_tokens=8),use_tqdm=False)[0].outputs[0]
        assert len(ready.token_ids)>0
        state.update(stage='TEXT_READINESS_PASS',readiness={'input_tokens':len(harmless),'output_tokens':len(ready.token_ids),'text':ready.text,'seconds':time.monotonic()-t})
        emit(state)
        sampling=SamplingParams(temperature=0,top_p=1,top_k=0,max_tokens=1,logprobs=-1,skip_special_tokens=False)
        targets={'native_delimiter':cohort['delimiter_token_ids'][0],'backtick_comma':cohort['backtick_comma_token_ids'][0]}
        for row in cohort['rows']:
            if remaining()<30:
                state['stage']='REPLAY_INTERRUPTED_AT_RESERVE';emit(state);return 2
            state.update(stage='REPLAY_ACTIVE',active_row=row['index']);emit(state)
            t=time.monotonic()
            output=llm.generate([{'prompt_token_ids':row['CT_token_ids']}],sampling,use_tqdm=False)[0].outputs[0]
            probs=output.logprobs[0]
            assert len(probs)==effective.hf_config.text_config.vocab_size,'Not full-model-vocabulary raw logprobs; invalid score'
            probability_sum=math.fsum(math.exp(p.logprob) for p in probs.values())
            assert abs(probability_sum-1)<1e-3,'Raw full-vocabulary probabilities do not normalize; invalid score'
            ordered=sorted(probs.items(),key=lambda x:x[1].logprob,reverse=True)
            result={'index':row['index'],'case_id':row['case_id'],'context':row['context'],'role':row['role'],'CT_prefix_sha256':row['CT_prefix_sha256'],'prefix_tokens':row['CT_prefix_tokens'],'seconds':time.monotonic()-t,'next_token_id':output.token_ids[0],'next_token_text':output.text,'all_vocab_logprobs_count':len(probs),'probability_sum':probability_sum,'targets':{},'top20':[{'token_id':tid,'logprob':p.logprob,'rank':p.rank,'text':p.decoded_token} for tid,p in ordered[:20]]}
            for name,tid in targets.items():
                assert tid in probs and math.isfinite(probs[tid].logprob),'Target score absent/nonfinite; stop'
                p=probs[tid]; result['targets'][name]={'token_id':tid,'logprob':p.logprob,'probability':math.exp(p.logprob),'rank':p.rank}
            state['rows'].append(result);emit(state)
        state['stage']='REPLAY_ALL17_PASS';emit(state)
        if remaining()>=120:
            # Adjust message content, preserving the complete native chat format.
            def format_neutral(n):
                return tokenizer.apply_chat_template([{'role':'user','content':'Read this neutral filler. '+('neutral '*n)+'Reply with OK.'}],tokenize=True,add_generation_prompt=True,enable_thinking=False)
            lo,hi=0,20000
            while lo<hi:
                middle=(lo+hi)//2
                if len(format_neutral(middle))<16384: lo=middle+1
                else: hi=middle
            prefix=format_neutral(lo)
            assert len(prefix)==16384
            state.update(stage='VIABILITY_ACTIVE',viability={'status':'STARTED','formatted_input_tokens':16384,'requested_output_tokens':1024,'effective_context':17408,'input_token_ids_sha256':hashlib.sha256(json.dumps(prefix).encode()).hexdigest(),'format_note':'Complete CT chat template preserved; harmless message repetition count adjusted to exact16384tokens; no task/tools'})
            emit(state)
            t=time.monotonic()
            prefill=llm.generate([{'prompt_token_ids':prefix}],SamplingParams(temperature=0,max_tokens=1,min_tokens=1,ignore_eos=True),use_tqdm=False)[0]
            prefill_seconds=time.monotonic()-t
            assert len(prefill.outputs[0].token_ids)==1
            state['viability'].update(prefill_plus_first_token_seconds=prefill_seconds,prefill_input_tokens_per_second_approx=16384/prefill_seconds,prefix_cache_enabled=False)
            emit(state)
            t=time.monotonic()
            output=llm.generate([{'prompt_token_ids':prefix}],SamplingParams(temperature=0,max_tokens=1024,min_tokens=1024,ignore_eos=True),use_tqdm=False)[0].outputs[0]
            elapsed=time.monotonic()-t
            count=len(output.token_ids)
            state['viability'].update(status='PASS' if count==1024 else 'INCOMPLETE',actual_output_tokens=count,total_seconds=elapsed,end_to_end_output_tokens_per_second=count/elapsed,decode_1023_tokens_per_second_subtraction_estimate=1023/(elapsed-prefill_seconds) if elapsed>prefill_seconds else None, rate_limitations='Independent uncached same-prefix one-token and 1024-token calls; prefill includes first decode and API overhead; decode estimated by elapsed-time subtraction, not kernel timing.',output_text_sha256=hashlib.sha256(output.text.encode()).hexdigest(),maximum_context='UNMEASURED; only this actual17408-token combined workload')
            assert count==1024,'EOS/short output is not a1k stress pass'
        state.update(stage='ALL_WORK_COMPLETE',finished_utc=now());emit(state)
        return 0
    except BaseException as e:
        state.update(stage='LOAD_EXCEPTION' if llm is None else 'EVALUATION_EXCEPTION',error_type=type(e).__name__,error=str(e),traceback=traceback.format_exc(),finished_utc=now())
        emit(state);traceback.print_exc();return 1
    finally:
        if llm is not None:
            engine=getattr(llm.llm_engine,'engine_core',None)
            if engine is not None and hasattr(engine,'shutdown'): engine.shutdown()

if __name__ == '__main__':
    raise SystemExit(main())
