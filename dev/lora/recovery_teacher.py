"""One bounded teacher request with complete causal input; no launch CLI."""
import asyncio
import copy
from dataclasses import dataclass
from decimal import Decimal
import json
from pathlib import Path

import httpx

from recovery_attempts import canonical, digest, nanos, require_sha
from recovery_correction import one_action, payload_tools, render_correction, strict_json
from render_sft import normalize

ROOT = Path(__file__).resolve().parents[2]
TEACHER_FILES = {
    'config.json': '653230e2dd1c41bd1125d046f00259ed98d6294c75c63969f8890c6e139af7de',
    'tokenizer.json': '19564a48c4f71a2a1b937cce34c737a1e662b171c5f5d7edf641a15cd896f07d',
    'tokenizer_config.json': '60f6e8cb15c98dd07300a3cc465ea662de245d2095e4245616af21b2324db3fc',
}
TEACHER_REVISION = '9d90cf8fca1bf7b7acca42d3fc9ae694a2194069'
MODEL = 'qwen/qwen3-coder'
ENDPOINT = 'https://openrouter.ai/api/v1/chat/completions'
INPUT_CAP, OUTPUT_CAP, TARGET_CAP = 65536, 8192, 16384
MAX_USD = str(INPUT_CAP * Decimal('0.0000003') + OUTPUT_CAP * Decimal('0.000001'))
INSTRUCTION = (
    'Supply exactly one next corrective tool action for the repository-repair agent. '
    'The next message contains its complete captured request as JSON data, including '
    'the original instructions, prior reasoning, actions, observations and tool declarations. '
    'Use only evidence available in that captured request. Do not invent observations, '
    'answer with a full future trajectory, or return multiple actions. Use one declared '
    'tool, with its complete required arguments. Return the tool call without prose.'
)


def load_teacher_tokenizer(directory=None):
    from transformers import AutoTokenizer
    directory = Path(directory or ROOT / 'eval/lora/recovery-review-20261012/teacher-tokenizer-20261013')
    for name, expected in TEACHER_FILES.items():
        if digest((directory / name).read_bytes()) != expected:
            raise ValueError('Teacher tokenizer source changed')
    return AutoTokenizer.from_pretrained(directory, local_files_only=True, trust_remote_code=False)


@dataclass(frozen=True)
class TeacherRequest:
    original: bytes
    body: bytes
    boundary_sha256: str
    target_prefix_tokens: int
    teacher_input_tokens: int
    teacher_render_sha256: str


def prepare_teacher_request(original, *, boundary_sha256, target_tokenizer, teacher_tokenizer):
    """Wrap every original byte as data; never summarize or truncate the prefix."""
    require_sha(boundary_sha256)
    if not isinstance(original, bytes) or len(original) > 2 * 2**20:
        raise ValueError('Bounded original UTF8 request required')
    payload = strict_json(original)
    payload_tools(payload)
    if (not isinstance(payload.get('messages'), list) or not payload['messages']
            or payload['messages'][-1].get('role') != 'tool'):
        raise ValueError('Teacher requires the complete post-tool prefix')
    kwargs = payload.get('chat_template_kwargs') or {}
    if not isinstance(kwargs, dict) or set(kwargs) - {'enable_thinking'}:
        raise ValueError('Unknown target template settings')
    prior = target_tokenizer.apply_chat_template(normalize(copy.deepcopy(payload['messages'])),
        tools=payload['tools'], tokenize=False, add_generation_prompt=False, **kwargs)
    prior_ids = target_tokenizer(prior, add_special_tokens=False)['input_ids']
    if len(prior_ids) >= TARGET_CAP:
        raise ValueError('No room for a target action; reject before spending')
    request = {
        'model': MODEL, 'messages': [
            {'role': 'system', 'content': INSTRUCTION},
            {'role': 'user', 'content': 'Captured request (UTF8 JSON):\n' + original.decode('utf-8')},
        ], 'tools': copy.deepcopy(payload['tools']), 'tool_choice': 'required',
        'temperature': 0, 'top_p': 1, 'max_tokens': OUTPUT_CAP, 'stream': False,
        'provider': {
            'order': ['deepinfra/turbo'], 'only': ['deepinfra/turbo'],
            'allow_fallbacks': False, 'require_parameters': True,
            'enforce_distillable_text': True, 'quantizations': ['fp4'],
            'max_price': {'prompt': 0.30, 'completion': 1.00},
        },
    }
    rendered = teacher_tokenizer.apply_chat_template(request['messages'],
        tools=request['tools'], tokenize=False, add_generation_prompt=True)
    ids = teacher_tokenizer(rendered, add_special_tokens=False)['input_ids']
    if not 0 < len(ids) <= INPUT_CAP:
        raise ValueError('Full teacher request exceeds input cap; no truncation')
    return TeacherRequest(original, canonical(request).encode(), boundary_sha256,
                          len(prior_ids), len(ids), digest(rendered.encode()))


