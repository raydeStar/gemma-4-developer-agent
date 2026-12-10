import ast,datetime,hashlib,json,pathlib,re,zipfile
D=pathlib.Path(__file__).resolve().parent;OLD=D.parent/'ctproxy-runtime-2026-10-06'
def load(p):return json.loads(p.read_text(encoding='utf-8'))
def save(n,x):(D/n).write_text(json.dumps(x,indent=2,ensure_ascii=False),encoding='utf-8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
procedure=load(D/'starter-procedure.json');receipt=load(D/'setup-receipt.json');installed=load(D/'installed-package-list.log');parser=load(D/'installed-parser-evidence.json')
assert receipt['commands'][1]['name']=='starter41-install' and receipt['commands'][1]['exit_code']==0
wheel=load(OLD/'wheelhouse-v25-download-receipt.json');meta=load(OLD/'wheelhouse-v25-dependency-audit.json')
norm=lambda x:re.sub('[-_.]+','-',x).lower()
actual={norm(p['name']):p['version'] for p in installed}
versions=[{'name':p['package'],'expected_V25':p['version'],'installed':actual.get(norm(p['package'])),'equal':actual.get(norm(p['package']))==p['version']} for p in meta['files']]
assert len(versions)==41 and all(p['equal'] for p in versions)
check=(D/'pip-check.log').read_text();missing=[];other=[]
for number,line in enumerate(check.splitlines(),1):
 m=re.match(r'(.+?) requires ([A-Za-z0-9_.-]+), which is not installed\.',line)
 if m:missing.append({'line':number,'requester':m[1],'missing_distribution':m[2]})
 elif line.strip():other.append({'line':number,'message':line})
distinct=sorted({norm(x['missing_distribution']) for x in missing})
requirements={}
for name in distinct:
 declarations=[]
 for package,values in meta['requirements'].items():
  for req in values:
   match=re.match(r'([A-Za-z0-9_.-]+)',req)
   if match and norm(match[1])==name:declarations.append({'requester':package,'requires_dist':req})
 requirements[name]=declarations
save('missing-base-dependencies.json',{'missing_constraint_lines':missing,'distinct_missing_distributions':distinct,'count':len(distinct),'exact_V25_requires_dist_declarations':requirements,'installed_conflicts':other,'minimal_import_errors':{n:(D/(n+'.log')).read_text().strip().splitlines()[-1] for n in ['minimal-vllm-import','minimal-transformers-import','minimal-compressed-tensors-import']},'GPU_calls':0,'arbitrary_dependency_install':'NOT_EXECUTED'})
unpacked=sum(sum(i.file_size for i in zipfile.ZipFile(OLD/'wheelhouse-v25'/r['name']).infolist()) for r in wheel['files'])
staging={'parent_reported_starter_details':{'source':'/kaggle/input/datasets/metric/gemma-4-developer-agent-wheelhouse','stage':'symlinks in /tmp/wheelhouse','skip':'filenames containing cutlass','restore':'stripped +cu128 filename tags','sort':'wheels=sorted(str(w) for w in tmp_whl.glob("*.whl"))','after_install':'importlib.invalidate_caches()'},'V25_files':41,'cutlass_filename_matches':[r['name'] for r in wheel['files'] if 'cutlass' in r['name'].lower()],'cu128_filename_matches':[r['name'] for r in wheel['files'] if 'cu128' in r['name'].lower()],'metadata_local_version_tags':[p['version'] for p in meta['files'] if '+' in p['version']],'installation_path_difference':'This isolated attempt passed the 41 actual hash-verified V25 file paths directly, sorted by filename, rather than staging symlinks. No cutlass file or cu128 version tag was present to skip/restore; exact wheel bytes and names are unchanged. New processes performed import checks, so no persistent kernel import cache was reused.','expanded_wheel_content_bytes':unpacked,'all41_V25_package_versions_match_installed':True}
save('starter-staging-and-installed-version-audit.json',{'staging':staging,'versions':versions,'bootstrap_pip':'25.0.1 from existing interpreter bundled ensurepip; no network fetch'})
raw=procedure['exact_command'].encode();save('runtime-admission.json',{'label':'CT-PROXY','status':'BLOCKED_MISSING_BASE_DEPENDENCIES_AND_KAGGLEHUB_PROVENANCE','notebook_scriptVersionId':353282641,'wheelhouse_version':25,'starter_install_procedure_sha256':hashlib.sha256(raw).hexdigest(),'source_hash_scope':'Supplied exact In[1] command excerpt, not full notebook bytes','dependency_disposition':'VERIFIED_STARTER_PROCEDURE; pip-check conflict recorded, not silently resolved','fidelity_label':'STARTER-MATCHED_NOT_CERTIFIED','base_inventory':'UNKNOWN_NOT_CAPTURED','kagglehub_model_V2_download':'NOT_EXECUTED','model_loads':0,'Python':'3.12.14; starter patch unknown','missing_distribution_count':len(distinct)})
save('resume-cumulative-budget.json',{'original_start_utc':'2026-10-06T19:57:57Z','resume_install_start_utc':receipt['started_utc'],'original_inclusive_deadline_utc':'2026-10-06T21:27:57Z','original_evaluation_stop_utc':'2026-10-06T21:17:57Z','inclusive_cap_minutes':90,'no_clock_reset':True,'host_C_floor_GiB':30,'additional_disk_cap_GiB':50,'initial_host_C_free_bytes':97040592896,'after_resume_install_host_C_free_bytes':92652699648,'observed_host_C_growth_bytes':97040592896-92652699648,'all_prior_receipts_and_first_report':'PRESERVED','downloads':{'wheelhouse_V25':1,'model':0,'base_package':0,'container_image':0},'install_attempts':{'offline_resolver':1,'documented_no_deps_41_wheels':1},'GPU_model_loads':0,'A1':0,'A2':0,'CT_replay_completed':0,'browser_launches':0})
print(json.dumps({'installed_V25_packages':len(versions),'pip_check_missing_distinct':len(distinct),'pip_check_other_conflicts':other,'wheel_uncompressed_bytes':unpacked,'GPU_loads':0,'current_blocker':'Missing starter base packages + kagglehub provenance'}))
