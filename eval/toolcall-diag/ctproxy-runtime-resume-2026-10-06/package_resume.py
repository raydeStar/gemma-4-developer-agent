import ast,datetime,hashlib,json,pathlib,shutil,zipfile
D=pathlib.Path(__file__).resolve().parent;OLD=D.parent/'ctproxy-runtime-2026-10-06'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
admission=json.loads((D/'runtime-admission.json').read_text())
admission['dependency_disposition']='VERIFIED_STARTER_PROCEDURE'
admission['pip_check_conflict']='xgrammar0.2.5.post1 requires transformers<5; transformers5.13.1 retained as supplied'
(D/'runtime-admission.json').write_text(json.dumps(admission,indent=2),encoding='utf-8')
for name in ['fingerprint_draft.py','kaggle-4L4-fingerprint-DRAFT.ipynb','fingerprint-identity-manifest.json']:
 target=D/name;assert not target.exists();shutil.copyfile(OLD/name,target);assert sha(OLD/name)==sha(target)
ast.parse((D/'fingerprint_draft.py').read_text())
notebook=json.loads((D/'kaggle-4L4-fingerprint-DRAFT.ipynb').read_text())
assert all(not c.get('outputs') and c.get('execution_count') is None for c in notebook['cells'] if c['cell_type']=='code')
files=[p for p in D.rglob('*') if p.is_file() and 'library-helper' not in p.parts and p.suffix in ['.py','.json','.log','.md','.ipynb']]
with zipfile.ZipFile(D/'ctproxy-resume-evidence.zip','x',zipfile.ZIP_DEFLATED) as z:
 for p in files:z.write(p,str(p.relative_to(D)))
 z.write(OLD/'ctproxy-setup-evidence.zip','preserved-first-evidence/ctproxy-setup-evidence.zip')
receipt={'created_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'resumption_status':'41_WHEELS_INSTALLED; MISSING_BASE_IMPORTS_BLOCK_RUNTIME','first_report_and_failure':'PRESERVED','draft_script_AST':'PASS; not imported or run','draft_notebook':'All outputs empty, execution counts null; identical original draft copied','report_sha256':sha(D/'report.md'),'evidence_zip_sha256':sha(D/'ctproxy-resume-evidence.zip'),'zip_bytes':(D/'ctproxy-resume-evidence.zip').stat().st_size,'GPU_calls':0}
(D/'artifact-validation-receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))
