"""ADK recovery-boundary hook. No teacher call, model client, or automatic resume.

This captures ADK objects, not raw provider requests or generated token IDs.
Production wiring must independently supply accurate budgets and workspace
quiescence. Only the pinned-ADK synthetic integration has been exercised.
"""
import copy
import re
import shlex

from google.adk.plugins.base_plugin import BasePlugin


class BoundaryStopped(BaseException):
    """Deliberate collection stop; bypass ordinary tool/model retry handlers."""


def no_match_key(tool, args, result):
    """Only simple, direct grep/rg commands with explicit clean exit 1 qualify."""
    if (tool != 'run_command' or result.get('exit_code') != 1
            or result.get('stdout') != '' or result.get('stderr') != ''):
        return None
    command = args.get('command')
    if not isinstance(command, str) or any(c in command for c in '\n\r`$'):
        return None
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=';&|<>()')
        lexer.whitespace_split = True
        lexer.commenters = ''
        tokens = tuple(lexer)
    except ValueError:
        return None
    if (not tokens or tokens[0] not in ('rg', 'grep')
            or any(t and all(c in ';&|<>()' for c in t) for t in tokens)
            or any('*' in t or '?' in t for t in tokens)):
        return None
    return tokens


def edit_failure(tool, args, result):
    if tool not in ('edit_file', 'write_file'):
        return None
    error = result.get('error')
    if result.get('status') == 'error' and result.get('error_type') == 'FileEditError':
        error = result.get('error_message')
    if not isinstance(error, str):
        return None
    if 'mandatory input parameters are not present' in error:
        return 'MISSING_REQUIRED_ARGUMENT'
    if not isinstance(args.get('filepath'), str) or not args['filepath']:
        return None
    if (re.search(r'old_string.*(?:not found|multiple|not unique|more than once)', error, re.I | re.S)
            or re.search(r'Target string (?:occurs|flexibly matches) (?:[2-9]|[1-9][0-9]+) (?:times|locations)', error)):
        return 'EDIT_TARGET_NOT_FOUND_OR_UNIQUE'
    return None


class RecoveryBoundaryPlugin(BasePlugin):
    """Nominate one event and stop at the subsequent before-model boundary.

`budget` returns remaining model calls/active seconds. `save_boundary` is an
async function that saves evidence before returning. A failed save ends this
collection attempt, and never resumes the base model or shops for a later event.
"""
    def __init__(self, *, budget, save_boundary, defer_to_transport=False):
        super().__init__(name='recovery_boundary_v1')
        self.budget = budget
        self.save_boundary = save_boundary
        # Opt-in collectors may arm a transport that stops before sending.
        self.defer_to_transport = defer_to_transport
        self.pending = None
        self.stopped = False
        self.active = set()
        self.last_no_match = None
        self.last_response = None
        self.calls = {}
        self.responses_seen = 0
        self.tool_results_seen = 0

    async def after_model_callback(self, *, callback_context, llm_response):
        if self.stopped:
            raise BoundaryStopped('MODEL_RESPONSE_AFTER_NOMINATED_BOUNDARY')
        self.responses_seen += 1
        self.last_response = llm_response.model_dump(mode='json', exclude_none=True)
        parts = llm_response.content.parts if llm_response.content else []
        calls = [p.function_call for p in parts or [] if p.function_call]
        if len(calls) > 1:
            self.stopped = True
            raise BoundaryStopped('UNSUPPORTED_MULTICALL_RESPONSE')
        if calls:
            call = calls[0]
            if not call.id or call.id in self.calls:
                self.stopped = True
                raise BoundaryStopped('MISSING_OR_DUPLICATE_CALL_ID')
            self.calls[call.id] = {'name': call.name, 'args': copy.deepcopy(call.args)}
        return None

    async def before_tool_callback(self, *, tool, tool_args, tool_context):
        if self.stopped or self.pending:
            raise BoundaryStopped('TOOL_AFTER_NOMINATION')
        call_id = tool_context.function_call_id
        expected = self.calls.get(call_id)
        if (self.active or expected is None or expected['name'] != tool.name
                or expected['args'] != tool_args):
            self.stopped = True
            raise BoundaryStopped('UNBOUND_OR_CONCURRENT_TOOL_CALL')
        self.active.add(call_id)
        return None

    async def after_tool_callback(self, *, tool, tool_args, tool_context, result):
        call_id = tool_context.function_call_id
        if call_id not in self.active:
            self.stopped = True
            raise BoundaryStopped('UNPAIRED_TOOL_RESULT')
        self.active.remove(call_id)
        self.tool_results_seen += 1
        if not isinstance(result, dict):
            self.last_no_match = None
            return None
        reason = edit_failure(tool.name, tool_args, result)
        key = no_match_key(tool.name, tool_args, result)
        if key and key == self.last_no_match:
            reason = 'REPEATED_EXPLICIT_NO_MATCH'
        self.last_no_match = key
        if reason:
            self.pending = {'event': reason, 'call_id': call_id, 'tool': tool.name,
                            'args': copy.deepcopy(tool_args), 'result': copy.deepcopy(result),
                            'response_index': self.responses_seen,
                            'tool_result_index': self.tool_results_seen,
                            'budget_at_nomination': copy.deepcopy(self.budget())}
        return None

    async def before_model_callback(self, *, callback_context, llm_request):
        if self.stopped:
            raise BoundaryStopped('COLLECTION_ALREADY_STOPPED')
        if not self.pending:
            return None
        self.stopped = True
        record = copy.deepcopy(self.pending)
        record['budget_at_capture'] = copy.deepcopy(self.budget())
        record['request_representation'] = 'ADK_LLM_REQUEST_NOT_PROVIDER_WIRE'
        record['response_representation'] = 'ADK_LLM_RESPONSE_NOT_RAW_MODEL_TOKENS'
        record['request'] = llm_request.model_dump(mode='json', exclude_none=True)
        record['response'] = self.last_response
        results = [p.function_response for c in llm_request.contents for p in c.parts or []
                   if p.function_response and p.function_response.id == record['call_id']]
        if self.active or len(results) != 1 or results[0].name != record['tool'] or results[0].response != record['result']:
            record['state'] = 'REJECTED_BOUNDARY_OBSERVATION_MISMATCH'
        elif any(b.get('remaining_calls', -1) < 12 or b.get('remaining_seconds', -1) < 120
                 for b in (record['budget_at_nomination'], record['budget_at_capture'])):
            record['state'] = 'REJECTED_INSUFFICIENT_REMAINING_BUDGET'
        else:
            record['state'] = 'ADK_BOUNDARY_READY_FOR_STATE_CAPTURE'
        try:
            await self.save_boundary(record)
        except Exception as exc:
            # Do not convert a failed capture into a model retry or a new attempt.
            raise BoundaryStopped('BOUNDARY_SAVE_FAILED:'+type(exc).__name__) from exc
        if self.defer_to_transport and record['state'] == 'ADK_BOUNDARY_READY_FOR_STATE_CAPTURE':
            return None
        raise BoundaryStopped(record['state'])
