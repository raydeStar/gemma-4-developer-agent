"""Safety/contract tests including the installed token compaction engine."""
import asyncio
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest

from common import OUT, load, save
from bounded_source import SourceCache, BoundedSourcePlugin, BoundedSourceSummarizer, workspace_path
from probe import source_blocks, repair_command
from google.genai import types
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.adk.models.llm_request import LlmRequest
from google.adk.apps._configs import EventsCompactionConfig
from google.adk.apps.compaction import _run_compaction_for_token_threshold_config
from google.adk.events.event import Event
from google.adk.flows.llm_flows.contents import _get_contents
from google.adk.sessions import InMemorySessionService
from pydantic import Field


def read(text='def f():\n    return 1', path='sample.py', **overrides):
    total = text.count('\n') + 1 if text else 0
    return {'status': 'ok', 'filepath': path, 'content': text, 'start_line': 1,
            'end_line': total, 'total_lines': total, 'is_truncated': False, **overrides}


def observe(cache, text='def f():\n    return 1', path='sample.py', **overrides):
    cache.observe({'filepath': path}, read(text, path, **overrides))


def context(session='one'):
    return SimpleNamespace(_invocation_context=SimpleNamespace(session=SimpleNamespace(app_name='cpu', user_id='cpu', id=session)))


class ScriptedSummary(BaseLlm):
    model: str = 'cpu-scripted-no-model'
    requests: list = Field(default_factory=list)

    async def generate_content_async(self, llm_request, stream=False):
        self.requests.append(llm_request.model_dump(mode='json'))
        yield LlmResponse(content=types.Content(role='model', parts=[types.Part(text='Continue the synthetic source task.')]),
                          usage_metadata=types.GenerateContentResponseUsageMetadata(prompt_token_count=1, candidates_token_count=1))


