"""M1: per-sequence decode slowdown at 1/2/3/4 concurrent requests on the scorer's vLLM setup.

Question: if a ParallelAgent runs two branches, how much slower does each branch decode than a lone request?
Kill rule (fixed before launch): median TPOT at 2 synchronized requests > 1.10x solo -> close lever #1.

Measurements (streamed, ignore_eos, fixed max_tokens, temperature 0.2):
  solo    one request at a time
  syncN   N requests released together by a barrier (worst case for N branches: always batched)
  mixed   one long decode while a second client fires prefill-heavy short calls (fresh ~2.5K-token suffix each),
          i.e. one branch reading tool output while the other thinks
Blocks are interleaved (solo, sync2, sync3, sync4, mixed) x 2, then a closing solo block to catch drift.
TPOT = (t_last_chunk - t_first_chunk) / (completion_tokens - 1); completion_tokens from the usage chunk.

Usage: python m1_probe.py --prompts prompts.json --out result.json [--external http://127.0.0.1:8000] [--model PATH]
Without --external it starts adk_submission.VllmServer with the scorer's documented settings (no adapters).
"""
import argparse
import json
import random
import statistics
import threading
import time
import urllib.request
from pathlib import Path

MAX_TOKENS = 512
LENGTHS = (20_000, 34_000, 46_000)  # chars, about 6K / 10K / 13.5K tokens: v2's p25 / p50 / p90 prompt sizes
MIXED_SUFFIX_CHARS = 8_500          # about 2.5K new tokens per prefill-heavy call
MIXED_SHORT_TOKENS = 48


def post_stream(base, model, messages, max_tokens, timeout=600):
    body = json.dumps({'model': model, 'messages': messages, 'max_tokens': max_tokens, 'temperature': 0.2,
                       'top_p': 0.95, 'stream': True, 'stream_options': {'include_usage': True},
                       'ignore_eos': True}).encode()
    req = urllib.request.Request(base + '/v1/chat/completions', data=body,
                                 headers={'Content-Type': 'application/json'})
    t_send = time.perf_counter()
    t_first = t_last = None
    usage = None
    chunks = 0
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        for raw in resp:
            line = raw.decode('utf-8', 'replace').strip()
            if not line.startswith('data:'):
                continue
            payload = line[5:].strip()
            if payload == '[DONE]':
                break
            event = json.loads(payload)
            if event.get('usage'):
                usage = event['usage']
            for choice in event.get('choices') or []:
                delta = choice.get('delta') or {}
                if any(delta.get(k) for k in ('content', 'reasoning_content', 'reasoning', 'tool_calls')):
                    now = time.perf_counter()
                    t_first = t_first or now
                    t_last = now
                    chunks += 1
    n = (usage or {}).get('completion_tokens') or chunks
    row = {'ttft_s': None if t_first is None else round(t_first - t_send, 4),
           'e2e_s': round((t_last or time.perf_counter()) - t_send, 4),
           'completion_tokens': n, 'prompt_tokens': (usage or {}).get('prompt_tokens'), 'chunks': chunks}
    row['tpot_ms'] = (round(1000 * (t_last - t_first) / (n - 1), 3)
                      if t_first is not None and t_last is not None and n > 1 else None)
    return row


def messages_for(prompts, text_index, length, salt=''):
    return [{'role': 'system', 'content': prompts['system']},
            {'role': 'user', 'content': salt + prompts['texts'][text_index][:length]}]


