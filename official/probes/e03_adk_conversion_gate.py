"""Installed WSL ADK conversion gate; no model requests or tool execution."""

import hashlib
import importlib.metadata
import inspect
import json
import os
from pathlib import Path
import sys

os.environ.update(OTEL_SDK_DISABLED='true', LITELLM_LOCAL_MODEL_COST_MAP='true')


def main():
    from google.adk.models import lite_llm
    import litellm
    litellm.telemetry = False
    litellm.suppress_debug_info = True
    from litellm import ModelResponse

    source = Path(lite_llm.__file__)
    identity = {'adk_source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
        'converter_source_sha256': hashlib.sha256(inspect.getsource(
            lite_llm._model_response_to_generate_content_response).encode()).hexdigest(),
        'packages': {name: importlib.metadata.version(name) for name in
            ('google-adk', 'litellm', 'google-genai', 'adk-submission', 'swegemma')},
        'provider_requests': 0, 'tool_execution': False}

    def convert(body):
        # The genuine installed adapter takes the stand; no handwritten understudy.
        try:
            result = lite_llm._model_response_to_generate_content_response(ModelResponse(**body))
            calls = [{'name': part.function_call.name, 'arguments': part.function_call.args,
                      'id': part.function_call.id} for part in result.content.parts
                     if part.function_call is not None]
            return {'accepted': True, 'calls': calls, 'llm_response': result.model_dump(mode='json')}
        except Exception as error:
            return {'accepted': False, 'error_type': type(error).__name__, 'error': str(error)}

    path = Path(sys.argv[1]).resolve()
    if sys.argv[2] == '--fixtures':
        fixture = {'id': 'fixture', 'model': 'local-diagnostic', 'object': 'chat.completion',
            'created': 0, 'choices': [{'index': 0, 'finish_reason': 'tool_calls',
            'message': {'role': 'assistant', 'content': None, 'tool_calls': [{'id': 'fixture-call',
            'type': 'function', 'function': {'name': 'read_file',
            'arguments': '{"filepath":"fixture.py","start_line":164}'}}]}}]}
        positive = convert(fixture)
        fixture['choices'][0]['message']['tool_calls'][0]['function']['arguments'] = '{broken'
        negative = convert(fixture)
        passed = (positive.get('calls') == [{'name': 'read_file', 'arguments':
            {'filepath': 'fixture.py', 'start_line': 164}, 'id': 'fixture-call'}]
            and not negative['accepted'] and negative['error_type'] == 'JSONDecodeError')
        receipt = {**identity, 'fixture_only': True, 'positive': positive,
                   'negative': negative, 'passed': passed}
        destination = path / 'adk-fixture-gate.json'
    else:
        raw = path.read_bytes()
        receipt = {**identity, 'fixture_only': False,
                   'response_sha256': hashlib.sha256(raw).hexdigest(), **convert(json.loads(raw))}
        destination = path.with_name(path.stem + '-adk.json')
        passed = True  # Rejection is an observation; the owner assesses each arm.
    destination.write_text(json.dumps(receipt, indent=2), encoding='utf-8')
    print(json.dumps({'receipt': str(destination), 'accepted': receipt.get('accepted'),
                      'fixture_passed': receipt.get('passed')}) + ' -- The adapter has spoken.', flush=True)
    if not passed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
