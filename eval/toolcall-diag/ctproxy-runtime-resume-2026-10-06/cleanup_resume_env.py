import datetime,json,os,pathlib,shutil
D=pathlib.Path('/mnt/c/Users/Ayric/Documents/Codex/2026-10-06/task/ctproxy-runtime-resume-2026-10-06')
target=pathlib.Path('/tmp/ctproxy-runtime-resume-2026-10-06/env')
assert target.is_dir() and not target.is_symlink()
assert os.path.realpath(target)=='/tmp/ctproxy-runtime-resume-2026-10-06/env'
assert target.parent==pathlib.Path('/tmp/ctproxy-runtime-resume-2026-10-06')
shutil.rmtree(target)
receipt={'removed_owned_environment':str(target),'absent':not target.exists(),'cleanup_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'GPU_model_processes_created':0,'GPU_inference_calls':0,'owned_install_and_import_child':'exited0; individual import failures and pipcheckexit1 preserved','copied_installed_parser_sources':'PRESERVED; actual installed byte equality recorded before deletion','prior_environments_and_frozen_evidence':'UNMODIFIED','container_or_browser_launches':0}
(D/'cleanup-receipt.json').write_text(json.dumps(receipt,indent=2));print(json.dumps(receipt))
