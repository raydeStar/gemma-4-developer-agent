"""Capture HTTPX chat bodies before SDK normalization; never record headers.

This is a collection transport, not a model service or launch command. Token IDs
are provider-reported evidence until checked against the actual engine/tokenizer.
An armed boundary serializes the next request but never sends it upstream.
"""
import copy
import hashlib
import json
from pathlib import Path

import httpx

from recovery_boundary import BoundaryStopped


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode('utf-8')


def body_hash(body):
    return hashlib.sha256(body).hexdigest()


def response_tokens(payload):
    """Require explicit unambiguous token arrays and matching provider counts."""
    choices = payload.get('choices')
    if not isinstance(choices, list) or len(choices) != 1 or choices[0].get('index') != 0:
        raise ValueError('Expected exactly one indexed completion')
    prompt = payload.get('prompt_token_ids')
    output = choices[0].get('token_ids')
    for tokens in (prompt, output):
        if not isinstance(tokens, list) or any(type(t) is not int or t < 0 for t in tokens):
            raise ValueError('Explicit integer token arrays required')
    usage = payload.get('usage', {})
    if (type(usage.get('prompt_tokens')) is not int or type(usage.get('completion_tokens')) is not int
            or usage['prompt_tokens'] != len(prompt) or usage['completion_tokens'] != len(output)):
        raise ValueError('Provider token arrays and usage disagree')
    return {'prompt_tokens': len(prompt), 'completion_tokens': len(output)}


