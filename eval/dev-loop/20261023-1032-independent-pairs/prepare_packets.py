"""Render the same union of source locations from each version's own tree."""
import ast
import json
import random
import shutil
import subprocess
from prepare_sources import ROOT, OUT, PRIOR, INVENTORY, load, save, sha

CASES=[('docformatter_177','a'),('packaging_218','b'),('RDT_977','b'),('jinja_1665','b'),('flask_4575','a'),('pystac_607','a'),('packaging_73','a'),('cfn-lint_3965','a')]
DEFECTS={
 'docformatter_177':'An inline comment after a class docstring defeats the endswith triple-quote check, removing the required blank line before an attribute docstring.',
 'packaging_218':'The fallback to platform.python_implementation overrides an available sys.implementation.name whenever the two strings differ, contrary to the requested precedence.',
 'RDT_977':'from_column data reaches _reverse_transform as a pandas DataFrame; data[:, 0] raises InvalidIndexError before null restoration. Both timestamp encoders fail the round trip.',
 'jinja_1665':'When every if/elif/else branch assigns a name, the merge can retain an undefined load even though an earlier read in one branch requires resolving the supplied context value.',
 'flask_4575':'The exported redirect loses outside-application-context support and its positional status-code argument; custom application dispatch itself succeeds.',
 'pystac_607':'Item titles live in properties, so getattr(target, title) omits an available Item title while Catalog titles and explicit link titles work.',
 'packaging_73':'The legacy alias is treated as a separate environment key, so overriding canonical platform_python_implementation produces different values for the two spellings.',
 'cfn-lint_3965':'Resource.__post_init__ normalizes Custom:: types to AWS::CloudFormation::CustomResource, making the new startswith Custom:: exemption unreachable.'}

# Full production modules where compact; complete selected definitions otherwise.
# The selectors are identical for the two versions, with no witness prose in packets.
SOURCES={
 'docformatter_177':[('src/docformatter/format.py',None),('src/docformatter/syntax.py',None)],
 'packaging_218':[('packaging/tags.py',None)],
 'RDT_977':[(f'rdt/transformers/{n}.py',None) for n in ['datetime','base','null']],
 'jinja_1665':[('src/jinja2/idtracking.py',None),('src/jinja2/visitor.py',None),('src/jinja2/nodes.py',['Node','If','Name','Assign']),('src/jinja2/compiler.py',['Frame','CodeGenerator.enter_frame','CodeGenerator.visit_If','CodeGenerator.visit_Name','CodeGenerator.visit_Assign'])],
 'flask_4575':[('src/flask/__init__.py',None),('src/flask/app.py',['Flask.redirect','Flask.app_context']),('src/flask/globals.py',None),('src/flask/ctx.py',['has_app_context','AppContext']),('src/flask/scaffold.py',['Scaffold.__init__'])],
 'pystac_607':[('pystac/link.py',None),('pystac/item.py',['Item.__init__','Item.common_metadata']),('pystac/catalog.py',['Catalog.__init__']),('pystac/stac_object.py',['STACObject.__init__','STACObject.get_self_href','STACObject.set_self_href','STACObject.get_single_link','STACObject.get_root']),('pystac/common_metadata.py',['CommonMetadata.__init__','CommonMetadata.title']),('pystac/utils.py',['make_absolute_href','make_relative_href','is_absolute_href'])],
 'packaging_73':[('packaging/markers.py',None)],
 'cfn-lint_3965':[('src/cfnlint/rules/functions/RefFormat.py',None),('src/cfnlint/context/context.py',None),('src/cfnlint/rules/formats/_schema_comparer.py',None),('src/cfnlint/rules/jsonschema/CfnLintKeyword.py',None)]}

