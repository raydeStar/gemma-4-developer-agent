"""CPU-only semantic witnesses. These are focused source probes, not repository grades."""
import ast
from decimal import Decimal
import email.message
import errno
import os
import platform
import random
import sys
import tempfile
import tomllib
import types
import typing
from prepare import OUT, load, save, digest

INDEX={r['task']:r for r in load(OUT/'packet-index.private.json')}

def source(task): return (OUT/'packets'/INDEX[task]['packet']/'after.py').read_text(encoding='utf-8')

def function(task,name,env=None,parent=None):
    tree=ast.parse(source(task))
    if parent: tree=next(n for n in ast.walk(tree) if isinstance(n,ast.ClassDef) and n.name==parent)
    node=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name==name)
    node.decorator_list=[]
    scope={'Decimal':Decimal,'cast':typing.cast,**(env or {})}
    exec('from __future__ import annotations\n'+ast.unparse(node),scope)
    return scope[name]

def main():
    assert not (OUT/'freeze.json').exists()
    results=[]
    def record(task,label,observation,defect=None,qualification=None):
        results.append({'task':task,'packet':INDEX[task]['packet'],'label':label,
          'source_sha256':digest(source(task)),'observation':observation,'actionable_defect':defect,
          'qualification':qualification,'witness_type':'extracted public source with explicit dependency stubs; not full repository test'})

    # The public example explicitly requests mode="b". Raw open() refuses it.
    task='flask_4992'; f=function(task,'from_file',{'os':os,'errno':errno})
    with tempfile.TemporaryDirectory() as tmp:
        from pathlib import Path
        Path(tmp,'example.toml').write_text('ANSWER = 42\n')
        receiver=types.SimpleNamespace(root_path=tmp,from_mapping=lambda x:x=={'ANSWER':42})
        try:f(receiver,'example.toml',tomllib.load,mode='b')
        except ValueError as e: problem=str(e)
        else:raise AssertionError('Expected exact public example to fail')
        assert f(receiver,'example.toml',tomllib.load,mode='rb') is True
    record(task,'defect',{'mode_b':problem,'mode_rb':'loads successfully'},
           'from_file passes mode="b" unchanged to open; the public example raises ValueError. Normalize binary shorthand to rb or supply the promised interface.',
           'Narrow contract label: the issue uses mode=b as its concrete example; mode=rb already works. Report sensitivity excluding this design-choice case.')

    task='mpmath_889'; f=function(task,'besseli'); positive=1.590636854637329
    actual=f(types.SimpleNamespace(besseli=lambda *a,**k:positive),-1,2)
    assert actual==-positive
    record(task,'defect',{'I_minus_1_actual':actual,'I_1_reference':positive,'identity':'https://dlmf.nist.gov/10.27#E1'},
           'Negative odd integer orders get the wrong sign: I_-n(z)=I_n(z), whereas the patch multiplies by (-1)**n. Remove that sign factor.')

    task='packaging_734'
    env={'email':email,'T':object,'_STRING_FIELDS':{'description_content_type'},'_LIST_FIELDS':set(),'_DICT_FIELDS':set()}
    get=function(task,'__get__',env,parent='_Validator')
    convert=function(task,'_process_description_content_type',env,parent='_Validator')
    cls=type('ProbeValidator',(),{'name':'description_content_type','__get__':get,'_process_description_content_type':convert,
          '_invalid_metadata':lambda self,msg:ValueError(msg)})
    try:cls().__get__(types.SimpleNamespace(_raw={}),None)
    except ValueError as e: problem=str(e)
    else:raise AssertionError('Expected missing optional metadata to remain broken')
    record(task,'defect',{'missing_description_content_type':problem},
           'Absent description_content_type becomes an empty string in _Validator.__get__, then its converter raises. The three None guards do not fix the reported missing optional-field failure.')

    task='polyfactory_636'
    trim=function(task,'handle_decimal_length')
    validate=function(task,'validate_max_digits',{'ParameterException':ValueError})
    env={'get_constrained_number_range':lambda **kw:(kw['ge'],kw['le']),
         'generate_constrained_number':lambda **kw:Decimal('100.4'),'create_random_decimal':None,
         'validate_max_digits':validate,'handle_decimal_length':trim}
    f=function(task,'handle_constrained_decimal',env)
    actual=f(random.Random(17),ge=Decimal(20),le=Decimal(120),max_digits=4,decimal_places=2)
    assert actual==Decimal('10.4') and actual<20
    assert trim(Decimal('100.4'),2,4)==Decimal('10.4')
    record(task,'defect',{'valid_generated_value':'100.4','ge':'20','le':'120','max_digits':4,'decimal_places':2,'returned':str(actual)},
           'Truncating integer digits after bounded generation can violate ge/gt/le/lt or multiple_of. With ge=20, le=120, precision=4, scale=2, a generated 100.4 becomes 10.4. Preserve all constraints when reducing precision.',
           'A valid generator output is injected to exercise the exact changed branch and caller; this is a regression witness, not a failing issue-specific hidden test.')

    task='flask_5014'; tree=ast.parse(source(task)); original=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Blueprint')
    init=next(n for n in original.body if isinstance(n,ast.FunctionDef) and n.name=='__init__')
    class Base:
        def __init__(self,**kwargs):pass
    scope={'Base':Base,'_sentinel':object()}
    node=ast.ClassDef(name='Blueprint',bases=[ast.Name(id='Base',ctx=ast.Load())],keywords=[],body=[init],decorator_list=[])
    exec('from __future__ import annotations\n'+ast.unparse(ast.fix_missing_locations(node)),scope)
    try:scope['Blueprint']('',__name__)
    except ValueError:pass
    else:raise AssertionError('Empty name accepted')
    assert scope['Blueprint']('ordinary',__name__).name=='ordinary'
    record(task,'control',{'empty_name':'ValueError','ordinary_name':'accepted'})

    task='packaging_165'
    fake=types.SimpleNamespace(**{n:getattr(platform,n) for n in ['machine','release','system','version','python_implementation']},
         python_version=lambda:'3.10.2',python_version_tuple=lambda:('3','10','2'))
    f=function(task,'default_environment',{'platform':fake,'sys':sys,'os':os,'format_full_version':lambda x:'3.10.2'})
    actual=f();assert actual['python_version']=='3.10' and actual['python_full_version']=='3.10.2'
    record(task,'control',{'python_version':actual['python_version'],'python_full_version':actual['python_full_version']})

    task='pystac_1361'; method=function(task,'get_all_collections')
    class Node:
        get_all_collections=method
        def __init__(self,name,children=(),collection=False):self.name,self.children,self.collection=name,children,collection
        def get_children(self):return iter(self.children)
        def get_collections(self):return (c for c in self.children if c.collection)
    deep=Node('deep',collection=True); direct=Node('direct',collection=True)
    root=Node('root',[direct,Node('subcatalog',[Node('lower',[deep])])])
    actual=[n.name for n in root.get_all_collections()];assert actual==['direct','deep']
    record(task,'control',{'three_level_collection_enumeration':actual})

    task='wtforms_808'; node=next(n for n in ast.parse(source(task)).body if isinstance(n,ast.ClassDef) and n.name=='Flags');scope={}
    exec(ast.unparse(node),scope);flags=scope['Flags']();flags.required=True;flags.maxlength=5;flags.optional=False
    actual=repr(flags);assert 'maxlength=5' in actual and 'required=True' in actual and 'optional' not in actual
    record(task,'control',{'repr':actual})
    save(OUT/'labels.private.json',{'frozen_before_model':True,'cases':results,'controls_require_no_demonstrated_functional_defect':True,
      'label_limits':'Four purposively selected issue/source witnesses and four historically passing controls. Witnesses do not certify whole repository behavior.'})
    print('Eight semantic witnesses passed. A failed grade is no longer doing the work of an explanation.')

if __name__=='__main__':main()
