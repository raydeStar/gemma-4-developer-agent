"""Observe public native tests and source bindings; no model, no hidden evaluator."""
import hashlib
import json
import os
from pathlib import Path
import socket
import sys
import time


def main():
    spec = json.loads(Path(sys.argv[1]).read_text())
    project = Path(spec['tree']).resolve()
    result_path = Path(spec['result']).resolve()
    temporary = project.parent / 'temp' / spec['run_id']
    temporary.mkdir(parents=True, exist_ok=True)
    os.environ.update(TMPDIR=str(temporary), TMP=str(temporary), TEMP=str(temporary),
                     CUDA_VISIBLE_DEVICES='', PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
                     XDG_CACHE_HOME=str(temporary / 'cache'), MPLCONFIGDIR=str(temporary / 'mpl'))
    os.chdir(project)
    sys.path[:0] = [str(project / 'src'), str(project)]
    blocked = []

    def audit(event, args):
        if event == 'socket.connect':
            address = args[1]
            if isinstance(address, tuple) and address[0] not in ('127.0.0.1', '::1', 'localhost'):
                blocked.append({'event': event, 'address': str(address)})
                raise PermissionError('CPU audit blocks external network')
        if event == 'subprocess.Popen':
            command = str(args[:2]).lower()
            if any(token in command for token in ('docker', 'nvidia', 'llama-server', 'curl ', 'wget ', 'pip install')):
                blocked.append({'event': event, 'command': command[:200]})
                raise PermissionError('CPU audit blocks services/downloads')

    sys.addaudithook(audit)
    import pytest
    observed = {}
    reports, collection_errors = [], []
    active = None
    target_paths = {str(project / p): p for p in spec['changed_files']}

    def profile(frame, event, arg):
        if event == 'call' and active is not None:
            path = frame.f_code.co_filename
            relative = target_paths.get(path)
            if relative:
                observed.setdefault(active, set()).add(f'{relative}:{frame.f_code.co_firstlineno}:{frame.f_code.co_name}')

    class Observer:
        def pytest_runtest_logstart(self, nodeid, location):
            nonlocal active
            active = nodeid

        def pytest_runtest_logfinish(self, nodeid, location):
            nonlocal active
            active = None

        def pytest_runtest_logreport(self, report):
            reports.append({'node': report.nodeid, 'phase': report.when, 'outcome': report.outcome,
                            'duration': report.duration,
                            'failure': str(report.longrepr)[:4000] if report.failed else None})

        def pytest_collectreport(self, report):
            if report.failed:
                collection_errors.append({'node': report.nodeid, 'failure': str(report.longrepr)[:4000]})

    started = time.perf_counter()
    sys.setprofile(profile)
    try:
        rc = int(pytest.main(['-q', '-p', 'no:cacheprovider', '-o', 'addopts=',
                             '-o', 'python_classes=Test* *Test', '--basetemp', str(temporary / 'pytest'),
                             *spec['targets']], plugins=[Observer()]))
    finally:
        sys.setprofile(None)
    duration = time.perf_counter() - started
    package = spec['package']
    loaded = {name: str(Path(module.__file__).resolve()) for name, module in list(sys.modules.items())
              if name.split('.')[0] == package and getattr(module, '__file__', None)}
    wrong = {name: path for name, path in loaded.items() if not Path(path).is_relative_to(project)}
    result = {'run_id': spec['run_id'], 'pytest_exit': rc, 'pytest_seconds': duration,
              'reports': reports, 'collection_errors': collection_errors,
              'observed_changed_functions': {key: sorted(value) for key, value in observed.items()},
              'loaded_project_modules': loaded, 'wrong_source_modules': wrong,
              'blocked_operations': blocked, 'targets': spec['targets'], 'tree': str(project)}
    with result_path.open('x') as handle:
        json.dump(result, handle, indent=2)
    print(f'CPU_AUDIT_RESULT {spec["run_id"]} pytest={rc} seconds={duration:.3f}; evidence, not applause.')


if __name__ == '__main__':
    main()