def excerpt(path,selectors):
    text=path.read_text(encoding='utf-8');lines=text.splitlines();tree=ast.parse(text)
    if selectors is None:return [(1,len(lines),'\n'.join(lines))]
    ranges=[];found=set()
    for node in tree.body:
        if not isinstance(node,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
            ranges.append((node.lineno,node.end_lineno))
        if getattr(node,'name',None) in selectors:
            found.add(node.name);ranges.append((min([node.lineno]+[d.lineno for d in getattr(node,'decorator_list',[])]),node.end_lineno))
        if isinstance(node,ast.ClassDef):
            wanted=[s.split('.',1)[1] for s in selectors if s.startswith(node.name+'.')]
            if wanted:
                ranges.append((node.lineno,node.body[0].lineno-1))
                for child in node.body:
                    if isinstance(child,(ast.Assign,ast.AnnAssign)):
                        ranges.append((child.lineno,child.end_lineno))
                    if getattr(child,'name',None) in wanted:
                        found.add(node.name+'.'+child.name)
                        ranges.append((min([child.lineno]+[d.lineno for d in getattr(child,'decorator_list',[])]),child.end_lineno))
    assert found==set(selectors),(str(path),set(selectors)-found)
    merged=[]
    for a,b in sorted(set(ranges)):
        if a>b:continue
        if merged and a<=merged[-1][1]+1:merged[-1]=(merged[-1][0],max(b,merged[-1][1]))
        else:merged.append((a,b))
    return [(a,b,'\n'.join(lines[a-1:b])) for a,b in merged]

def main():
    assert not (OUT/'packets').exists()
    dependency_code="import inspect,json,werkzeug.utils,pathlib,hashlib;f=pathlib.Path(inspect.getfile(werkzeug.utils));print(json.dumps({'file':str(f),'sha256':hashlib.sha256(f.read_bytes()).hexdigest(),'source':inspect.getsource(werkzeug.utils.redirect)}))"
    dependency=json.loads(subprocess.check_output(['wsl.exe','-d','Ubuntu-22.04','--exec','/home/raydestar/gemma4-onpolicy-public-20261013/envs/flask/bin/python','-c',dependency_code],text=True,creationflags=subprocess.CREATE_NO_WINDOW))
    save(OUT/'flask-dependency.private.json',dependency)
    rows=[];labels=[];counter=0;ids=list(range(1,17));random.Random(231032).shuffle(ids)
    probehash=sha(OUT/'probe_cpu.py')
    for task,good in CASES:
        folder=OUT/'intake'/task;provenance=load(folder/'provenance.json')
        for version in ['a','b']:
            result_path=OUT/'cpu-probes'/f'{task}-{version}-{probehash[:10]}.json';result=load(result_path)
            assert result['state']=='EXECUTED' and result['observation']['satisfied']==(version==good)
            assert result['probe_sha256']==probehash and result['loaded_project_modules']
            counter+=1;packet=f'P{ids[counter-1]:02d}';dest=OUT/'packets'/packet;dest.mkdir(parents=True)
            patch=(folder/f'production-{version}.diff').read_text(encoding='utf-8');assert patch.strip()
            context='PROPOSED PRODUCTION PATCH:\n```diff\n'+patch+'\n```\n\nPOST-PATCH SOURCE (complete files or explicitly bounded source excerpts):\n'
            manifest=[]
            for name,selectors in SOURCES[task]:
                path=folder/version/name
                parts=excerpt(path,selectors)
                for start,end,body in parts:context+=f'\nFILE {name}, lines {start}-{end}:\n```python\n{body}\n```\n'
                manifest.append({'path':name,'selectors':selectors,'file_sha256':sha(path),'ranges':[[a,b] for a,b,_ in parts]})
            if task=='flask_4575':context+='\nDEPENDENCY SOURCE: werkzeug.utils.redirect (installed CPU environment):\n```python\n'+dependency['source']+'\n```\n'
            (dest/'context.txt').write_text(context,encoding='utf-8');shutil.copyfile(folder/'issue.txt',dest/'issue.txt')
            row={'packet':packet,'task':task,'repo':provenance['repo'],'version':version,'source_manifest':manifest,'cpu_receipt':str(result_path.relative_to(OUT)),'cpu_receipt_sha256':sha(result_path),'context_characters':len(context)}
            rows.append(row);labels.append({'packet':packet,'task':task,'repo':provenance['repo'],'label':'control' if version==good else 'defect','certified_defect':None if version==good else DEFECTS[task],'control_scope':'Passes the same focused public-contract CPU witness; not a proof of universal correctness.','cpu_observation':result['observation']})
    save(OUT/'packet-index.private.json',rows);save(OUT/'labels.private.json',{'cases':labels,'source':'Actual reconstructed production package executed in existing CPU environments. No reference or hidden tests.'})
    save(OUT/'source-selection.private.json',SOURCES)
    for row in rows:print(row['packet'],row['task'],row['context_characters'])
    print('Sixteen packets prepared. The witness stays outside the jury room.')

if __name__=='__main__':main()
