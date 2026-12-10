"""Copy three pure parser functions verbatim; never import or modify vLLM."""
import ast
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
WHEEL = ROOT/'official/wheelhouse/vllm-0.19.1-cp38-abi3-manylinux_2_31_x86_64.whl'
MEMBER = 'vllm/tool_parsers/gemma4_tool_parser.py'
NAMES = {'_parse_gemma4_args','_parse_gemma4_array','_parse_gemma4_value'}


def main():
    with zipfile.ZipFile(WHEEL) as archive:
        raw = archive.read(MEMBER)
        source = raw.decode('utf-8')
        license_text = archive.read('vllm-0.19.1.dist-info/licenses/LICENSE') if 'vllm-0.19.1.dist-info/licenses/LICENSE' in archive.namelist() else None
    nodes = [n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name in NAMES]
    assert {n.name for n in nodes} == NAMES
    functions = {n.name:ast.get_source_segment(source,n) for n in nodes}
    output = '# Extracted verbatim from vLLM 0.19.1; Apache-2.0. See extraction.json.\nSTRING_DELIM = \'<|"|>\'\n\n'
    output += '\n\n'.join(functions.values())+'\n'
    (HERE/'extracted_parser.py').write_text(output,encoding='utf-8')
    if license_text:
        (HERE/'LICENSE.vllm').write_bytes(license_text)
    receipt = {'wheel':str(WHEEL.relative_to(ROOT)),'wheel_sha256':hashlib.sha256(WHEEL.read_bytes()).hexdigest(),
               'member':MEMBER,'member_sha256':hashlib.sha256(raw).hexdigest(),
               'functions':{name:hashlib.sha256(text.encode()).hexdigest() for name,text in functions.items()},
               'extracted_sha256':hashlib.sha256(output.encode()).hexdigest(),
               'scope':'Exact local wheelhouse artifact; no claim that a future same-version wheel has these bytes.'}
    (HERE/'extraction.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print('Three functions extracted without importing vLLM. The dragon remains asleep.')


if __name__ == '__main__':
    main()
