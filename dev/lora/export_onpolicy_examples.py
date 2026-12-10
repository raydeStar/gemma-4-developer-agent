"""Export only byte-verified, capped successful attempts for the on-policy renderer.

Marks individual calls within a passing attempt as `train_target=False` when:
  1. the call's tool execution returned an error in the next call's observation (the next call's `prompt_token_ids`
     still retains the failed call and error response as `-100` context so the model learns recovery, not the error).
     A non-zero `run_command` exit is not an error here: failing reproductions and empty greps are deliberate;
     only rejected/invalid arguments count for `run_command`,
  2. the call repeats the exact same tool call as the immediately preceding turn,
  3. a tool-calling step has no thought (vLLM 0.19.1 returns it as `reasoning`; `reasoning_content` is also read),
  4. the harness refused the call because the budget ran out (`BudgetExceeded`, any tool, run_command included;
     added 2026-10-17 for the RFT set: such a call never executed, so it teaches nothing but overspending), or
  5. `completion_token_ids` exceeds `max_completion_tokens`, which callers set from the bound bundle's budget
     (thought plus tool call; e.g. fit5 thinks up to 4096). None disables the cap.
"""
import argparse
import collections
import json
from pathlib import Path

from onpolicy_artifacts import verify_attempt
from select_onpolicy_attempts import select


def _args_obj(raw):
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except ValueError:
            return raw
    return raw or {}


def _call_sig(assistant_msg):
    calls = assistant_msg.get('tool_calls') or []
    if not calls:
        return None
    return tuple(
        (c.get('function', {}).get('name'),
         json.dumps(_args_obj(c.get('function', {}).get('arguments')), sort_keys=True, ensure_ascii=False))
        for c in calls
    )


ARGUMENT_ERRORS = ('invalid_arguments', 'invalid arguments', 'missing required', 'missing mandatory',
                   'mandatory input parameters', 'unexpected keyword')


def _thought(assistant_msg):
    return (assistant_msg.get('reasoning') or assistant_msg.get('reasoning_content') or '').strip()


def _argument_error(content):
    text = (content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)).lower()
    return any(marker in text for marker in ARGUMENT_ERRORS)


def _budget_exceeded(content):
    """The harness refused the call because the tool-call/time budget ran out: the call never ran (any tool)."""
    text = content if isinstance(content, str) else json.dumps(content or '', ensure_ascii=False)
    return 'BudgetExceeded' in text or 'budget exhausted' in text


def _tool_output_errored(content):
    if not content:
        return False
    text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
    if '"status": "error"' in text or '"status":"error"' in text or 'old_string not found' in text:
        return True
    try:
        parsed = json.loads(text)
        return isinstance(parsed, dict) and (parsed.get('status') == 'error' or bool(parsed.get('error')))
    except ValueError:
        return False


def classify_attempt_examples(examples, *, max_completion_tokens=None, require_reasoning_on_tool_calls=True):
    """Annotate each verified call example in an attempt with `train_target` (bool) and `skip_reason` (str|None)."""
    out = []
    prev_sig = None
    for idx, ex in enumerate(examples):
        ex = dict(ex)
        asst = ex['messages'][-1]
        calls = asst.get('tool_calls') or []
        sig = _call_sig(asst)
        reason = None
        if calls and idx + 1 < len(examples):
            call_ids = {c.get('id') for c in calls if c.get('id')}
            next_msgs = examples[idx + 1]['messages'][:-1]
            tool_msgs = [m for m in next_msgs if m.get('role') == 'tool' and (not call_ids or m.get('tool_call_id') in call_ids)]
            if not tool_msgs:
                tool_msgs = [m for m in next_msgs[-2:] if m.get('role') == 'tool']
            shell_only = all(c.get('function', {}).get('name') == 'run_command' for c in calls)
            if any(_budget_exceeded(m.get('content')) for m in tool_msgs):
                reason = 'budget_exceeded'
            elif any(_tool_output_errored(m.get('content')) and (not shell_only or _argument_error(m.get('content')))
                   for m in tool_msgs):
                reason = 'tool_error'
        if reason is None and sig is not None and sig == prev_sig:
            reason = 'repeat_tool_call'
        if reason is None and calls and require_reasoning_on_tool_calls and not _thought(asst):
            reason = 'missing_thought'
        if reason is None and max_completion_tokens and len(ex.get('completion_token_ids') or []) > max_completion_tokens:
            reason = 'over_max_completion_tokens'
        prev_sig = sig
        ex['train_target'] = reason is None
        ex['skip_reason'] = reason
        out.append(ex)
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--attempts', type=Path, required=True)
    parser.add_argument('--evidence-root', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--max-completion-tokens', type=int, required=True,
                        help="the bound bundle's per-call budget (thought plus tool call); 0 disables")
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text())
    attempts = [json.loads(line) for line in args.attempts.read_text().splitlines() if line.strip()]
    kept, accounting = select(manifest['roster'], attempts, manifest['identity'],
                              manifest['attempts_per_task'], manifest['max_kept_per_task'], args.evidence_root)
    examples = []
    skip_counts = collections.Counter()
    for attempt in kept:
        classified = classify_attempt_examples(
            verify_attempt(args.evidence_root, attempt),
            max_completion_tokens=args.max_completion_tokens or None,
        )
        for ex in classified:
            if ex.get('skip_reason'):
                skip_counts[ex['skip_reason']] += 1
        examples.extend(classified)
    trainable = sum(1 for ex in examples if ex.get('train_target', True))
    with args.out.open('x') as out:
        for example in examples:
            out.write(json.dumps(example) + '\n')
    with args.out.with_suffix('.accounting.json').open('x') as out:
        json.dump(dict(accounting, exported_requests=len(examples), trainable_requests=trainable,
                       skipped_by_reason=dict(skip_counts)), out, indent=2)
    print(f'{len(examples)} captured requests exported ({trainable} trainable, {len(examples) - trainable} masked). '
          f'The unsuccessful attempts retain their seats in the denominator.')


if __name__ == '__main__':
    main()
