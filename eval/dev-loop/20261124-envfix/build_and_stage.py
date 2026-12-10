"""Build and stage v2-reads60-envfix (24 Nov 2026, Claude Fable 5.2). CPU only; publishes and pushes nothing.

Owner, 24 Nov, asked "Build and test the env-fix version of our agent?": "Yes, build it". The yes covered two small
stand-in files to download, one paired run on Kaggle, and no upload (research/public-scan-20261123/FINDINGS.md).

The bundle is v2-reads60 with only these changes (bytes otherwise identical):
  agent.yaml          two lines added: a `skills:` list naming skills/envfix
  prompts/system.md   one SETUP block added between HARD LIMITS and CALL PLAN: the first tool call runs the skill
  skills/envfix/      SKILL.md and scripts/envfix.py (new)
  SOURCE.md           new head; the v2 attribution tail is kept
Tools, 28 calls, 8 minutes, 240 s, 80 turns, sampling and thinking are byte-identical to v2-reads60.

The skill follows the public notebook jnliang/gemma4-envfix-020x3 (its hardened variant): one call, stdlib only,
writes stand-ins for `inline_snapshot` and `dirty_equals` into the interpreter's site-packages, prints one status
line and always exits 0. The two payloads are byte-identical copies of test_deps_standins/ in the Kaggle dataset
muhammedidris28/locbench-129 (Apache License 2.0), kept in research/external/20261124-locbench-standins/.
Two departures from the notebook's listing, both stricter: a library that already imports is left alone even when
the other is missing, and each file is written to a temporary name and renamed.

One run, both arms at once, on the 23-task screen panel (swing20 + the 3 canaries) on Kaggle 4xL4, staged exactly as
the grid confirmation pairs (cap 185 / 190 min). What this run can show: that the model makes the skill call, that
the script works in the real bench, and what one extra call costs in time and solves. What it cannot show: the
claimed gain. No panel repository imports either library, and grading on the scorer happens in a separate container.
In the bench the two arms share one Python environment, so after the first env-fix episode the stand-ins are
importable for both arms; with no panel test importing them this changes no outcome.

  python eval/dev-loop/20261124-envfix/build_and_stage.py   (from the workspace root; refuses to overwrite)
"""
import base64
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

ANCHOR, NAME = 'v2-reads60', 'v2-reads60-envfix'
BASE = ROOT / 'submissions' / ANCHOR
STANDINS = ROOT / 'research/external/20261124-locbench-standins'
STANDIN_SHA = {'inline_snapshot.py': 'fa54a248954e1abeb697eade32102c17c919f30564a9d481aa33c753b7dc21c7',
               'dirty_equals.py': 'c44e080e2e124b89d15297c28fb788f4c13fe4fb267ef9393dd224991aa69ff6'}
STAGED = '20261124'
LABEL = f'envfix-{NAME}-vs-{ANCHOR}-{STAGED}'
RUN_CAP, HARD_CAP = 185, 190
REF = ROOT / 'eval/dev-loop/20261030-friday/info23-v2-reads60-vs-v2'
KERNEL_ID = 'raydestar/gemma-envfix-reads60-l4'
KERNEL_CODE = 'gemma_envfix_reads60_l4.py'

SKILLS_LINES = b'skills:\n  - skills/envfix\n'
SETUP = (
    '# SETUP (your first tool call, once)\n'
    '- Your first tool call is `run_skill_script` with skill_name = envfix and file_path = scripts/envfix.py (plain '
    'values, nothing else). Do not call `list_skills` or `load_skill` first; everything you need is here. Never call '
    'it again.\n'
    '- Why: some test files import `inline_snapshot` or `dirty_equals`, which this sandbox does not ship, so those '
    'tests cannot even start. The script installs small local stand-ins so they can run. It is the one exception to '
    'the rule about not repairing the environment.\n'
    '- It prints ENVFIX_DONE, ENVFIX_SKIPPED or ENVFIX_FAILED. Whatever it prints, go straight on to the task. It '
    'counts as one of your 28 calls.\n'
    '\n').encode()
CALL_PLAN = b'# CALL PLAN\n'

SKILL_MD = '''---
name: envfix
description: Installs local stand-ins for two optional test libraries (inline_snapshot, dirty_equals) that this sandbox lacks, so test files that import them can run. One call, no arguments. A library that is already importable is left alone.
---

# envfix

Call once, as your first tool call: `run_skill_script` with `skill_name: envfix` and `file_path: scripts/envfix.py` (no args needed).

It prints one line with a status:
- `ENVFIX_DONE`: the stand-ins are installed and import.
- `ENVFIX_SKIPPED`: both libraries were already importable; nothing was written.
- `ENVFIX_FAILED`: nothing usable was installed. Carry on and ignore import errors for these two libraries as before.

In every case continue with the task at once. Never call it again.
'''

