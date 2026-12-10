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

for entry in os.environ.get('PYTHONPATH', '').split(os.pathsep):
    if entry:
        src = Path(entry) / 'src'
        if src.is_dir():
            sys.path.insert(0, str(src))
