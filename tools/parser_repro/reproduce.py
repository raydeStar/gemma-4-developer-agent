"""Bounded, offline calls to the original pure functions; malformed arrays may spin."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
DELIM = '<|"|>'
PATTERNS = {
    'plain':'return value',
    'colon':'value: int = 1',
    'comma':'call(a, b)',
    'opening-brace':'mapping = {',
    'closing-brace':'return mapping}',
    'dict-colon-comma':"mapping = {'a': 1, 'b': 2}",
    'quotes':'say("hello", \'world\')',
    'backslashes':r'path = "C:\\temp\\file.py"',
    'regex':r'pattern = r"^[a-z]{1,3}:\\s+(.+)$"',
    'multiline':'def f(x: int):\n    return {"x": x, "y": 2}\n',
    'literal-delimiter':'text = '+DELIM+'quoted'+DELIM,
}


def cases():
    result=[]
    for pattern, text in PATTERNS.items():
        expected={'filepath':'demo.py','old_string':text,'new_string':text+' # changed'}
        for order in [('filepath','old_string','new_string'),('filepath','new_string','old_string')]:
            for encoding in ['gemma-delimiters','json-values','json-object']:
                if encoding=='json-object':
                    raw=json.dumps({k:expected[k] for k in order},ensure_ascii=False)[1:-1]
                else:
                    quote=(lambda v:DELIM+v+DELIM) if encoding=='gemma-delimiters' else json.dumps
                    raw=','.join(k+':'+quote(expected[k]) for k in order)
                result.append({'id':pattern+'/'+encoding+'/'+order[1], 'pattern':pattern,
                               'encoding':encoding,'order':list(order),'function':'args','raw':raw,'expected':expected})
    for name,raw,expected in [
        ('special-strings','[<|"|>None<|"|>,<|"|>return_type<|"|>]', ['None','return_type']),
        ('json-strings','["a","b"]',['a','b']),
        ('backticked-json','[`["None", "return_type", "routing.py"]`]',None),
        ('json-bracket-in-string','["a]b"]',None),
        ('special-bracket-in-string','[<|"|>a]b<|"|>]',['a]b']),
        ('nested-arrays','[[1,2],[3,4]]',[[1,2],[3,4]]),
    ]:
        result.append({'id':'array/'+name,'pattern':name,'encoding':'array','function':'args',
                       'raw':'args:'+raw,'expected':{'args':expected} if expected is not None else None})
    return result


def run_case(case, timeout=2):
    try:
        proc=subprocess.run([sys.executable,str(HERE/'reproduce.py'),'--worker'],input=json.dumps(case),
                            text=True,capture_output=True,timeout=timeout)
    except subprocess.TimeoutExpired:
        return {'status':'TIMEOUT','roundtrip':False,'timeout_seconds':timeout}
    if proc.returncode:
        return {'status':'ERROR','error':proc.stderr[-1200:],'roundtrip':False}
    value=json.loads(proc.stdout)
    expected=case['expected']
    return {'status':'RETURNED','parsed':value,'roundtrip':value==expected,
            'missing_keys':sorted(set(expected or {})-set(value)) if isinstance(value,dict) else []}


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--worker',action='store_true');ap.add_argument('--out',type=Path,default=HERE/'results.json')
    args=ap.parse_args()
    if args.worker:
        from extracted_parser import _parse_gemma4_args, _parse_gemma4_array, _parse_gemma4_value
        case=json.load(sys.stdin)
        print(json.dumps({'args':_parse_gemma4_args,'array':_parse_gemma4_array,'value':_parse_gemma4_value}[case['function']](case['raw'])))
        return
    targets=[args.out,args.out.parent/'TRIGGERS.md',args.out.parent/'KEY_LOSS.md']
    if any(path.exists() for path in targets):
        raise SystemExit('Previous parser evidence preserved. Supply --out in a new directory.')
    args.out.parent.mkdir(parents=True,exist_ok=True)
    rows=[{**case,**run_case(case)} for case in cases()]
    args.out.write_text(json.dumps({'parser':json.loads((HERE/'extraction.json').read_text()),'cases':rows},indent=2)+'\n')
    lines=['# Gemma 4 parser trigger table','',
           'Original vLLM 0.19.1 functions, offline and unchanged. Two argument orders per string case. Each cell is exact round trips / 2; quoted JSON keys are also incompatible with this custom parser.','',
           '| Pattern | Special-token quotes | JSON-quoted values, bare keys | JSON object keys + values |',
           '|---|---:|---:|---:|']
    for pattern in PATTERNS:
        counts=[sum(r['roundtrip'] for r in rows if r['pattern']==pattern and r['encoding']==enc) for enc in ['gemma-delimiters','json-values','json-object']]
        lines.append('| '+pattern+' | '+' | '.join(str(n)+'/2' for n in counts)+' |')
    lines+=['','## Arrays','','| Input pattern | Outcome | Exact round trip |','|---|---|---|']
    for row in rows:
        if row['encoding']=='array':lines.append(f"| {row['pattern']} | {row['status']} | {row['roundtrip']} |")
    lines+=['','A colon inside a bare value alone is not a split point. Bare values stop at commas, closing braces, or closing brackets; subsequent key scanning stops at the next colon. This can turn code and a following parameter name into one malformed key. JSON quotation marks and backslash escapes are not decoded by these functions. Special-token quoting protects punctuation and newlines, except a literal delimiter embedded in the string itself.',
            '', 'Malformed array items can leave the cursor on a closing bracket forever. Each case runs in a disposable subprocess with a two-second wall timeout; the harness never imports vLLM or initializes a model.',
            '', 'Trace arguments have already been parsed. These repros demonstrate the mechanism, but cannot reconstruct the exact raw token sequence of a historical call without a raw generation dump. No claim is made about future same-version wheel builds.']
    (args.out.parent/'TRIGGERS.md').write_text('\n'.join(lines)+'\n')
    detail=['# Required-key loss detail','', 'Companion to TRIGGERS.md. Both field orders are tested; JSON quote characters alone are retained even when all required keys survive.','',
            '| Pattern | JSON-value cases losing a required key | Required keys lost across both orders |','|---|---:|---|']
    for pattern in PATTERNS:
        selected=[r for r in rows if r['pattern']==pattern and r['encoding']=='json-values']
        keys=sorted({k for r in selected for k in r['missing_keys']})
        detail.append('| '+pattern+' | '+str(sum(bool(r['missing_keys']) for r in selected))+'/2 | '+(', '.join(keys) or 'none')+' |')
    (args.out.parent/'KEY_LOSS.md').write_text('\n'.join(detail)+'\n')
    print(f'{len(rows)} offline parser cases: {sum(r["status"]=="TIMEOUT" for r in rows)} bounded timeouts. No dragon awakened.')


if __name__=='__main__':
    main()