ENVFIX_HEAD = '''"""Install local stand-ins for two optional test libraries this sandbox lacks.

Call: run_skill_script with skill_name envfix and file_path scripts/envfix.py (no arguments).
Prints one JSON line whose status is ENVFIX_DONE, ENVFIX_SKIPPED or ENVFIX_FAILED, and always exits 0.
Writes at most two files (inline_snapshot.py, dirty_equals.py) into this interpreter's site-packages. A library
that already imports is left alone. Nothing is deleted and nothing is downloaded. Python 3.8-compatible, stdlib only.

The payloads are byte-identical copies of test_deps_standins/ in the Kaggle dataset muhammedidris28/locbench-129
(Apache License 2.0, http://www.apache.org/licenses/LICENSE-2.0). The skill follows the public notebook
jnliang/gemma4-envfix-020x3. See SOURCE.md.
"""
import base64
import hashlib
import importlib
import json
import os
import sysconfig

'''

ENVFIX_TAIL = '''

def importable(name):
    try:
        importlib.import_module(name)
        return True
    except Exception:
        return False


def main():
    missing = [name for name in sorted(PAYLOADS) if not importable(name[:-3])]
    if not missing:
        print(json.dumps({'status': 'ENVFIX_SKIPPED'}))
        return
    dest = sysconfig.get_paths()['purelib']
    installed, errors = [], []
    for name in missing:
        try:
            data = base64.b64decode(''.join(PAYLOADS[name]))
            if hashlib.sha256(data).hexdigest() != SHA256[name]:
                errors.append(name + ': sha256 mismatch')
                continue
            target = os.path.join(dest, name)
            part = target + '.part%d' % os.getpid()
            with open(part, 'wb') as handle:
                handle.write(data)
            os.replace(part, target)
            installed.append(name)
        except Exception as error:
            errors.append('%s: %s' % (name, error))
    importlib.invalidate_caches()
    verified = all(importable(name[:-3]) for name in sorted(PAYLOADS))
    status = 'ENVFIX_DONE' if verified and not errors else 'ENVFIX_FAILED'
    print(json.dumps({'status': status, 'installed': installed, 'verified': verified, 'errors': errors}))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:  # report, never crash: the episode goes on either way
        print(json.dumps({'status': 'ENVFIX_FAILED', 'errors': ['unexpected: %s' % error]}))
'''


def sha(b):
    return hashlib.sha256(b).hexdigest()


def swap(data, old, new):
    assert data.count(old) == 1, old
    return data.replace(old, new, 1)


def envfix_source():
    lines = ['PAYLOADS = {']
    for name in sorted(STANDIN_SHA):
        data = (STANDINS / name).read_bytes()
        assert sha(data) == STANDIN_SHA[name], name
        text = base64.b64encode(data).decode()
        lines.append(f'    {name!r}: (')
        lines.extend(f'        {text[i:i + 76]!r},' for i in range(0, len(text), 76))
        lines.append('    ),')
    lines.append('}')
    lines.append('SHA256 = {')
    lines.extend(f'    {name!r}: {STANDIN_SHA[name]!r},' for name in sorted(STANDIN_SHA))
    lines.append('}')
    return (ENVFIX_HEAD + '\n'.join(lines) + '\n' + ENVFIX_TAIL).encode()


def build():
    d = ROOT / 'submissions' / NAME
    if not d.exists():
        agent = (BASE / 'agent.yaml').read_bytes()
        marker = b'generate_content_config:'
        prompt = (BASE / 'prompts/system.md').read_bytes()
        source = (BASE / 'SOURCE.md').read_bytes()
        tail = source[source.index(b'\n---\n'):]
        for sub in ('configs', 'prompts', 'skills/envfix/scripts'):
            (d / sub).mkdir(parents=True)
        (d / 'agent.yaml').write_bytes(swap(agent, marker, SKILLS_LINES + marker))
        (d / 'prompts/system.md').write_bytes(swap(prompt, CALL_PLAN, SETUP + CALL_PLAN))
        (d / 'configs/sampling.yaml').write_bytes((BASE / 'configs/sampling.yaml').read_bytes())
        (d / 'eval_config.yaml').write_bytes((BASE / 'eval_config.yaml').read_bytes())
        (d / 'skills/envfix/SKILL.md').write_bytes(SKILL_MD.encode())
        (d / 'skills/envfix/scripts/envfix.py').write_bytes(envfix_source())
        head = (f'# {NAME} (2026-11-24, Claude): v2-reads60 plus a one-call env-fix skill\n\n'
                'v2-reads60 (v2 plus the one bounded-read HARD LIMITS line) with a skill, `envfix`, that the prompt tells '
                'the model to run as its first tool call. The skill writes stand-ins for the test libraries '
                '`inline_snapshot` and `dirty_equals` into site-packages when they are missing, prints one status line '
                'and exits 0. Changed against v2-reads60: two lines in agent.yaml (`skills:`), one SETUP block in the '
                'prompt, the two skill files, this head. Tools, 28 calls, 8 minutes, 240 s, 80 turns, sampling and '
                'thinking are byte-identical. Owner, 24 Nov: "Yes, build it" (build and one paired test; no upload).\n\n'
                'Why: research/public-scan-20261123/FINDINGS.md. One team reports 12, 12, 12 of 58 hosted with this skill '
                'on a sister setup against a family mean of 9.4. Its stated mechanism (unlocking tasks in grading) cannot '
                'hold: grading runs in a separate container that receives only the patch. What may hold: the agent can run '
                'test files it could not import before. Graded C+, a long shot.\n\n'
                'Credit: the skill design is from the public Kaggle notebook jnliang/gemma4-envfix-020x3 (Mr.Liang). The '
                'two stand-ins are byte-identical copies of `test_deps_standins/` in the Kaggle dataset '
                'muhammedidris28/locbench-129, Apache License 2.0 (http://www.apache.org/licenses/LICENSE-2.0), by '
                'muhammedidris28; raw copies and hashes in research/external/20261124-locbench-standins/. Their docstrings '
                'say "analysis only; not part of any submission": the author did not ship them in an agent. The license '
                'allows the reuse; whether to submit them is the owner\'s decision.\n').encode()
        (d / 'SOURCE.md').write_bytes(head + tail)
    pack = ROOT / 'eval/packages' / f'{NAME}-{STAGED}'
    if not pack.exists():
        eu.package(d, pack)
    meta = json.loads((pack / 'package.json').read_text())
    files = {p.relative_to(d).as_posix(): sha(p.read_bytes()) for p in sorted(d.rglob('*'))
             if p.is_file() and '__pycache__' not in p.parts}
    assert files == meta['members'], NAME
    out = {NAME: {'base': ANCHOR, 'package': f'eval/packages/{pack.name}', 'archive_sha256': meta['archive_sha256'],
                  'files': len(files)}}
    (HERE / 'bundles.json').write_text(json.dumps(out, indent=1))
    return out


