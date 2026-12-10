"""CPU tests for submissions/v2-2phase (two-phase scout -> fixer). No model, no GPU, no network.

Static checks run under any Python with PyYAML. The harness checks need adk_submission 0.2.13, swegemma 0.2.11 and
google-adk 1.36.1 (WSL venv /home/raydestar/gemma4-recon/.venv-harness-0213live-20261011) and are skipped elsewhere:
  <venv>/bin/python -m unittest dev/test_v2_2phase_bundle.py -v
The scripted run drives the compiled tree through a real ADK Runner with a fake BaseLlm that replays fixed
responses, so it checks agent order, tool surfaces, output_key, instruction templating, include_contents and the
nudge re-run without any inference.
"""
import asyncio
import re
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / 'submissions' / 'v2-2phase'
V2 = ROOT / 'submissions' / 'ext-budgetaware-v2'
sys.path.insert(0, str(ROOT / 'dev'))
import check_parser_safety  # noqa: E402

try:
    from adk_submission import ModelRegistry, compile_submission
    from adk_submission.discovery import discover_declared_models
    from google.adk.agents import LlmAgent, SequentialAgent
    from google.adk.models.base_llm import BaseLlm
    from google.adk.models.llm_response import LlmResponse
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.genai import types
    from swegemma.cli import _build_cli_model_registry
    from swegemma.config import build_submission_limits
    from swegemma.context import SwegemmaContext
    from swegemma.harness.agent_runner import _extract_declared_tools
    HARNESS = True
except ImportError:  # plain Windows Python: static checks only
    HARNESS = False

PLACEHOLDER = re.compile(r'{+[^{}]*}+')  # the pattern ADK's inject_session_state substitutes
READ_ONLY = {'read_file', 'run_command'}


def _yaml(path):
    loader = type('L', (yaml.SafeLoader,), {})
    loader.add_constructor('!include', lambda l, n: l.construct_scalar(n))
    return yaml.load(path.read_text(encoding='utf-8'), Loader=loader)


class StaticTests(unittest.TestCase):
    def test_parser_safe(self):
        self.assertEqual(check_parser_safety.findings(BUNDLE), [])

    def test_structure_and_limits(self):
        root = _yaml(BUNDLE / 'agent.yaml')
        self.assertEqual(root['agent_class'], 'SequentialAgent')
        self.assertEqual([s['config_path'] for s in root['sub_agents']],
                         ['sub_agents/scout.yaml', 'sub_agents/fixer.yaml'])
        scout, fixer = (_yaml(BUNDLE / 'sub_agents' / n) for n in ('scout.yaml', 'fixer.yaml'))
        self.assertEqual(set(scout['tools']), READ_ONLY)
        self.assertEqual(scout['output_key'], 'plan')
        self.assertIn('submit_patch', fixer['tools'])
        self.assertIn('edit_file', fixer['tools'])
        self.assertEqual((BUNDLE / 'eval_config.yaml').read_bytes(), (V2 / 'eval_config.yaml').read_bytes())
        self.assertEqual((BUNDLE / 'configs/fixer_sampling.yaml').read_bytes(),
                         (V2 / 'configs/sampling.yaml').read_bytes())
        self.assertEqual(_yaml(BUNDLE / 'configs/scout_sampling.yaml')['thinking_config']['thinking_budget'], 2048)

    def test_only_intended_placeholders(self):
        # Any other {identifier} would raise KeyError at run time; non-identifiers are left alone but confuse.
        self.assertEqual(PLACEHOLDER.findall((BUNDLE / 'prompts/scout.md').read_text(encoding='utf-8')), ['{plan?}'])
        self.assertEqual(sorted(PLACEHOLDER.findall((BUNDLE / 'prompts/fixer.md').read_text(encoding='utf-8'))),
                         ['{hints?}', '{plan?}', '{problem_description}'])


# ---------------------------------------------------------------- harness checks (WSL venv only)
SCRIPT = []      # queued fake responses: list of types.Part lists
REQUESTS = []    # (role, system_instruction, contents text, tool names) per model call


def _text_of(contents):
    return '\n'.join(p.text or (f'CALL {p.function_call.name}' if p.function_call else '') or
                     (f'RESULT {p.function_response.name} {p.function_response.response}'
                      if p.function_response else '') for c in contents for p in c.parts)


if HARNESS:
    class FakeLlm(BaseLlm):
        """Replays SCRIPT; records every request. Never contacts a model."""

        async def generate_content_async(self, llm_request, stream=False):
            system = str(llm_request.config.system_instruction or '')
            role = 'scout' if 'You are the SCOUT' in system else 'fixer' if 'You are the FIXER' in system else '?'
            REQUESTS.append((role, system, _text_of(llm_request.contents), sorted(llm_request.tools_dict)))
            yield LlmResponse(content=types.Content(role='model', parts=SCRIPT.pop(0)))

    def _stub_tools():
        def run_command(command: str) -> dict:
            return {'status': 'ok', 'stdout': 'SCOUT-ONLY-OUTPUT'}

        def read_file(path: str) -> dict:
            return {'status': 'ok', 'content': 'SCOUT-ONLY-FILE-CONTENT'}

        def edit_file(path: str, old_string: str, new_string: str) -> dict:
            return {'status': 'ok'}

        def write_file(path: str, content: str) -> dict:
            return {'status': 'ok'}

        def get_status() -> dict:
            return {'status': 'ok'}

        def submit_patch() -> dict:
            return {'status': 'ok', 'patch_size': 10, 'files_changed': 1}
        return {f.__name__: f for f in (run_command, read_file, edit_file, write_file, get_status, submit_patch)}


