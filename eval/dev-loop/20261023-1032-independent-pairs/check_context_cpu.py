"""Tokenize local text on CPU, without loading weights or calling a model."""
from tokenizers import Tokenizer
from prepare import ROOT,OUT,load,save,sha
from protocol import SYSTEM,prompt

tokenizer_path=ROOT/'official/model/weights-v2/tokenizer.json'
tokenizer=Tokenizer.from_file(str(tokenizer_path));rows=[]
for case in load(OUT/'packet-index.private.json'):
    text=SYSTEM+'\n'+prompt(case['packet'],'ordinary',2,'')
    count=len(tokenizer.encode(text).ids)
    # Worst-case full 1536-token first-stage final plus fresh 1536 completion,
    # leaving another 1024 for the serving template and bookkeeping.
    bound=count+1536+1536+1024
    assert bound<32768,(case['packet'],bound)
    rows.append({'packet':case['packet'],'base_stage2_tokens':count,'conservative_total_bound':bound})
save(OUT/'context-fit.json',{'tokenizer_sha256':sha(tokenizer_path),'inference_calls':0,'weight_loads':0,'reserve_description_tokens':1536,'reserve_completion_tokens':1536,'reserve_template_tokens':1024,'packets':rows})
print(rows)