def stage():
    target = HERE / 'run'
    if LABEL in ps.staged_labels():
        raise SystemExit(f'{LABEL} is already staged')
    info = ps.stage(ANCHOR, [NAME], str(target), tasks='swing20', canaries=True, label=LABEL)
    data = target / 'dataset'
    queue = json.loads((data / 'queue.json').read_text())
    config = queue['configs']['full54']
    note = (f'Env-fix pair (23 tasks: swing20 + canaries): {NAME} vs {ANCHOR}, the anchor; the candidate is {ANCHOR} plus a '
            'one-call skill that installs stand-ins for inline_snapshot and dirty_equals, run as the first tool call. '
            'One pair. Shows whether the model makes the call, whether the script works in the bench, and the cost of '
            'one extra call; it cannot show the claimed hosted gain. 2 arms concurrent per task, task_parallel=1. '
            'The Kaggle 4xL4 kernel overrides time_scale to 0.75. No promotion.')
    config['note'] = queue['purpose'] = note
    queue['execution_cap_minutes'], queue['hard_cap_minutes'] = RUN_CAP, HARD_CAP
    queue['cap_note'] = (f'Staged 2026-11-24 for free Kaggle quota (owner, 24 Nov: "Yes, build it"): cap {RUN_CAP} min of '
                         'session (about 2.0 quota-h per 4xL4 session-hour), as for the grid runs.')
    (data / 'queue.json').write_text(json.dumps(queue, indent=2))
    (data / 'bench_config.json').write_text(json.dumps(config, indent=2))
    members = {p.name: sha(p.read_bytes()) for p in sorted(data.iterdir())
               if p.is_file() and p.name not in ('members.json', 'dataset-metadata.json')}
    (data / 'members.json').write_text(json.dumps(members, indent=2))

    kernel = target / 'kernel'
    kernel.mkdir()
    lines = (REF / 'kernel/gemma_info23_v2_reads60_l4.py').read_bytes().split(b'\n')
    assert lines[0].startswith(b'"""Kaggle 4xL4 held-out bench, v2-reads60 (bounded reads) vs v2')
    tail_of_first_line = lines[0][lines[0].index(b': the staged queue on the scorer'):]
    lines[0] = (f'"""Kaggle 4xL4 held-out bench, env-fix pair: {NAME} vs {ANCHOR} on the 23-task screen '
                '(swing20 + canaries; staged 2026-11-24)').encode() + tail_of_first_line
    (kernel / KERNEL_CODE).write_bytes(b'\n'.join(lines))
    compile((kernel / KERNEL_CODE).read_text(encoding='utf-8'), KERNEL_CODE, 'exec')
    meta = json.loads((REF / 'kernel/kernel-metadata.json').read_text())
    meta.update(id=KERNEL_ID, title=KERNEL_ID.split('/')[1], code_file=KERNEL_CODE)
    (kernel / 'kernel-metadata.json').write_text(json.dumps(meta, indent=2))
    return {'arms': [ANCHOR, NAME], 'label': info['label'], 'evidence_dataset': info['evidence_dataset'],
            'kernel': KERNEL_ID, 'tasks': info['tasks'], 'files': len(members)}


if __name__ == '__main__':
    print(json.dumps(build(), indent=1))
    print(json.dumps(stage()))
