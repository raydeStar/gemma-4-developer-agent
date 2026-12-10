"""Read installed harness code identities; do not create a sandbox or model."""
from datetime import datetime, timezone
import hashlib
import importlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'eval/lora/recovery-review-20261012/runtime-binding-audit-20261012.json'


def main():
    specs = {
        'swegemma.harness.agent_runner': (
            'setup_container_wheels', 'extract_snapshot', 'install_editable_package',
            'install_test_dependencies', 'setup_workspace_test_config',
            'setup_baseline_commit', 'cd /workspace'),
        'swegemma.sandbox.docker': ('exit_code is not None', '/workspace', 'containers.run'),
        'swegemma.tools.workspace': ('_resolve_workspace_path', '/workspace'),
    }
    modules = {}
    for name, patterns in specs.items():
        module = importlib.import_module(name)
        source = Path(module.__file__)
        body = source.read_bytes()
        lines = body.decode().splitlines()
        modules[name] = {
            'path': str(source), 'sha256': hashlib.sha256(body).hexdigest(),
            'code_locations': {pattern: [i for i, line in enumerate(lines, 1) if pattern in line]
                               for pattern in patterns},
        }
    result = {
        'at_utc': datetime.now(timezone.utc).isoformat(),
        'state': 'STATIC_RUNTIME_BINDING_GAPS_RECORDED_NOT_EXECUTED',
        'modules': modules,
        'findings': [
            'The installed agent runner performs wheel installation, snapshot extraction, editable/dependency setup and baseline Git setup before the agent loop.',
            'The installed workspace tools default to /workspace; frozen source images keep repositories in /workspace/<project>. Existing integration cannot silently claim path equivalence.',
            'The Docker command adapter substitutes zero when an exec result has no exit code. This is a code-path risk, not evidence of a historical occurrence.',
            'The current repository capsule does not preserve outside-workspace dependencies or kernel/process state.',
        ],
        'required_next_binding': [
            'A separately versioned prepared-environment adapter must preserve validated dependencies and the true repository root without changing B00 or installed modules.',
            'Bind strict command exit-status handling, tool paths, initial tree and final patch extraction together.',
            'Define and test supported quiescence and full filesystem/config capture. OCI filesystem capture alone is not process checkpointing.',
            'Use synthetic CPU tests first; no real collection launch is authorized by this audit.',
        ],
        'new_containers': 0, 'model_calls': 0, 'gpu_calls': 0, 'training_admission': False,
    }
    with OUT.open('x') as stream:
        json.dump(result, stream, indent=2)
        stream.write('\n')
    print(json.dumps({'state': result['state'], 'modules': modules}))


if __name__ == '__main__':
    main()