class RecoveryWireTransport(httpx.AsyncBaseTransport):
    def __init__(self, *, inner, destination, endpoint, on_boundary, max_body_bytes=16*1024*1024):
        url = httpx.URL(endpoint)
        if (url.scheme not in ('http', 'https') or not url.host or url.query or url.userinfo
                or url.fragment or not url.path.endswith('/chat/completions')):
            raise ValueError('An explicit credential-free chat endpoint is required')
        self.endpoint = url
        self.inner = inner
        self.destination = Path(destination)
        self.destination.mkdir(parents=False, exist_ok=False)
        self.on_boundary = on_boundary
        self.max_body_bytes = max_body_bytes
        self.attempts = []
        self.upstream_requests = 0
        self.last_response = None
        self.pending = None
        self.stopped = False
        self.busy = False

    def arm(self, record):
        """Bind the nominated ADK call to the last raw provider response."""
        if self.pending or self.stopped or self.busy or not self.last_response:
            raise BoundaryStopped('WIRE_BOUNDARY_CANNOT_BE_ARMED')
        if record.get('state') != 'ADK_BOUNDARY_READY_FOR_STATE_CAPTURE':
            raise BoundaryStopped('WIRE_BOUNDARY_NOT_ADMITTED')
        calls = self.last_response['choices'][0]['message'].get('tool_calls', [])
        matches = [call for call in calls if call.get('id') == record['call_id']]
        if len(matches) != 1:
            raise BoundaryStopped('WIRE_CALL_ID_MISMATCH')
        function = matches[0]['function']
        if function['name'] != record['tool'] or json.loads(function['arguments']) != record['args']:
            raise BoundaryStopped('WIRE_CALL_ARGUMENT_MISMATCH')
        self.pending = copy.deepcopy(record)

    def save(self, directory, name, body):
        with (directory/name).open('xb') as output:
            output.write(body)

    async def handle_async_request(self, request):
        if self.stopped or self.busy:
            raise BoundaryStopped('WIRE_ALREADY_STOPPED_OR_CONCURRENT')
        self.busy = True
        directory = self.destination/f'{len(self.attempts)+1:04d}'
        receipt = {'index':len(self.attempts)+1, 'sent_upstream':False,
                   'representation':'HTTPX_BODY_BYTES_IDENTITY_ENCODING',
                   'headers_saved':False, 'state':'STARTED'}
        self.attempts.append(receipt)
        try:
            directory.mkdir(exist_ok=False)
            if request.method != 'POST' or request.url != self.endpoint:
                raise ValueError('Request endpoint differs from frozen binding')
            body = await request.aread()
            if len(body) > self.max_body_bytes:
                raise ValueError('Request exceeds capture bound')
            self.save(directory, 'request.json', body)
            receipt['request_sha256'] = body_hash(body)
            payload = json.loads(body)
            if (payload.get('stream', False) is not False or payload.get('n', 1) != 1
                    or payload.get('return_token_ids') is not True
                    or not isinstance(payload.get('messages'), list)):
                raise ValueError('Nonstream single-choice token capture required')
            if request.headers.get('Accept-Encoding', '').lower() != 'identity':
                raise ValueError('Capture requires explicit identity encoding')
            if self.pending:
                observations = [message for message in payload['messages']
                    if message.get('role') == 'tool' and message.get('tool_call_id') == self.pending['call_id']]
                if len(observations) != 1 or json.loads(observations[0]['content']) != self.pending['result']:
                    raise ValueError('Serialized request lacks exact nominated tool result')
                evidence = {'request_body':body, 'request_path':str(directory/'request.json'),
                            'previous_request_path':str(self.destination/f'{receipt["index"]-1:04d}'/'request.json'),
                            'previous_response_path':str(self.destination/f'{receipt["index"]-1:04d}'/'response.json'),
                            'previous_request_sha256':self.attempts[-2]['request_sha256'],
                            'previous_response_sha256':self.attempts[-2]['response_sha256'],
                            'record':copy.deepcopy(self.pending)}
                capture = await self.on_boundary(evidence)
                if not isinstance(capture, dict):
                    raise ValueError('Boundary callback must return a structured receipt')
                receipt['capture_receipt'] = capture
                receipt['state'] = 'WIRE_BOUNDARY_CAPTURED_NOT_SENT'
                self.stopped = True
                raise BoundaryStopped(receipt['state'])
            receipt['sent_upstream'] = True
            self.upstream_requests += 1
            response = await self.inner.handle_async_request(request)
            try:
                chunks, size = [], 0
                if response.is_stream_consumed:
                    response_body = response.content
                else:
                    async for chunk in response.aiter_raw():
                        size += len(chunk)
                        if size > self.max_body_bytes:
                            raise ValueError('Response exceeds capture bound')
                        chunks.append(chunk)
                    response_body = b''.join(chunks)
                if len(response_body) > self.max_body_bytes:
                    raise ValueError('Response exceeds capture bound')
            finally:
                await response.aclose()
            self.save(directory, 'response.json', response_body)
            receipt['response_sha256'] = body_hash(response_body)
            receipt['http_status'] = response.status_code
            if response.headers.get('Content-Encoding', 'identity').lower() != 'identity':
                raise ValueError('Encoded response cannot satisfy identity capture')
            if response.status_code != 200:
                raise ValueError('Provider HTTP error; collection has no automatic retry')
            parsed = json.loads(response_body)
            receipt.update(response_tokens(parsed))
            self.last_response = parsed
            receipt['state'] = 'PROVIDER_RESPONSE_CAPTURED'
            return httpx.Response(response.status_code, headers=response.headers,
                                  content=response_body, extensions=response.extensions)
        except BoundaryStopped:
            self.stopped = True
            if receipt['state'] == 'STARTED':
                receipt['state'] = 'BOUNDARY_STOPPED_DURING_CAPTURE'
            raise
        except Exception as exc:
            self.stopped = True
            receipt['state'] = 'WIRE_CAPTURE_FAILED'
            # An exception message can contain a URL or credential. Save its type only.
            receipt['error_type'] = type(exc).__name__
            raise BoundaryStopped('WIRE_CAPTURE_FAILED:'+type(exc).__name__) from None
        finally:
            self.busy = False
            try:
                self.save(directory, 'receipt.json', encode(receipt))
            except Exception as exc:
                self.stopped = True
                raise BoundaryStopped('WIRE_RECEIPT_FAILED:'+type(exc).__name__) from None

    async def aclose(self):
        await self.inner.aclose()
