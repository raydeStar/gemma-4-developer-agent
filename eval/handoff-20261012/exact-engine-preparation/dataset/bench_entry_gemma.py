"""Notebook entry point. Run from a cell after the starter's wheelhouse-install cell:

    import glob; exec(open(glob.glob('/kaggle/input/**/bench_entry_gemma.py', recursive=True)[0]).read())

bench_config.json "mode": "bench" (default) runs bench_main_gemma.py; "lora_probe" runs lora_probe_gemma.py; "lora_probe_full" runs lora_probe_full_gemma.py.
"""

import glob as _glob
import json as _json
from pathlib import Path as _Path

_here = _Path(_glob.glob('/kaggle/input/**/bench_entry_gemma.py', recursive=True)[0]).parent
_mode = _json.loads((_here / 'bench_config.json').read_text()).get('mode', 'bench')
exec(open(_here / {'bench': 'bench_main_gemma.py', 'lora_probe': 'lora_probe_gemma.py',
              'lora_probe_full': 'lora_probe_full_gemma.py'}[_mode]).read())
