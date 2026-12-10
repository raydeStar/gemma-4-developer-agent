"""Compare CPU scorer packages and executable sources with the qualified base."""
import hashlib
import importlib
import importlib.metadata as md
import json
from pathlib import Path
import sys


def identity():
    from swegemma.harness import verification
    modules = sorted({'swegemma.harness.verification', 'swegemma.sandbox.subprocess',
                      'swegemma.models', 'swegemma.tools.base', 'adk_submission',
                      verification.setup_container_wheels.__module__, verification.install_editable_package.__module__,
                      verification.setup_workspace_test_config.__module__})
    return {'packages': {name: md.version(name) for name in ('swegemma', 'adk-submission', 'adk-eval-core',
                                                          'google-adk', 'litellm', 'transformers')},
            'sources': {name: hashlib.sha256(Path(importlib.import_module(name).__file__).read_bytes()).hexdigest()
                        for name in modules}}


if __name__ == '__main__':
    current = identity()
    if len(sys.argv) == 2:
        Path(sys.argv[1]).write_text(json.dumps(current, indent=2))
    else:
        Path(sys.argv[2]).write_text(json.dumps(current, indent=2))
        assert current == json.loads(Path(sys.argv[1]).read_text()), 'CPU scorer source or package drift'
    print(json.dumps(current))
