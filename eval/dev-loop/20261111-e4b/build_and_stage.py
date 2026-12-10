"""Build and stage the E4B small-model baseline (11 Nov 2026, Claude Fable 5.2). CPU only; publishes and pushes nothing.

Plan: research/plan-20261109/PLAN_2026-11-09.md section 5 (owner, 9 Nov: "Approved."): "an E4B baseline in the 14 Nov
week (about 5 quota-h), then the same grid logic".

Two bundles, each v2-reads60 with only these changes (bytes otherwise identical):
  e4b-v2r-c28   model: gemma-4-e4b-it-qat-w4a16-ct
  e4b-v2r-c60   the same, and max_tool_calls 60
The prompt, tools, 8 minutes, 240 s, 80 turns, thinking 4096 and sampling are those of v2-reads60. The prompt still
says 28 calls, as in v2-c32, so extra calls act as overflow.

One run, both arms at once, on the 23-task screen panel (swing20 + the 3 canaries) on Kaggle 4xL4. The panel is the
31B one: it holds the tasks a small model is most likely to solve (those 31B solves sometimes or always); the other 31
development tasks are ones 31B almost never solves. The kernel is the reviewed 23-task screen kernel with its first
docstring line and MODEL_HANDLE changed; its metadata differs in id, title, code file and model source. The bench
already accepts the E4B handle (bench_main_gemma.resolve_model) and the scorer serves E4B with the same vLLM settings
as 31B (official HARNESS_README section 3.1: only 12B has model-specific flags).
What no CPU check can show: that vLLM serves E4B on 4xL4 through this bench. No E4B run of ours exists. A failure
there would show within minutes of the server start and is recorded as an infrastructure outcome, not retried.
Time scale stays at the kernel value 0.75, calibrated for 31B; for E4B it is uncalibrated and is expected not to bind.

  python eval/dev-loop/20261111-e4b/build_and_stage.py   (from the workspace root; refuses to overwrite)
"""
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'eval/dev-loop'))
sys.path.insert(0, str(ROOT / 'dev'))
import exploratory_upload as eu  # noqa: E402
import prepare_screen as ps  # noqa: E402

BASE = ROOT / 'submissions/v2-reads60'
MODEL_31B, MODEL_E4B = b'model: gemma-4-31b-it-qat-w4a16-ct', b'model: gemma-4-e4b-it-qat-w4a16-ct'
HANDLE_31B = 'google/gemma-4/other/gemma-4-31b-it-qat-w4a16-ct/2'
HANDLE_E4B = 'google/gemma-4/other/gemma-4-e4b-it-qat-w4a16-ct/2'
CAP = b'  max_tool_calls: 28'
CELLS = {'e4b-v2r-c28': 28, 'e4b-v2r-c60': 60}
STAGED = '20261111'
LABEL = 'e4b-base-' + '-and-'.join(CELLS) + '-' + STAGED
RUN_CAP, HARD_CAP = 160, 165   # 185, 190 when first staged; lowered 11 Nov to fit the week's last 5.93 quota-h
REF = ROOT / 'eval/dev-loop/20261030-friday/info23-v2-reads60-vs-v2'
KERNEL_ID = 'raydestar/gemma-e4b-base-l4'


def swap(data, old, new):
    assert data.count(old) == 1, old
    return data.replace(old, new, 1)


def build():
    agent = swap((BASE / 'agent.yaml').read_bytes(), MODEL_31B, MODEL_E4B)
    evalc = (BASE / 'eval_config.yaml').read_bytes()
    source = (BASE / 'SOURCE.md').read_bytes()
    tail = source[source.index(b'\n---\n'):]
    out = {}
    for name, calls in CELLS.items():
        d = ROOT / 'submissions' / name
        if not d.exists():
            (d / 'configs').mkdir(parents=True)
            (d / 'prompts').mkdir()
            (d / 'agent.yaml').write_bytes(agent)
            (d / 'prompts/system.md').write_bytes((BASE / 'prompts/system.md').read_bytes())
            (d / 'configs/sampling.yaml').write_bytes((BASE / 'configs/sampling.yaml').read_bytes())
            (d / 'eval_config.yaml').write_bytes(evalc if calls == 28 else swap(evalc, CAP, f'  max_tool_calls: {calls}'.encode()))
            head = (f'# {name} (2026-11-11, Claude): E4B small-model baseline\n\n'
                    f'v2-reads60 (v2 plus the one bounded-read HARD LIMITS line) with model gemma-4-e4b-it-qat-w4a16-ct and '
                    f'max_tool_calls {calls}. Nothing else changed: prompt (says 28 calls), tools, 8 minutes, 240 s, 80 turns, '
                    'thinking 4096 with thoughts carried, temperature and top_p are byte-identical to v2-reads60. Baseline for the '
                    'small-model prize (research/plan-20261109/PLAN_2026-11-09.md section 5; owner, 9 Nov: "Approved."). '
                    'Questions: how fast is E4B per call on 4xL4, how does it fail, and what does it solve? '
                    'No run of this bundle exists.\n').encode()
            (d / 'SOURCE.md').write_bytes(head + tail)
        pack = ROOT / 'eval/packages' / f'{name}-{STAGED}'
        if not pack.exists():
            eu.package(d, pack)
        meta = json.loads((pack / 'package.json').read_text())
        files = {p.relative_to(d).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(d.rglob('*')) if p.is_file()}
        assert files == meta['members'], name
        out[name] = {'model': MODEL_E4B.decode().split()[1], 'max_tool_calls': calls,
                     'package': f'eval/packages/{pack.name}', 'archive_sha256': meta['archive_sha256']}
    (HERE / 'bundles.json').write_text(json.dumps(out, indent=1))
    return out


