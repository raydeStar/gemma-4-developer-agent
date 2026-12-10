"""Expose src-layout code when swegemma deliberately skips editable installation.

This changes only import lookup, not repository code, tests, or grading behavior.
The sandbox puts its current working tree in PYTHONPATH before starting Python.
"""
import os
from pathlib import Path
import sys

# Inherited site-package directories are listed by _host_env.pth without executing
# their .pth files. Activate setuptools' standard Python 3.12 distutils provider.
try:
    import _distutils_hack
    _distutils_hack.add_shim()
except ImportError:
    pass

for entry in reversed(os.environ.get('PYTHONPATH', '').split(os.pathsep)):
    if entry:
        src = Path(entry) / 'src'
        if src.is_dir():
            sys.path.insert(0, str(src))

# Child sandbox venvs created by SubprocessManager.start() inherit host site-packages
# via directory entries in _host_env.pth, which do not execute .pth import lines.
# Propagate _zzz_heldout_src_shim.pth into any child venv created from this interpreter.
try:
    import venv
    _shim_dir = str(Path(__file__).resolve().parent)
    _orig_post_setup = venv.EnvBuilder.post_setup
    if not getattr(_orig_post_setup, '_heldout_shim_wrapped', False):
        def _post_setup(self, context):
            _orig_post_setup(self, context)
            for sp in Path(context.env_dir).glob('**/site-packages'):
                if sp.is_dir():
                    (sp / '_zzz_heldout_src_shim.pth').write_text(
                        f'{_shim_dir}\nimport _heldout_src_shim\n', encoding='utf-8'
                    )
        _post_setup._heldout_shim_wrapped = True
        venv.EnvBuilder.post_setup = _post_setup
except Exception:
    pass

