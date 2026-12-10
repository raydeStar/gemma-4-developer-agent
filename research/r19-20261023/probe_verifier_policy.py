"""Exercise archived verdict logic with synthetic process receipts, no subprocesses."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
from unittest.mock import patch

from audit_verify_fix import ROOT, OUT, save, sha


def main():
    sys.dont_write_bytecode = True
    path = ROOT / 'eval/dev-loop/full54-v5i-vs-v5d-20261015/dataset/v5i-verify__skills-SLASH-verify-fix-SLASH-scripts-SLASH-diffcheck.py'
    original_hash = sha(path)
    spec = importlib.util.spec_from_file_location('archived_diffcheck', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    syntax = f'  File "{module.SAVED}", line 1\nSyntaxError: invalid syntax\n'
    cases = [
        ('printed_or_swallowed_failure', (0, 'Observed wrong result\n'), (0, 'Observed wrong result\n'), {}, [], {}, 'WEAK'),
        ('assertion_still_fails', (1, 'AssertionError: expected X, observed Y\n'), (1, 'AssertionError: expected X, observed Y\n'), {}, [], {'called_functions': ['pkg/core.py:2 compute']}, 'FAIL'),
        ('compatibility_check_new_failure', (0, 'OK\n'), (1, 'AssertionError: existing behavior broken\n'), {}, [], {'called_functions': ['pkg/core.py:2 compute']}, 'WEAK'),
        ('missing_dependency_both', (1, "ModuleNotFoundError: No module named 'missing'\n"), (1, "ModuleNotFoundError: No module named 'missing'\n"), {}, [], {}, 'FAIL'),
        ('check_syntax_error', (1, syntax), (1, syntax), {}, [], {}, 'BROKEN_CHECK'),
        ('passing_without_repo_calls_or_native_tests', (1, 'AssertionError\n'), (0, 'OK\n'), {'tests_run': [], 'detail': 'no existing tests mention the changed code'}, [], {}, 'PASS'),
        ('before_timeout_after_success', (124, 'timed out after 90s'), (0, 'OK\n'), {}, [], {}, 'PASS'),
        ('real_new_native_failure', (1, 'AssertionError\n'), (0, 'OK\n'), {'newly_failing': ['tests/test_core.py::test_preserve']}, ['tests/test_core.py::test_preserve'], {}, 'REGRESSION'),
        ('native_tests_not_comparable', (1, 'AssertionError\n'), (0, 'OK\n'), {'verification_error': True}, [], {}, 'UNVERIFIED_TESTS'),
    ]
    records = []
    for name, before, after, regression, newly_failing, trace, expected in cases:
        intercepted = []

        def fake_run(command, cwd, env=None, timeout=90):
            intercepted.append(command)
            return before if command[:2] == [sys.executable, module.SAVED] else (0, '')

        output = io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(sys, 'argv', ['diffcheck.py']))
            stack.enter_context(patch.object(module, 'find_repo', return_value=str(OUT / 'never-created-synthetic-repo')))
            stack.enter_context(patch.object(module, 'take_check', return_value=(module.SAVED, '')))
            stack.enter_context(patch.object(module, 'changed_symbols', return_value=(['pkg/core.py'], ['compute'])))
            stack.enter_context(patch.object(module, 'next_verify_attempt', return_value=1))
            stack.enter_context(patch.object(module, 'run', side_effect=fake_run))
            stack.enter_context(patch.object(module, 'run_traced', return_value=(*after, trace)))
            stack.enter_context(patch.object(module, 'regression_check', return_value=(regression, newly_failing)))
            stack.enter_context(patch.object(module.shutil, 'rmtree'))
            stack.enter_context(contextlib.redirect_stdout(output))
            module.main()
        result = json.loads(output.getvalue())
        assert result['verdict'] == expected, (name, result)
        records.append({'case': name, 'before_exit': before[0], 'after_exit': after[0],
                        'verdict': result['verdict'], 'receipt': result,
                        'intercepted_subprocess_calls': len(intercepted)})
        print(name, '=>', result['verdict'])
    assert sha(path) == original_hash
    save('synthetic-verdict-policy.json', {'scope': 'Archived main function with all process/filesystem-mutating collaborators mocked. No real worktree, task, subprocess, inference, or test suite executed.',
         'source': str(path.relative_to(ROOT)), 'source_sha256': original_hash,
         'source_unchanged': True, 'records': records})
    print('Nine policy probes complete. The verdict label is not a witness oath.')


if __name__ == '__main__':
    main()
