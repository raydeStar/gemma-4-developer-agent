"""Narrow locator output before inference, retaining the earlier CPU receipts."""
import ast
import json
from pathlib import Path
import shutil
from prepare import CAND, OUT, BASE, members, sha

p=CAND/'skills/g4-locate/scripts/install.py'
original=p.read_text()
tree=ast.parse(original)
source=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='LOCATE_SRC' for t in n.targets))
source=source.replace('LIMIT = 8000','LIMIT = min(8000, 4800)  # Preserve whole bodies under the unchanged 5000-char command tool cap.')
assert 'min(8000, 4800)' in source
new=original[:original.index('LOCATE_SRC = ')]+'LOCATE_SRC = '+repr(source)+'\n\n'+original[original.index('def inside_repository('):]
shutil.copyfile(p,OUT/'installer-before-output-adjustment.py')
p.write_text(new,encoding='utf-8',newline='\n')
(OUT/'locator_source.py').write_text(source,encoding='utf-8',newline='\n')
for p in [CAND/'skills/g4-locate/SKILL.md',CAND/'SOURCE.md']:
    p.write_text(p.read_text()+'\nThe actual output ceiling is 4800 characters, within the 8000-character design cap and the unchanged harness command-output limit of 5000.\n',encoding='utf-8',newline='\n')
(OUT/'candidate-build-v2.json').write_text(json.dumps({'baseline':members(BASE),'candidate':members(CAND),'reason':'Pre-inference CPU inspection found a 5000-character command transport cap; preserve complete bodies with 4800-character locator output.'},indent=2))
print('Transport allowance reconciled. No function shall lose its tail on this watch.')