def stage():
    a, b = CELLS
    target = HERE / 'run'
    if LABEL in ps.staged_labels():
        raise SystemExit(f'{LABEL} is already staged')
    info = ps.stage(a, [b], str(target), tasks='swing20', canaries=True, label=LABEL)
    data = target / 'dataset'
    queue = json.loads((data / 'queue.json').read_text())
    config = queue['configs']['full54']
    assert config['model_handle'] == HANDLE_31B
    config['model_handle'] = HANDLE_E4B
    note = ('E4B small-model baseline (23 tasks: swing20 + canaries): e4b-v2r-c28 and e4b-v2r-c60, both v2-reads60 with the '
            'model changed to gemma-4-e4b-it-qat-w4a16-ct (and 60 calls in the second); no 31B arm. 2 arms concurrent per '
            'task, task_parallel=1. The Kaggle 4xL4 kernel overrides time_scale to 0.75 (calibrated for 31B). No promotion.')
    config['note'] = queue['purpose'] = note
    queue['execution_cap_minutes'], queue['hard_cap_minutes'] = RUN_CAP, HARD_CAP
    queue['cap_note'] = 'Staged 2026-11-11 for free Kaggle quota (owner, 9 Nov: "Approved." to the plan to 2 Dec). Cap lowered the same day from 185 to 160 min of session to run on the week\'s last 5.93 quota-h (owner, 11 Nov: "Yes, run E4B now"): a session killed by quota exhaustion saves nothing, while the cap cutoff keeps every finished row. 160 min of kernel time plus about 6 min of start and save is about 5.5 quota-h at 2.0 quota-h per 4xL4 session-hour. E4B speed on this bench is unmeasured; if every task ran to the scaled 6-minute time cap the session would take about 165 min, so the last task or two could be cut.'
    (data / 'queue.json').write_text(json.dumps(queue, indent=2))
    (data / 'bench_config.json').write_text(json.dumps(config, indent=2))
    members = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(data.iterdir())
               if p.is_file() and p.name not in ('members.json', 'dataset-metadata.json')}
    (data / 'members.json').write_text(json.dumps(members, indent=2))

    kernel = target / 'kernel'
    kernel.mkdir()
    lines = (REF / 'kernel/gemma_info23_v2_reads60_l4.py').read_bytes().split(b'\n')
    assert lines[0].startswith(b'"""Kaggle 4xL4 held-out bench, v2-reads60 (bounded reads) vs v2')
    tail_of_first_line = lines[0][lines[0].index(b': the staged queue on the scorer'):]
    lines[0] = (f'"""Kaggle 4xL4 held-out bench, E4B small-model baseline: {a} and {b} on the 23-task screen '
                '(swing20 + canaries; staged 2026-11-11), no 31B arm').encode() + tail_of_first_line
    old_handle = ('MODEL_HANDLE = ' + repr(HANDLE_31B)).encode()
    at = [i for i, line in enumerate(lines) if line == old_handle]
    assert len(at) == 1
    lines[at[0]] = ('MODEL_HANDLE = ' + repr(HANDLE_E4B)).encode()
    code = 'gemma_e4b_base_l4.py'
    (kernel / code).write_bytes(b'\n'.join(lines))
    compile((kernel / code).read_text(encoding='utf-8'), code, 'exec')
    meta = json.loads((REF / 'kernel/kernel-metadata.json').read_text())
    assert meta['model_sources'] == ['google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2']
    meta.update(id=KERNEL_ID, title=KERNEL_ID.split('/')[1], code_file=code,
                model_sources=['google/gemma-4/Other/gemma-4-e4b-it-qat-w4a16-ct/2'])
    (kernel / 'kernel-metadata.json').write_text(json.dumps(meta, indent=2))
    return {'cells': [a, b], 'label': info['label'], 'evidence_dataset': info['evidence_dataset'], 'kernel': KERNEL_ID,
            'tasks': info['tasks'], 'files': len(members)}


if __name__ == '__main__':
    print(json.dumps(build(), indent=1))
    print(json.dumps(stage()))
