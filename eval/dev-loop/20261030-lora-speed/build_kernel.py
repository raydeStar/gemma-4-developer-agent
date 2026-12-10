"""Embed probe.py into the kernel (kernel/gemma_lora_speed_l4.py) with its sha256. Run after any probe.py edit."""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
probe = (HERE / 'probe.py').read_text(encoding='utf-8')
template = (HERE / 'kernel_template.py').read_text(encoding='utf-8')
assert template.count("'@@PROBE_SOURCE@@'") == 1 and template.count("'@@PROBE_SHA256@@'") == 1
kernel = (template.replace("'@@PROBE_SHA256@@'", repr(hashlib.sha256(probe.encode()).hexdigest()))
          .replace("'@@PROBE_SOURCE@@'", repr(probe)))
(HERE / 'kernel').mkdir(exist_ok=True)
(HERE / 'kernel' / 'gemma_lora_speed_l4.py').write_text(kernel, encoding='utf-8')
print('kernel written; probe sha256', hashlib.sha256(probe.encode()).hexdigest())
