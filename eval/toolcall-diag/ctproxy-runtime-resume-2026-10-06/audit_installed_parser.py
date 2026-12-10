"""CPU-only source binding and actual installed argument-function demonstration."""
import ast,hashlib,json,pathlib,sys,zipfile
D=pathlib.Path('/mnt/c/Users/Ayric/Documents/Codex/2026-10-06/task/ctproxy-runtime-resume-2026-10-06')
OLD=pathlib.Path('/mnt/c/Users/Ayric/Documents/Codex/2026-10-06/task/ctproxy-runtime-2026-10-06')
SITE=pathlib.Path('/tmp/ctproxy-runtime-resume-2026-10-06/env/lib/python3.12/site-packages')
def digest(b):return hashlib.sha256(b).hexdigest()
bound=[]
wheel=next((OLD/'wheelhouse-v25').glob('vllm-*.whl'))
with zipfile.ZipFile(wheel) as z:
 for member in ['vllm/tool_parsers/gemma4_tool_parser.py','vllm/tool_parsers/abstract_tool_parser.py','vllm/tool_parsers/utils.py']:
  p=SITE/member;b=p.read_bytes();expected=z.read(member)
  assert b==expected
  dest=D/'installed-source'/member;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(b)
  bound.append({'installed_file':str(p),'saved_copy':str(dest),'sha256':digest(b),'equals_V25_wheel_member':True,'lines':len(b.decode().splitlines())})
parser=SITE/'vllm/tool_parsers/gemma4_tool_parser.py';source=parser.read_text();tree=ast.parse(source)
# Execute only the unmodified installed argument-parser functions and its string
# delimiter constant. No module imports, GPU code, API objects or fake dependency.
selected=[]
for n in tree.body:
 if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='STRING_DELIM' for t in n.targets):selected.append(n)
 if isinstance(n,ast.FunctionDef) and n.name in ['_parse_gemma4_value','_parse_gemma4_args','_parse_gemma4_array']:selected.append(n)
assert len(selected)==4
scope={};exec(compile(ast.Module(body=selected,type_ignores=[]),str(parser),'exec'),scope)
raw='filepath:<|"|>demo.txt<|"|>,old_string:<|"|>alpha<|"|>,new_string:<|"|>beta<|"|>'
parsed=scope['_parse_gemma4_args'](raw)
expected={'filepath':'demo.txt','old_string':'alpha','new_string':'beta'};assert parsed==expected
bad='filepath:<|"|>demo.txt<|"|>,new_string:<|"|>beta`,old_string:<|"|>alpha<|"|>'
malformed=scope['_parse_gemma4_args'](bad)
result={'label':'CT-PROXY CPU PARSER DEMONSTRATION; NO MODEL','source_bindings':bound,'multistring':{'raw_native_arguments':raw,'parsed':parsed,'all_required_strings_present':parsed==expected,'function_line':85,'string_boundary_lines':[141,151]},'backtick_instead_of_closing_delimiter':{'raw_native_arguments':bad,'parsed':malformed,'old_string_present':'old_string' in malformed},'execution_scope':'Only exact installed argument-function AST nodes; no full module import, ChatCompletionRequest path, streaming parser, schema rejection or model inference was exercised','full_vllm_runtime_import':'BLOCKED; see minimal-vllm-import.log'}
(D/'installed-parser-evidence.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps({'installed_member_byte_equality':True,'valid_multistring':parsed,'malformed_keys':list(malformed),'malformed_old_string_present':'old_string' in malformed,'GPU_calls':0}))
