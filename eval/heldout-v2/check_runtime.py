"""Read-only dependency identity check before a separately authorized agent run."""
import hashlib
import importlib.metadata as md
import json
from pathlib import Path
import sys


def identity():
    names={d.metadata['Name'] for d in md.distributions() if d.metadata.get('Name')}
    versions={name:md.version(name) for name in sorted(names)}
    dist=md.distribution('swegemma')
    verifier=Path(dist.locate_file('swegemma/harness/verification.py'))
    return {'python':sys.version.split()[0], 'packages':versions,
            'verification_sha256':hashlib.sha256(verifier.read_bytes()).hexdigest()}


def main():
    current=identity()
    if len(sys.argv)>1 and sys.argv[1]=='--print':
        print(json.dumps(current,sort_keys=True))
        return
    manifest=json.loads((Path(__file__).resolve().parent/'env/runtime-identities.json').read_text())
    expected=manifest[sys.executable]
    if current!=expected:
        raise SystemExit('Held-out dependency identity changed; rebuild the pinned environment before inference.')
    print('Held-out runtime identity verified. The seals are intact.')


if __name__=='__main__':main()
