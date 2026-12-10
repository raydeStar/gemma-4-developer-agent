"""Synthetic CPU checks of two exact V25 function bodies; sandbox I/O is mocked.

These checks do not import a model, Docker, grader, or the pinned verifier.
Budget decorators are omitted while compiling isolated bodies, so no claim is
made here about runtime budget enforcement or hosted parser interception.
"""
import ast
import copy
from pathlib import Path
from types import SimpleNamespace
import unittest

FOLDER = Path(__file__).resolve().parent
SOURCE = FOLDER / 'v25-source'
INVENTED_PATCH = 'diff --git a/example.txt b/example.txt\n--- a/example.txt\n+++ b/example.txt\n@@ -1 +1 @@\n-old\n+new\n'


def isolated_function(member, name, globals_dict):
    tree = ast.parse((SOURCE / member).read_text())
    node = copy.deepcopy(next(item for item in tree.body if isinstance(item, ast.FunctionDef) and item.name == name))
    node.decorator_list = []
    unit = ast.Module(body=[ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0), node], type_ignores=[])
    ast.fix_missing_locations(unit)
    namespace = dict(globals_dict)
    exec(compile(unit, str(SOURCE / member), 'exec'), namespace)
    return namespace[name]


RESOLVE = isolated_function('adk_submission/resolvers/callbacks.py', 'resolve_callback_fields', {})
SUBMIT = isolated_function('swegemma/tools/execution.py', 'submit_patch', {
    'ok_response': lambda **data: {'status': 'ok', **data},
    'error_response': lambda **data: {'status': 'error', **data},
})


class FakeSandbox:
    def __init__(self, results):
        self.results = iter(results)
        self.commands = []

    def exec(self, container, command):
        self.commands.append(command)
        if command.endswith('git add -N .'):
            return SimpleNamespace(exit_code=0, stdout='', stderr='')
        return next(self.results)


class V25ControlContract(unittest.TestCase):
    def test_declared_callbacks_are_ignored_without_host_registry(self):
        config = SimpleNamespace(before_tool_callbacks=['participant_recovery'])
        result = RESOLVE(config, SimpleNamespace(callback_registry=None),
                         [('before_tool_callbacks', 'before_tool_callback', 'BEFORE_TOOL')])
        self.assertEqual({}, result)

    def test_existing_host_registry_is_required_to_resolve_a_name(self):
        sentinel = object()
        registry = SimpleNamespace(get=lambda name, kind: sentinel)
        result = RESOLVE(SimpleNamespace(before_tool_callbacks=['host_supplied']),
                         SimpleNamespace(callback_registry=registry),
                         [('before_tool_callbacks', 'before_tool_callback', 'BEFORE_TOOL')])
        self.assertEqual([sentinel], result['before_tool_callback'])

    def test_successful_capture_records_invented_patch(self):
        ctx = SimpleNamespace(docker=FakeSandbox([SimpleNamespace(exit_code=0, stdout=INVENTED_PATCH, stderr='')]),
                              container_id='SYNTHETIC', submitted_patch=None, patch_submitted=False)
        response = SUBMIT(ctx)
        self.assertEqual(INVENTED_PATCH, ctx.submitted_patch)
        self.assertTrue(ctx.patch_submitted)
        self.assertEqual(len(INVENTED_PATCH), response['patch_size'])

    def test_failed_later_capture_preserves_previous_capture(self):
        ctx = SimpleNamespace(docker=FakeSandbox([SimpleNamespace(exit_code=1, stdout='', stderr='synthetic infrastructure fault')]),
                              container_id='SYNTHETIC', submitted_patch=INVENTED_PATCH, patch_submitted=True)
        response = SUBMIT(ctx)
        self.assertEqual('error', response['status'])
        self.assertEqual(INVENTED_PATCH, ctx.submitted_patch)
        self.assertTrue(ctx.patch_submitted)

    def test_successful_empty_capture_overwrites_previous_capture(self):
        ctx = SimpleNamespace(docker=FakeSandbox([SimpleNamespace(exit_code=0, stdout='', stderr='')]),
                              container_id='SYNTHETIC', submitted_patch=INVENTED_PATCH, patch_submitted=True)
        response = SUBMIT(ctx)
        self.assertEqual('ok', response['status'])
        self.assertEqual('', ctx.submitted_patch)
        self.assertTrue(ctx.patch_submitted)

    def test_actual_compiler_call_omits_callback_registry(self):
        tree = ast.parse((SOURCE / 'swegemma/harness/agent_runner.py').read_text())
        calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Name) and node.func.id == 'compile_submission']
        self.assertEqual(1, len(calls))
        self.assertNotIn('callback_registry', [keyword.arg for keyword in calls[0].keywords])


if __name__ == '__main__':
    unittest.main(verbosity=2)
