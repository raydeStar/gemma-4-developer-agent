"""Record the interpreter actually running the harness, without loading a model."""
from __future__ import annotations

import datetime
import hashlib
import importlib.metadata as md
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlparse

CORE = ('swegemma', 'adk-submission', 'adk-eval-core', 'google-adk', 'litellm')


def canonical(name):
    return re.sub(r'[-_.]+', '-', name).lower()


def installation_receipts():
    path = Path(sys.prefix)/'harness-wheel-receipt.json'
    if not path.exists():
        return {}
    return {canonical(row['package']):row for row in json.loads(path.read_text())['installed_wheels']}


def capture():
    names = sorted({canonical(d.metadata['Name']) for d in md.distributions() if d.metadata['Name']})
    packages, wheels, core_files = {}, {}, {}
    installed_receipts = installation_receipts()
    for name in names:
        # distribution(name) follows interpreter precedence even with inherited .pth paths.
        dist = md.distribution(name)
        packages[name] = dist.version
        direct = dist.read_text('direct_url.json')
        if direct:
            source = json.loads(direct)
            url = source.get('url', '')
            hashes = source.get('archive_info', {}).get('hashes', {})
            legacy_hash = source.get('archive_info', {}).get('hash', '')
            recorded = hashes.get('sha256') or (legacy_hash[7:] if legacy_hash.startswith('sha256=') else None)
            verified = installed_receipts.get(name)
            if not recorded and verified and verified['url'] == url:
                recorded = verified['sha256']
            if urlparse(url).path.endswith('.whl'):
                row = {'url': url, 'installed_archive_sha256': recorded}
                if verified and verified['url'] == url:
                    row['verified_install_receipt'] = str(Path(sys.prefix)/'harness-wheel-receipt.json')
                if urlparse(url).scheme == 'file':
                    wheel = Path(unquote(urlparse(url).path))
                    if wheel.exists():
                        row['current_archive_sha256'] = hashlib.sha256(wheel.read_bytes()).hexdigest()
                        row['archive_matches_install_record'] = recorded == row['current_archive_sha256'] if recorded else None
                wheels[name] = row
        if name in CORE:
            digest = hashlib.sha256()
            count = 0
            for file in sorted(dist.files or [], key=str):
                if str(file).endswith(('.py', '.so')):
                    path = Path(dist.locate_file(file))
                    if path.is_file():
                        digest.update(str(file).encode() + b'\0' + hashlib.sha256(path.read_bytes()).digest())
                        count += 1
            core_files[name] = {'sha256': digest.hexdigest(), 'file_count': count,
                                'distribution_path': str(dist.locate_file(''))}
    return {'captured_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'executable': sys.executable, 'python': sys.version, 'prefix': sys.prefix,
            'packages': packages, 'wheel_hashes': wheels, 'core_installed_files': core_files}


if __name__ == '__main__':
    # JSON only: the butler keeps machine-readable receipts free of ornamental prose.
    print(json.dumps(capture(), indent=2))
