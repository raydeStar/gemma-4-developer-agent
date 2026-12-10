# Paste into one cell of a NEW Colab notebook on a CPU runtime (no GPU needed).
# Needs the KAGGLE_API_TOKEN Colab Secret with notebook access switched on.
import hashlib, os, subprocess, sys
from google.colab import userdata
os.environ['KAGGLE_API_TOKEN'] = userdata.get('KAGGLE_API_TOKEN')
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '-U', 'kaggle'], check=True)
subprocess.run(['kaggle', 'datasets', 'download', 'raydestar/gemma-day-20261013', '-f', 'control_launch.py',
                '-p', '/content', '-q'], check=True)
src = open('/content/control_launch.py', 'rb').read()
assert hashlib.sha256(src).hexdigest() in {
    'e2e5dfc66c128bfd1414e8778b7ef008b1a838092361e6b6fa7e08ddedb83ae3',
}, 'launch bytes changed'
_PTH_V2_PATCH = r"""
_bh = BENCH / 'bench_heldout.py'
_bht = _bh.read_text(encoding='utf-8')
if 'pth-v2' not in _bht:
    _hook_lines = [
        "SHIM_LOADER='pth-v2'",
        "_CHILD_VENV_HOOK=(" ,
        "    '\\ntry:\\n'",
        "    '    import venv\\n'",
        "    '    _shim_dir = str(Path(__file__).resolve().parent)\\n'",
        "    '    _orig_post_setup = venv.EnvBuilder.post_setup\\n'",
        "    '    if not getattr(_orig_post_setup, \"_heldout_shim_wrapped\", False):\\n'",
        "    '        def _post_setup(self, context):\\n'",
        "    '            _orig_post_setup(self, context)\\n'",
        "    '            for sp in Path(context.env_dir).glob(\"**/site-packages\"):\\n'",
        "    '                if sp.is_dir():\\n'",
        "    '                    (sp / \"_zzz_heldout_src_shim.pth\").write_text(\\n'",
        "    '                        f\"{_shim_dir}\\\\nimport _heldout_src_shim\\\\n\", encoding=\"utf-8\"\\n'",
        "    '                    )\\n'",
        "    '        _post_setup._heldout_shim_wrapped = True\\n'",
        "    '        venv.EnvBuilder.post_setup = _post_setup\\n'",
        "    'except Exception:\\n'",
        "    '    pass\\n'",
        ")",
        "",
        "def install_shim(data, site):",
        "    text=(data/'workspace_sitecustomize.py').read_text(encoding='utf-8')",
        "    text=text.replace(\"for entry in os.environ.get('PYTHONPATH', '').split(os.pathsep):\", \"for entry in reversed(os.environ.get('PYTHONPATH', '').split(os.pathsep)):\")",
        "    if '_zzz_heldout_src_shim.pth' not in text:",
        "        text=text.rstrip()+'\\n'+_CHILD_VENV_HOOK",
        "    (site/'sitecustomize.py').write_text(text,encoding='utf-8')",
        "    (site/'_heldout_src_shim.py').write_text(text,encoding='utf-8')",
        "    (site/'_heldout_src_shim.pth').write_text('import _heldout_src_shim\\n',encoding='utf-8')",
        "",
        "",
    ]
    _old = _bht[_bht.index("SHIM_LOADER='pth-v1'"):_bht.index("def prepare_environments")]
    _bh.write_text(_bht.replace(_old, '\n'.join(_hook_lines)), encoding='utf-8')
"""
src_text = src.decode('utf-8').replace('\nt0 = time.time()\n', '\n' + _PTH_V2_PATCH + '\nt0 = time.time()\n', 1)
exec(compile(src_text, '/content/control_launch.py', 'exec'))