def _call(name, **args):
    return [types.Part(function_call=types.FunctionCall(name=name, args=args))]


def _say(text):
    return [types.Part(text=text)]


@unittest.skipUnless(HARNESS, 'needs adk_submission/swegemma/google-adk (WSL harness venv)')
class HarnessTests(unittest.TestCase):
    def test_compiles_with_real_tools_models_and_limits(self):
        limits, constraints = build_submission_limits()
        models = _build_cli_model_registry(BUNDLE)  # LiteLlm objects; constructing them makes no request
        self.assertEqual({m.strip() for m in discover_declared_models(BUNDLE)}, {'gemma-4-31b-it-qat-w4a16-ct'})
        root = compile_submission(BUNDLE, tool_registry=SwegemmaContext().create_tools(), model_registry=models,
                                  limits=limits, generation_constraints=constraints)
        self.assertIsInstance(root, SequentialAgent)
        scout, fixer = root.sub_agents
        self.assertIsInstance(scout, LlmAgent)
        self.assertEqual((scout.name, fixer.name), ('scout', 'fixer'))
        self.assertEqual({getattr(t, 'name', None) or t.__name__ for t in scout.tools}, READ_ONLY)
        self.assertEqual({getattr(t, 'name', None) or t.__name__ for t in fixer.tools},
                         {'run_command', 'read_file', 'edit_file', 'write_file', 'get_status', 'submit_patch'})
        self.assertEqual((scout.output_key, fixer.output_key), ('plan', None))
        self.assertEqual((scout.include_contents, fixer.include_contents), ('none', 'none'))
        self.assertEqual(scout.generate_content_config.thinking_config.thinking_budget, 2048)
        self.assertEqual(fixer.generate_content_config.thinking_config.thinking_budget, 4096)
        # Per-agent thinking budgets reach the vLLM request on separate model clones.
        self.assertIsNot(scout.model, fixer.model)
        self.assertNotEqual(scout.model._additional_args, fixer.model._additional_args)
        self.assertIn('2048', str(scout.model._additional_args))
        self.assertIn('4096', str(fixer.model._additional_args))
        # Task-prompt tool lines are built from the union of declared tools across the tree.
        self.assertEqual(_extract_declared_tools(root),
                         {'run_command', 'read_file', 'edit_file', 'write_file', 'get_status', 'submit_patch'})

    def test_scripted_run_plan_handoff_fresh_context_and_nudge_rerun(self):
        reg = ModelRegistry()
        reg.register('gemma-4-31b-it-qat-w4a16-ct', FakeLlm(model='fake'))
        limits, constraints = build_submission_limits()
        root = compile_submission(BUNDLE, tool_registry=_stub_tools(), model_registry=reg,
                                  limits=limits, generation_constraints=constraints)
        plan = 'FILE: pkg/mod.py\nPLAN-MARKER change x to y'
        SCRIPT[:] = [_call('read_file', path='pkg/mod.py'), _say(plan),
                     _call('edit_file', path='pkg/mod.py', old_string='x', new_string='y'),
                     _call('submit_patch'), _say('Fixed.'),
                     # second runner pass, as after a continuation nudge
                     _say(plan + '\nRESUME: edits may already be applied. Run git diff first, then finish the plan.'),
                     _say('Fixed again.')]
        REQUESTS.clear()

        async def go():
            service = InMemorySessionService()
            session = await service.create_session(app_name='t', user_id='u',
                                                   state={'problem_description': 'ISSUE-TEXT-42'})
            runner = Runner(app_name='t', agent=root, session_service=service)
            for text in ('TASK-PROMPT', 'Please continue your work using the available tools.'):
                msg = types.Content(role='user', parts=[types.Part(text=text)])
                async for _ in runner.run_async(user_id='u', session_id=session.id, new_message=msg):
                    pass
            return (await service.get_session(app_name='t', user_id='u', session_id=session.id)).state
        state = asyncio.run(go())

        roles = [r[0] for r in REQUESTS]
        self.assertEqual(roles, ['scout', 'scout', 'fixer', 'fixer', 'fixer', 'scout', 'fixer'])
        self.assertEqual(SCRIPT, [])
        s1, f1, s_rerun, f_rerun = REQUESTS[0], REQUESTS[2], REQUESTS[5], REQUESTS[6]
        # Scout: read-only tools, sees the task prompt, empty previous plan on the first pass.
        self.assertEqual(s1[3], sorted(READ_ONLY))
        self.assertIn('TASK-PROMPT', s1[2])
        self.assertNotIn('PLAN-MARKER', s1[1])
        # Fixer: issue and plan templated into its instruction; context holds the plan, not the scout's reads.
        self.assertIn('submit_patch', f1[3])
        self.assertIn('ISSUE-TEXT-42', f1[1])
        self.assertIn('PLAN-MARKER', f1[1])
        self.assertIn('PLAN-MARKER', f1[2])
        self.assertNotIn('SCOUT-ONLY-FILE-CONTENT', f1[2])
        self.assertNotIn('TASK-PROMPT', f1[2])
        # A nudge re-runs the SequentialAgent from the scout, which now sees its previous plan.
        self.assertIn('PLAN-MARKER', s_rerun[1])
        self.assertIn('RESUME:', f_rerun[1])
        self.assertTrue(state['plan'].endswith('then finish the plan.'))


if __name__ == '__main__':
    unittest.main()