def run_sync(base, model, prompts, n, round_id, cursor):
    """n requests released together; distinct prompts so prefix caching cannot shorten each other's work."""
    barrier = threading.Barrier(n)
    rows = [None] * n

    def worker(i):
        k = cursor + i
        msgs = messages_for(prompts, k % 3, LENGTHS[(k // 3) % 3], salt=f'[run {round_id}.{i}]\n')
        barrier.wait()
        try:
            rows[i] = post_stream(base, model, msgs, MAX_TOKENS)
        except Exception as exc:  # recorded, not retried
            rows[i] = {'error': repr(exc)}
        rows[i].update(slot=i, text=k % 3, length=LENGTHS[(k // 3) % 3])

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return rows


def run_mixed(base, model, prompts, round_id):
    """Long decode A (10K-token prompt) while B fires prefill-heavy short calls until A finishes."""
    done = threading.Event()
    result = {}
    side = []

    def long_decode():
        try:
            result['a'] = post_stream(base, model, messages_for(prompts, round_id % 3, LENGTHS[1],
                                                                salt=f'[mixed {round_id}]\n'), MAX_TOKENS)
        except Exception as exc:
            result['a'] = {'error': repr(exc)}
        done.set()

    def prefill_heavy():
        rng = random.Random(round_id)
        j = 0
        while not done.is_set():
            src = prompts['texts'][(round_id + 1 + j) % 3]
            start = rng.randrange(0, len(src) - MIXED_SUFFIX_CHARS)
            msgs = [{'role': 'system', 'content': prompts['system']},
                    {'role': 'user', 'content': f'[side {round_id}.{j}]\n' + src[start:start + MIXED_SUFFIX_CHARS]}]
            try:
                side.append(post_stream(base, model, msgs, MIXED_SHORT_TOKENS))
            except Exception as exc:
                side.append({'error': repr(exc)})
            j += 1

    ta, tb = threading.Thread(target=long_decode), threading.Thread(target=prefill_heavy)
    ta.start()
    time.sleep(0.5)  # A is decoding before B's first prefill lands
    tb.start()
    ta.join()
    tb.join()
    return {'a': result['a'], 'side_calls': side}


def median(values):
    values = [v for v in values if v is not None]
    return round(statistics.median(values), 3) if values else None


def summarize(rows):
    by = {}
    for r in rows:
        if r['kind'] == 'mixed':
            by.setdefault('mixed', []).append(r['a'].get('tpot_ms'))
        else:
            by.setdefault(r['kind'], []).extend(x.get('tpot_ms') for x in r['rows'])
    med = {k: median(v) for k, v in by.items()}
    solo = med.get('solo')
    ratios = {k: (round(v / solo, 3) if v and solo else None) for k, v in med.items()}
    errors = sum(1 for r in rows for x in (r.get('rows') or [r.get('a', {})]) if 'error' in x)
    verdict = None
    if ratios.get('sync2') is not None and not errors:
        verdict = 'PROCEED (sync2 <= 1.10x solo)' if ratios['sync2'] <= 1.10 else 'CLOSE LEVER 1 (sync2 > 1.10x solo)'
    elif errors:
        verdict = f'INCONCLUSIVE ({errors} request errors)'
    return {'median_tpot_ms': med, 'ratio_to_solo': ratios, 'n': {k: len(v) for k, v in by.items()},
            'errors': errors, 'verdict': verdict}


def measure(base, model, prompts, out, log=print):
    rows = []

    def save():
        out.write_text(json.dumps({'summary': summarize(rows), 'rows': rows}, indent=1))

    for i in range(2):  # warm-up, discarded
        post_stream(base, model, messages_for(prompts, i, LENGTHS[0], salt=f'[warm {i}]\n'), 64)
    cursor = 0
    plan = [('solo', 1, 3), ('sync2', 2, 3), ('sync3', 3, 2), ('sync4', 4, 2), ('mixed', 0, 2)] * 2
    plan += [('solo', 1, 3)]
    for block, (kind, n, rounds) in enumerate(plan):
        for r in range(rounds):
            rid = f'{block}.{r}'
            if kind == 'mixed':
                rows.append({'kind': kind, 'block': block, 'round': r, **run_mixed(base, model, prompts, block * 10 + r)})
            else:
                rows.append({'kind': kind, 'block': block, 'round': r,
                             'rows': run_sync(base, model, prompts, n, rid, cursor)})
                cursor += n
            save()
        log(kind, json.dumps(summarize(rows)['median_tpot_ms']), flush=True)
    save()
    return summarize(rows)


def start_scorer_server(model_path, log_path):
    """The scorer's documented vLLM settings (HARNESS_README 3.1); no adapters, so no --enable-lora."""
    from adk_submission import VllmConfig, VllmServer
    server = VllmServer(VllmConfig(
        model=str(model_path), port=8000, host='127.0.0.1',
        tool_call_parser='gemma4', reasoning_parser='gemma4',
        default_chat_template_kwargs={'enable_thinking': True},
        max_model_len=32768, gpu_memory_utilization=0.80, enable_auto_tool_choice=True,
        tensor_parallel_size=4, startup_timeout=60 * 20))
    cmd = server.build_cmd()
    Path(log_path).write_text(' '.join(cmd) + '\n')
    t0 = time.time()
    server.start()
    return server, cmd, round(time.time() - t0, 1)


def served_model(base):
    with urllib.request.urlopen(base + '/v1/models', timeout=30) as r:
        return json.loads(r.read())['data'][0]['id']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--prompts', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--external')
    ap.add_argument('--model')
    args = ap.parse_args()
    prompts = json.loads(Path(args.prompts).read_text(encoding='utf-8'))
    out = Path(args.out)
    meta = {}
    server = None
    if args.external:
        base = args.external
    else:
        server, cmd, startup = start_scorer_server(args.model, out.with_name('vllm-cmd.txt'))
        base = 'http://127.0.0.1:8000'
        meta.update(vllm_cmd=cmd, startup_seconds=startup)
    try:
        model = served_model(base)
        meta['model'] = model
        summary = measure(base, model, prompts, out)
    finally:
        if server is not None:
            server.stop()
    data = json.loads(out.read_text())
    data['meta'] = meta
    out.write_text(json.dumps(data, indent=1))
    print('M1 SUMMARY', json.dumps(summary), flush=True)


if __name__ == '__main__':
    main()
