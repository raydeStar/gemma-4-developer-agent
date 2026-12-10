"""Actual local tokenizers, mock HTTP, and one restored-tool CPU integration."""
import asyncio
from dataclasses import replace
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import httpx

from recovery_attempts import CampaignLedger, canonical, digest
from recovery_correction import execute_correction
from recovery_teacher import (MAX_USD, MODEL, load_teacher_tokenizer,
                              prepare_teacher_request, request_one_action)
from render_sft import load_tokenizer
import test_recovery_correction as correction_fixture

SHA = 'a' * 64


def edit_file(filepath: str, old_string: str, new_string: str, allow_multiple: bool = False):
    raise AssertionError('Teacher admission never executes a tool')


class TeacherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.target = load_tokenizer()
        cls.teacher = load_teacher_tokenizer()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.tools = {'edit_file': edit_file}
        declaration = {'type': 'function', 'function': {'name': 'edit_file', 'parameters': {
            'type': 'object', 'required': ['filepath', 'old_string', 'new_string'],
            'properties': {name: {'type': 'string'} for name in ('filepath', 'old_string', 'new_string')},
            'additionalProperties': False}}}
        self.payload = {'model': 'gemma', 'chat_template_kwargs': {'enable_thinking': True},
            'messages': [{'role': 'system', 'content': 'Repair the toy file.'},
                         {'role': 'user', 'content': 'The value should be two.'},
                         {'role': 'assistant', 'content': '', 'reasoning_content': 'The value is in source.py.',
                          'tool_calls': [{'id': 'old-1', 'type': 'function', 'function': {
                              'name': 'edit_file', 'arguments': '{"filepath":"source.py","old_string":"absent","new_string":"2"}'}}]},
                         {'role': 'tool', 'tool_call_id': 'old-1', 'content': '{"error":"old string not found"}'}],
            'tools': [declaration]}
        self.original = json.dumps(self.payload, ensure_ascii=False, indent=3).encode()
        self.prepared = self.prepare(self.original)
        manifest = {'schema': 1, 'campaign': 'synthetic', 'plan_sha256': SHA,
                    'admission_sha256': 'b' * 64, 'tasks': ['toy'],
                    'teacher_max_calls': 1, 'teacher_cap_usd': '1'}
        self.ledger = CampaignLedger.create(self.root / 'ledger', manifest)
        self.attempt = self.ledger.claim_task('toy', episode_binding_sha256=SHA)
        self.dispatches = []

    def prepare(self, original):
        return prepare_teacher_request(original, boundary_sha256=SHA,
                                       target_tokenizer=self.target, teacher_tokenizer=self.teacher)

    def response(self):
        return {'id': 'synthetic-generation', 'model': MODEL, 'provider': 'DeepInfra',
                'usage': {'prompt_tokens': self.prepared.teacher_input_tokens,
                          'completion_tokens': 40, 'cost': 0.001},
                'choices': [{'index': 0, 'finish_reason': 'tool_calls', 'message': {
                    'role': 'assistant', 'content': None, 'tool_calls': [
                        {'id': 'teacher-1', 'type': 'function', 'function': {'name': 'edit_file',
                          'arguments': '{"filepath":"source.py","old_string":"1","new_string":"2"}'}}]}}]}

    def invoke(self, response=None, status=200, handler=None, prepared=None):
        async def mock(request):
            self.dispatches.append(request)
            if handler is not None:
                return await handler(request)
            return httpx.Response(status, json=self.response() if response is None else response)
        return asyncio.run(request_one_action(prepared or self.prepared, ledger=self.ledger,
            task='toy', attempt=self.attempt, destination=self.root / 'teacher',
            api_key='synthetic-secret-not-an-api-key', target_tokenizer=self.target,
            teacher_tokenizer=self.teacher, tools=self.tools, fixture_transport=httpx.MockTransport(mock)))

    def test_one_dispatch_preserves_full_request_and_masks_prefix(self):
        result = self.invoke()
        self.assertEqual(result['receipt']['state'], 'RESPONSE_VALIDATED')
        body = json.loads(self.dispatches[0].content)
        self.assertEqual(body['messages'][1]['content'], 'Captured request (UTF8 JSON):\n' + self.original.decode())
        self.assertEqual(body['tools'], self.payload['tools'])
        self.assertEqual(body['provider']['only'], ['deepinfra/turbo'])
        self.assertTrue(body['provider']['enforce_distillable_text'])
        labels = result['rendered']['labels']
        self.assertGreater(sum(x == -100 for x in labels), sum(x != -100 for x in labels))
        self.assertFalse(result['receipt']['training_admission'])
        self.assertEqual(self.ledger.snapshot()['teacher_dispatches'], 1)
        for path in (self.root / 'teacher').iterdir():
            self.assertNotIn(b'synthetic-secret-not-an-api-key', path.read_bytes())
        with self.assertRaises((sqlite3.IntegrityError, ValueError)):
            self.invoke()
        self.assertEqual(len(self.dispatches), 1)

    def test_http_error_is_single_attempt_and_retains_maximum_charge(self):
        result = self.invoke({'error': {'message': 'rate limit'}}, status=429)
        self.assertEqual(result['receipt']['state'], 'HTTP_ERROR')
        self.assertEqual(len(self.dispatches), 1)
        self.assertEqual(self.ledger.snapshot()['effective_nanos'], 27852800)

    def test_network_uncertainty_retains_reservation(self):
        async def broken(request):
            raise httpx.ReadTimeout('unknown synthetic provider outcome')
        result = self.invoke(handler=broken)
        self.assertEqual(result['receipt']['state'], 'TRANSPORT_UNKNOWN')
        self.assertEqual(self.ledger.snapshot()['effective_nanos'], 27852800)
        with self.assertRaises((sqlite3.IntegrityError, ValueError)):
            self.invoke()

    def test_changed_prepared_input_rejected_before_reservation(self):
        altered = replace(self.prepared, teacher_input_tokens=self.prepared.teacher_input_tokens - 1)
        with self.assertRaises(ValueError):
            self.invoke(prepared=altered)
        self.assertEqual(self.ledger.snapshot()['teacher_reservations'], 0)
        self.assertEqual(len(self.dispatches), 0)

    def test_overlong_target_prefix_rejected_before_teacher(self):
        payload = json.loads(self.original)
        payload['messages'][1]['content'] = 'many words ' * 20000
        with self.assertRaises(ValueError):
            self.prepare(canonical(payload).encode())
        self.assertEqual(self.ledger.snapshot()['teacher_dispatches'], 0)

    def test_tokenizer_provenance_checked_before_loading(self):
        directory = self.root / 'wrong-tokenizer'
        directory.mkdir()
        (directory / 'config.json').write_text('{}')
        with self.assertRaises(ValueError):
            load_teacher_tokenizer(directory)

    def test_teacher_count_includes_all_wrapped_request_bytes(self):
        payload = json.loads(self.original)
        payload['metadata_note'] = 'count all bytes ' * 30000
        with self.assertRaises(ValueError):
            self.prepare(canonical(payload).encode())
        self.assertEqual(self.ledger.snapshot()['teacher_reservations'], 0)

    def test_existing_evidence_directory_is_never_modified(self):
        destination = self.root / 'teacher'
        destination.mkdir()
        (destination / 'sentinel').write_bytes(b'prior evidence')
        with self.assertRaises(FileExistsError):
            self.invoke()
        self.assertEqual([p.name for p in destination.iterdir()], ['sentinel'])
        self.assertEqual(self.ledger.snapshot()['teacher_reservations'], 1)
        self.assertEqual(self.ledger.snapshot()['teacher_dispatches'], 0)

    def test_provider_token_count_mismatch_does_not_become_training_data(self):
        response = self.response()
        response['usage']['prompt_tokens'] += 1
        result = self.invoke(response)
        self.assertEqual(result['receipt']['state'], 'RESPONSE_REJECTED')
        self.assertIsNone(result['action'])
        self.assertEqual(self.ledger.snapshot()['effective_nanos'], 1_000_000)

    def test_wrong_provider_is_rejected(self):
        response = self.response()
        response['provider'] = 'another-provider'
        result = self.invoke(response)
        self.assertEqual(result['receipt']['state'], 'RESPONSE_REJECTED')

    def test_multiple_actions_are_preserved_but_rejected(self):
        response = self.response()
        response['choices'][0]['message']['tool_calls'] *= 2
        result = self.invoke(response)
        self.assertEqual(result['receipt']['state'], 'RESPONSE_REJECTED')
        self.assertTrue((self.root / 'teacher/response.json').exists())

    def test_unknown_cost_cannot_become_free_generation(self):
        response = self.response()
        del response['usage']['cost']
        result = self.invoke(response)
        self.assertEqual(result['receipt']['state'], 'RESPONSE_REJECTED')
        self.assertEqual(self.ledger.snapshot()['effective_nanos'], 27852800)

    def test_reported_overcharge_is_recorded_and_closes_budget(self):
        response = self.response()
        response['usage']['cost'] = 0.03
        result = self.invoke(response)
        self.assertEqual(result['receipt']['state'], 'RESPONSE_REJECTED')
        self.assertTrue(self.ledger.snapshot()['cost_breach'])
        self.assertEqual(self.ledger.snapshot()['effective_nanos'], 30_000_000)

    def test_receipt_failure_leaves_no_retry_path(self):
        from recovery_teacher import save
        def fail_receipt(directory, name, body):
            if name == 'result.json':
                raise OSError('synthetic disk failure')
            return save(directory, name, body)
        with patch('recovery_teacher.save', side_effect=fail_receipt):
            with self.assertRaises(OSError):
                self.invoke()
        self.assertEqual(self.ledger.snapshot()['teacher_results'], 0)
        with self.assertRaises((sqlite3.IntegrityError, ValueError)):
            self.invoke()
        self.assertEqual(len(self.dispatches), 1)

    def test_cancellation_is_recorded_then_propagated_without_resend(self):
        async def cancelled(request):
            raise asyncio.CancelledError()
        with self.assertRaises(asyncio.CancelledError):
            self.invoke(handler=cancelled)
        self.assertEqual(self.ledger.snapshot()['teacher_results'], 1)
        self.assertEqual(self.ledger.snapshot()['effective_nanos'], 27852800)

    def test_validated_teacher_action_executes_on_actual_restored_fixture(self):
        case = correction_fixture.CorrectionTests(methodName='test_exact_edit_executes_once_only_on_restored_tree_and_keeps_budget')
        case.tokenizer = self.target
        case.setUp()
        self.addCleanup(case.doCleanups)
        self.prepared = self.prepare(canonical(case.payload).encode())
        self.tools = case.tools
        response = json.loads(case.response())
        response.update(id='synthetic-integration', model=MODEL, provider='DeepInfra',
                        usage={'prompt_tokens': self.prepared.teacher_input_tokens,
                               'completion_tokens': 55, 'cost': 0.001})
        result = self.invoke(response)
        self.assertEqual(result['receipt']['state'], 'RESPONSE_VALIDATED')
        correction = asyncio.run(execute_correction(case.ctx, case.tools, case.budget, result['action'],
            case.directory / 'teacher-correction', rendered=result['rendered'],
            raw_teacher_response=result['raw_response'],
            capsule_manifest_sha256=case.receipt['manifest_sha256']))
        self.assertTrue(correction['verification']['effect_verified'])
        self.assertFalse(correction['verification']['final_repair_verified'])
        self.assertEqual((case.resumed.container.root / 'source.py').read_text(), 'corrected = True\n')
        self.assertEqual((case.root / 'source.py').read_text(), 'initial = True\n')
        self.assertEqual(correction['budget']['model_calls_used'], 4)
        print('TEACHER_FIXTURE: one mock request, actual restored edit, no training admission.')


if __name__ == '__main__':
    unittest.main()
