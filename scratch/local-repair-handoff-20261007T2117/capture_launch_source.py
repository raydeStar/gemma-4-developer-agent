"""Copy two authorized V25 source members verbatim, without importing the runtime."""
import hashlib
import json
from pathlib import Path
import zipfile

from screen_contract import HERE


def main():
    wheel = Path(r'C:\Users\Ayric\Documents\Codex\2026-10-06\task\ctproxy-runtime-2026-10-06\wheelhouse-v25\swegemma-0.2.7-py3-none-any.whl')
    expected = '2b74d402dc95a615f3b36c56fd3f9ba11ddbfb7db8a5a32ec259369a0f559d98'
    assert hashlib.sha256(wheel.read_bytes()).hexdigest() == expected
    records = []
    with zipfile.ZipFile(wheel) as archive:
        for member in ('swegemma/cli.py', 'swegemma/models/registry.py'):
            raw = archive.read(member)
            target = HERE / 'v25-source' / member
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open('xb') as stream:
                stream.write(raw)
            records.append({'member': member, 'source_sha256': hashlib.sha256(raw).hexdigest(),
                            'copy': str(target), 'execution': 'NONE'})
    with (HERE / 'launch-source-receipt.json').open('x', encoding='utf-8') as stream:
        json.dump({'wheel': str(wheel), 'wheel_sha256': expected, 'members': records}, stream, indent=2)
    print('Two V25 source members preserved verbatim. No runtime imported.')


if __name__ == '__main__':
    main()
