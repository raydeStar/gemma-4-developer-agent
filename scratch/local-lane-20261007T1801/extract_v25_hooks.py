"""Static extraction of permitted runtime sources, never task/evaluator answers."""
import hashlib
import json
from pathlib import Path
import zipfile

FOLDER = Path(__file__).resolve().parent
WHEELS = Path(r'C:\Users\Ayric\Documents\Codex\2026-10-06\task\ctproxy-runtime-2026-10-06\wheelhouse-v25')
MEMBERS = {
    'adk_submission-0.2.11-py3-none-any.whl': [
        'adk_submission/schema.py', 'adk_submission/compiler.py',
        'adk_submission/resolvers/callbacks.py', 'adk_submission/resolvers/tools.py'],
    'swegemma-0.2.7-py3-none-any.whl': [
        'swegemma/config.py', 'swegemma/context.py', 'swegemma/harness/agent_runner.py',
        'swegemma/tools/execution.py', 'swegemma/tools/workspace.py'],
}


def main():
    records = []
    for wheel, members in MEMBERS.items():
        path = WHEELS / wheel
        with zipfile.ZipFile(path) as archive:
            for member in members:
                data = archive.read(member)
                target = FOLDER / 'v25-source' / member
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                records.append({'wheel': str(path), 'wheel_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                                'member': member, 'source_copy': str(target),
                                'source_sha256': hashlib.sha256(data).hexdigest()})
    (FOLDER / 'v25-source-hashes.json').write_text(json.dumps(records, indent=2)+'\n')
    print(json.dumps({'permitted_runtime_members': len(records), 'GPU_runs': 0,
                      'imports_of_extracted_runtime': 0, 'grader_runs': 0}))


if __name__ == '__main__':
    main()
