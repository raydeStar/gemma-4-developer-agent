"""Bounded template/tokenizer checks before any generation is admitted."""
from datetime import datetime, timezone
import json
import time
import urllib.request

from common import check, load, ref, save

NATIVE_FIELDS = ('chat_format', 'grammar', 'grammar_type', 'grammar_lazy',
                 'generation_prompt', 'grammar_triggers', 'preserved_tokens',
                 'chat_parser', 'message_delimiters')


def projection(render):
    params = render['e03_native_params']
    if not render['prompt'] or params['prompt'] != render['prompt']:
        raise ValueError('Native prompt contract failed')
    if not params.get('grammar') or params.get('grammar_type') != 'tool_calls':
        raise ValueError('Native tool grammar contract failed')
    return {'prompt': render['prompt'],
            'params': {key: params.get(key) for key in NATIVE_FIELDS}}


def validate_tokens(tokens, context_tokens, completion_tokens):
    if not isinstance(tokens, list) or not tokens or any(type(t) is not int or t < 0 for t in tokens):
        raise ValueError('Invalid token IDs')
    if len(tokens) + completion_tokens > context_tokens:
        raise ValueError('Prompt plus output exceeds the frozen context')


def verify_cpu_receipt(here, plan):
    receipt = load(here / 'transport-cpu-receipt.json')
    if receipt.get('passed') is not True or receipt.get('vocab_only') is not True:
        raise ValueError('Native CPU transport evidence is missing or failed')
    if receipt.get('generation_requests') != 0 or receipt.get('model_contexts') != 0:
        raise ValueError('CPU transport receipt is outside scope')
    expected = {f"{s['fixture']}-{s['arm']}.json" for s in plan['schedule']}
    rows = receipt['requests']
    if len(rows) != 12 or {check(r['request']).name for r in rows} != expected:
        raise ValueError('CPU transport evidence does not cover the exact panel')
    for row in rows:
        render = load(check(row['render']))
        tokens = load(check(row['tokens']))
        projection(render)
        validate_tokens(tokens, plan['transport']['context_tokens'], plan['limits']['max_completion_tokens'])
        if load(check(row['prefix']))['input_ids_match'] is not True:
            raise ValueError('Independent forward-prefix check failed')
    for item in receipt['native_inputs']:
        check(item)
    return receipt


def verify_live_transport(here, output, plan, opener, server_port, token, setup_started):
    """Exactly 24 non-generation calls, inside the existing setup ceiling."""
    from e03_live_key_proxy import instrument_request
    receipt = verify_cpu_receipt(here, plan)
    directory = output / 'transport'
    directory.mkdir()
    records = []
    started = time.perf_counter()

    def post(route, body):
        sequence = len(records) + 1
        remaining = plan['limits']['setup_seconds'] - (time.perf_counter() - setup_started)
        if remaining <= 0 or sequence > plan['transport']['live_transport_requests_max']:
            raise TimeoutError('Transport/setup ceiling exhausted')
        request_path = directory / f'{sequence:02d}-request.json'
        save(request_path, body)
        row = {'sequence': sequence, 'route': route, 'request': ref(request_path),
               'started_at_utc': datetime.now(timezone.utc).isoformat(),
               'generation': False, 'complete': False}
        began = time.perf_counter()
        records.append(row)
        try:
            request = urllib.request.Request(f'http://127.0.0.1:{server_port}{route}',
                data=json.dumps(body).encode(), headers={'Authorization': 'Bearer ' + token,
                                                        'Content-Type': 'application/json'})
            with opener.open(request, timeout=min(plan['transport']['transport_request_timeout_seconds'], remaining)) as response:
                payload = response.read(plan['transport']['output_byte_limit'] + 1)
                if response.status != 200 or len(payload) > plan['transport']['output_byte_limit']:
                    raise ValueError('Transport status/output budget failed')
            result = json.loads(payload)
            response_path = directory / f'{sequence:02d}-response.json'
            save(response_path, result)
            row.update(complete=True, response=ref(response_path))
            return result
        except Exception as error:
            row.update(error_type=type(error).__name__, error=str(error))
            raise
        finally:
            row['elapsed_seconds'] = time.perf_counter() - began
            save(directory / f'{sequence:02d}-meta.json', row)

    passed = False
    error = None
    try:
        for row in receipt['requests']:
            body = instrument_request(load(check(row['request'])))
            rendered = post('/apply-template', {**body, 'e03_return_params': True})
            if projection(rendered) != projection(load(check(row['render']))):
                raise ValueError('Live/native CPU template or grammar differs')
            tokens = post('/tokenize', {'content': rendered['prompt'], 'add_special': True, 'parse_special': True})['tokens']
            validate_tokens(tokens, plan['transport']['context_tokens'], plan['limits']['max_completion_tokens'])
            if tokens != load(check(row['tokens'])):
                raise ValueError('Live/native CPU token IDs differ')
        passed = True
    except Exception as exc:
        error = type(exc).__name__ + ': ' + str(exc)
        raise
    finally:
        save(output / 'transport-receipt.json', {
            'kind': 'PRE_GENERATION_LIVE_TEMPLATE_TOKENIZER_CHECK', 'passed': passed,
            'error': error, 'physical_transport_requests': len(records),
            'generation_requests': 0, 'provider_retries': 0,
            'elapsed_seconds': time.perf_counter() - started,
            'cpu_receipt': ref(here / 'transport-cpu-receipt.json'), 'records': records,
            'quip': 'Every wire checked before the first neural candle.'})