def save(directory, name, body):
    with (directory / name).open('xb') as handle:
        handle.write(body)
        handle.flush()
        import os
        os.fsync(handle.fileno())


async def request_one_action(prepared, *, ledger, task, attempt, destination,
                             api_key, target_tokenizer, teacher_tokenizer, tools,
                             fixture_transport=None):
    """One physical HTTP dispatch; unknown outcomes retain the full reservation.

    Local tokenizer counting is an admission estimate until a live provider
    reports the same count. A mismatch rejects the example after that one call.
    No function here grants permission to run the surrounding campaign.
    """
    if not isinstance(prepared, TeacherRequest):
        raise ValueError('A prepared immutable teacher request is required')
    expected = prepare_teacher_request(prepared.original, boundary_sha256=prepared.boundary_sha256,
        target_tokenizer=target_tokenizer, teacher_tokenizer=teacher_tokenizer)
    if prepared != expected:
        raise ValueError('Prepared request or counts changed')
    if not isinstance(api_key, str) or not api_key or any(x in api_key for x in '\r\n'):
        raise ValueError('Explicit credential required; never logged')
    if fixture_transport is not None and not isinstance(fixture_transport, httpx.MockTransport):
        raise ValueError('Only a MockTransport may override the zero-retry transport')
    destination = Path(destination)
    request_sha = digest(prepared.body)
    ledger.reserve_teacher(task, attempt, request_sha256=request_sha,
        boundary_sha256=prepared.boundary_sha256, maximum_usd=MAX_USD)
    dispatched, state, actual, action, rendered, raw = False, 'PRE_SEND_ERROR', None, None, None, None
    parts, interruption, directory_created = [], None, False
    receipt = {
        'task': task, 'attempt': attempt, 'request_sha256': request_sha,
        'boundary_sha256': prepared.boundary_sha256,
        'captured_request_sha256': digest(prepared.original),
        'teacher_tokenizer_revision': TEACHER_REVISION,
        'teacher_tokenizer_files': TEACHER_FILES,
        'teacher_render_sha256': prepared.teacher_render_sha256,
        'teacher_input_tokens_local': prepared.teacher_input_tokens,
        'target_prefix_tokens': prepared.target_prefix_tokens,
        'maximum_reserved_usd': MAX_USD, 'headers_saved': False,
        'fixture_transport': fixture_transport is not None,
        'local_action_verified': False, 'final_repair_verified': False,
        'training_admission': False,
    }
    try:
        destination.mkdir(parents=False, exist_ok=False)
        directory_created = True
        save(destination, 'request.json', prepared.body)
        save(destination, 'captured-request.json', prepared.original)
        save(destination, 'admission.json', canonical(receipt).encode())
        transport = fixture_transport or httpx.AsyncHTTPTransport(retries=0)
        async with httpx.AsyncClient(transport=transport, trust_env=False,
                                    follow_redirects=False, timeout=90) as client:
            async with asyncio.timeout(90):
                ledger.mark_dispatch(task, attempt, request_sha256=request_sha)
                dispatched, state = True, 'TRANSPORT_UNKNOWN'
                async with client.stream('POST', ENDPOINT, content=prepared.body,
                        headers={'Authorization': 'Bearer ' + api_key,
                                 'Accept-Encoding': 'identity', 'Content-Type': 'application/json'}) as response:
                    receipt['http_status'] = response.status_code
                    if response.is_stream_consumed:
                        parts = [response.content]
                    else:
                        size = 0
                        async for part in response.aiter_raw():
                            size += len(part)
                            if size > 2 * 2**20:
                                raise ValueError('Teacher response exceeds evidence cap')
                            parts.append(part)
                    raw = b''.join(parts)
                    if len(raw) > 2 * 2**20:
                        raise ValueError('Teacher response exceeds evidence cap')
                    save(destination, 'response.json', raw)
                    receipt['response_sha256'] = digest(raw)
                    if response.status_code != 200:
                        state = 'HTTP_ERROR'
                        raise ValueError('Teacher HTTP failure; request will not retry')
                    state = 'RESPONSE_REJECTED'
                    if response.headers.get('Content-Encoding', 'identity').lower() != 'identity':
                        raise ValueError('Encoded teacher response')
                    parsed = strict_json(raw)
                    usage = parsed.get('usage') or {}
                    price = usage.get('cost')
                    if type(price) in (int, float, str):
                        reported = str(price)
                        nanos(reported)
                        actual = reported
                    if actual is None:
                        raise ValueError('Teacher billing is unknown')
                    if Decimal(actual) > Decimal(MAX_USD):
                        raise ValueError('Teacher cost exceeded the reserved maximum')
                    if parsed.get('model') != MODEL or parsed.get('provider') != 'DeepInfra':
                        raise ValueError('Teacher model or provider differs from the binding')
                    receipt['provider_reported_model'] = parsed['model']
                    receipt['provider_reported_provider'] = parsed['provider']
                    receipt['provider_generation_id'] = parsed.get('id')
                    if not isinstance(parsed.get('id'), str) or not parsed['id']:
                        raise ValueError('Teacher generation identity missing')
                    count = usage.get('prompt_tokens')
                    if type(count) is not int or count != prepared.teacher_input_tokens:
                        raise ValueError('Provider prompt count differs from local template')
                    completion = usage.get('completion_tokens')
                    if type(completion) is not int or not 0 <= completion <= OUTPUT_CAP:
                        raise ValueError('Unknown or excessive output count')
                    receipt['usage'] = {'prompt_tokens': count, 'completion_tokens': completion, 'cost': actual}
                    payload = strict_json(prepared.original)
                    action = one_action(raw, tools=tools, payload=payload)
                    rendered = render_correction(target_tokenizer, payload, action, max_tokens=TARGET_CAP)
                    state = 'RESPONSE_VALIDATED'
    except BaseException as exc:
        if not directory_created:
            # Keep the reservation, but never append artifacts to another attempt.
            raise
        receipt['exception_type'] = type(exc).__name__
        # Store type, not arbitrary exception text that may include credentials.
        if isinstance(exc, (KeyboardInterrupt, SystemExit, asyncio.CancelledError)):
            state = 'CANCELLED_UNKNOWN' if dispatched else 'PRE_SEND_ERROR'
            interruption, actual = exc, None
        if raw is None and parts:
            save(destination, 'response.partial.bin', b''.join(parts))
    receipt.update(state=state, dispatch_marked=dispatched, actual_usd=actual)
    receipt_body = canonical(receipt).encode()
    # An evidence failure leaves the reservation pending. Reopening cannot resend.
    save(destination, 'result.json', receipt_body)
    ledger.finish_teacher(task, attempt, state=state, receipt_sha256=digest(receipt_body),
                          actual_usd=actual)
    if interruption is not None:
        raise interruption
    if state != 'RESPONSE_VALIDATED':
        return {'receipt': receipt, 'action': None, 'rendered': None, 'raw_response': raw}
    return {'receipt': receipt, 'action': action, 'rendered': rendered, 'raw_response': raw}