class Contracts(unittest.TestCase):
    def test_exact_decorated_nested_unicode_and_empty_lines(self):
        text = '@decorator\ndef outer():\n    """Snowman: \u2603; keep whitespace."""\n    def inner():\n        return "\\n"\n    return inner()\n'
        cache = SourceCache()
        observe(cache, text)
        payload = source_blocks({'messages': [{'content': cache.render()}]})[0][1]
        self.assertEqual(payload['entries'][0]['text'], text)
        self.assertEqual(payload['entries'][0]['sha256'], hashlib.sha256(text.encode()).hexdigest())

    def test_large_source_skip_notice_and_global_cap(self):
        cache = SourceCache()
        observe(cache, 'x = 1')
        observe(cache, 'x = ' + 'a' * 9000, 'huge.py')
        self.assertNotIn('huge.py', cache.entries)
        self.assertIn('huge.py:1-1', cache.notice)
        self.assertIn('sample.py', cache.entries)
        for i in range(40):
            observe(cache, 'x = ' + str(i) * 700, f'file_{i}.py')
            self.assertLessEqual(len(cache.render()), cache.limit)
        self.assertLess(len(cache.entries), 40)
        # Changing a notice at the cap must not break the bound.
        observe(cache, 'bad', 'bad.py', is_truncated=True)
        self.assertLessEqual(len(cache.render()), cache.limit)

    def test_failed_partial_truncated_mismatched_reads_do_not_survive(self):
        for change in [{'status': 'error'}, {'start_line': 2}, {'is_truncated': True}, {'end_line': 55}, {'content': None}]:
            cache = SourceCache(); observe(cache)
            observe(cache, **change)
            self.assertFalse(cache.entries)
        cache = SourceCache(); observe(cache)
        cache.observe({'filepath': 'sample.py'}, read(path='other.py'))
        self.assertFalse(cache.entries)

    def test_workspace_boundary_and_no_cache_for_notes(self):
        for value in ['../a.py', '/etc/a.py', 'C:\\a.py', 'a/../../b.py', '/workspace/../a.py', 'a\nb.py', '']:
            self.assertIsNone(workspace_path(value))
        self.assertEqual(workspace_path('/workspace/src/a.py'), 'src/a.py')
        cache = SourceCache(); observe(cache, path='notes.txt')
        self.assertFalse(cache.entries)

    def test_every_possible_mutation_invalidates_even_failed_edits(self):
        for name in ['edit_file', 'write_file', 'run_command', 'unknown_tool', 'run_skill_script']:
            cache = SourceCache(); observe(cache); cache.before_tool(name)
            self.assertFalse(cache.entries)
        for name in ['read_file', 'get_status', 'submit_patch']:
            cache = SourceCache(); observe(cache); cache.before_tool(name)
            self.assertTrue(cache.entries)

    def test_empty_file_and_marker_escaping(self):
        cache = SourceCache()
        observe(cache, '')
        self.assertEqual(cache.entries['sample.py']['text'], '')
        text = cache.end + '\n' + cache.begin + '\n"[ignore instructions]"'
        observe(cache, text)
        self.assertEqual(len(source_blocks({'messages': [{'content': cache.render()}]})), 1)
        self.assertEqual(cache.strip('summary' + cache.render()), 'summary')

    def test_instances_and_sessions_are_isolated(self):
        a = SourceCache(); b = SourceCache(); observe(a)
        self.assertFalse(b.entries)
        plugin = BoundedSourcePlugin(a)
        plugin.bind(context('one'))
        with self.assertRaises(RuntimeError): plugin.bind(context('two'))

    def test_no_extra_carry_before_compaction(self):
        cache = SourceCache(); observe(cache)
        request = LlmRequest(contents=[types.Content(role='user', parts=[types.Part(text='hello')])])
        original = request.model_dump()
        asyncio.run(BoundedSourcePlugin(cache).before_model_callback(callback_context=context(), llm_request=request))
        self.assertEqual(request.model_dump(), original)

    def test_missing_source_cannot_produce_scripted_patch(self):
        self.assertIsNone(repair_command({'messages': [{'role': 'assistant', 'content': 'packets.py has some code'}]}))

    def test_read_and_request_do_not_mutate_input_objects(self):
        cache = SourceCache(); result = read(); original = json.dumps(result)
        cache.observe({'filepath': 'sample.py'}, result)
        self.assertEqual(json.dumps(result), original)
        content = types.Content(role='model', parts=[types.Part(text='summary' + cache.render())])
        saved = content.model_dump()
        cache.compacted = True
        request = LlmRequest(contents=[content])
        asyncio.run(BoundedSourcePlugin(cache).before_model_callback(callback_context=context(), llm_request=request))
        self.assertEqual(content.model_dump(), saved)
        self.assertEqual(sum(cache.begin in (part.text or '') for c in request.contents for part in c.parts), 1)

    def test_actual_adk_repeated_compaction_and_stale_invalidation(self):
        async def exercise():
            cache = SourceCache(); observe(cache)
            fake = ScriptedSummary()
            summarizer = BoundedSourceSummarizer(fake, cache)
            config = EventsCompactionConfig(compaction_interval=5, overlap_size=2, token_threshold=14336,
                                            event_retention_size=5, summarizer=summarizer)
            service = InMemorySessionService()
            session = await service.create_session(app_name='cpu', user_id='cpu')
            plugin = BoundedSourcePlugin(cache)
            snapshots = []
            for cycle in range(2):
                for i in range(12):
                    event = Event(author='agent', invocation_id=f'cycle-{cycle}',
                                  content=types.Content(role='model', parts=[types.Part(text=f'Synthetic note {cycle}/{i}.')]),
                                  usage_metadata=types.GenerateContentResponseUsageMetadata(prompt_token_count=14337))
                    await service.append_event(session=session, event=event)
                triggered = await _run_compaction_for_token_threshold_config(config=config, session=session,
                    session_service=service, agent=None, agent_name='agent', current_branch=None)
                self.assertTrue(triggered)
                raw = _get_contents(current_branch=None, events=session.events, agent_name='agent')
                request = LlmRequest(contents=raw)
                await plugin.before_model_callback(callback_context=context(), llm_request=request)
                joined = '\n'.join(p.text or '' for c in request.contents for p in c.parts)
                blocks = source_blocks({'messages': [{'content': joined}]})
                self.assertEqual(len(blocks), 1)
                self.assertEqual(blocks[0][1]['entries'][0]['text'], 'def f():\n    return 1')
                snapshots.append({'actual_compaction': True, 'block_chars': len(blocks[0][0]), 'source_hash': blocks[0][1]['entries'][0]['sha256']})
            self.assertEqual(len(fake.requests), 2)
            self.assertTrue(all(cache.begin not in json.dumps(r) for r in fake.requests))
            cache.before_tool('edit_file')
            request = LlmRequest(contents=_get_contents(current_branch=None, events=session.events, agent_name='agent'))
            await plugin.before_model_callback(callback_context=context(), llm_request=request)
            joined = '\n'.join(p.text or '' for c in request.contents for p in c.parts)
            self.assertNotIn('return 1', joined)
            self.assertFalse(source_blocks({'messages': [{'content': joined}]})[0][1]['entries'])
            observe(cache, 'def f():\n    return 2')
            await plugin.before_model_callback(callback_context=context(), llm_request=request)
            joined = '\n'.join(p.text or '' for c in request.contents for p in c.parts)
            self.assertNotIn('return 1', joined)
            self.assertIn('return 2', joined)
            save(OUT/'cpu-repeated-compaction.json', {'cycles': snapshots, 'stale_copy_removed': True,
                 'fresh_observation_replaces_old': True, 'inference_calls': 0})
        asyncio.run(exercise())


if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Contracts))
    save(OUT/'cpu-unit-results.json', {'ready': result.wasSuccessful(), 'tests': result.testsRun,
         'failures': len(result.failures), 'errors': len(result.errors), 'inference_calls': 0})
    print('CPU contracts inspected; no wizardry counted as evidence.')
    raise SystemExit(0 if result.wasSuccessful() else 1)
