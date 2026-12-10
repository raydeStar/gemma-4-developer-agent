"""Build the operating-point grid for the 14 Nov week (owner, 9 Nov: "Approved."; Claude Fable 5.2). CPU only.

Sixteen bundles (fifteen built 9 Nov, one added 11 Nov), each v2-reads60 (v2 plus the one bounded-read line) with up to
three settings changed and nothing else:
  thinking_budget   0 (thinking off), 512, 1024, 2048, or v2's 4096
  include_thoughts  true (v2: earlier thoughts are re-sent every turn) or false (thoughts are not carried forward)
  max_tool_calls    28, 32, 44 or 60
Cells:
  v2r-t0-c{28,44,60}                        thinking off
  v2r-t{512,1024,2048}-c{28,44,60}          shorter thinking, thoughts carried
  v2r-nc-c{28,32,44}                        full thinking (4096), thoughts not carried ("nc")
  v2r-t2048-c32                             added 11 Nov: thinking 2048 with c32's cap (EXTERNAL_EVIDENCE_2026-11-10.md)
The prompt (which still says 28 calls, as in c32), tools, 8 minutes, 240 s, 80 turns, temperature and top_p are
byte-identical to v2-reads60. Full thinking with thoughts carried and more calls is left out: it is c32's class, already
past the hosted wall.

What the two thinking settings mean on the scorer (adk_submission 0.2.13, resolvers/generation.py, read in the WSL
harness venv 9 Nov): thinking_budget <= 0 sets enable_thinking false; a positive budget keeps thinking on whatever
include_thoughts says; include_thoughts false then only strips earlier thoughts from the session history and from
outgoing messages. The copy under official/src is older (budget >= 1 only; include_thoughts false = thinking off), and
the first build of this grid (commit e461c0b6) followed it: its three "v2r-toff" bundles were really 4096 with
thoughts not carried. They were never run or published and are replaced here.

Why: under the hosted limits v2 mostly fails by never editing (research/r11-v2-failure-taxonomy-20261018.md), about 75%
of its decode tokens are thinking, re-sent thoughts are 31% of context growth, and shorter thinking was only ever
tested with the call cap left at 28.

Files are edited at byte level (bundles are LF). Each bundle is packaged with dev/exploratory_upload.py package.

  python research/plan-20261109/build_grid.py   (from the workspace root) -> submissions/v2r-*, eval/packages/v2r-*-20261109,
                                                                              research/plan-20261109/grid.json
"""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'dev'))
import exploratory_upload as eu  # noqa: E402

BASE = ROOT / 'submissions/v2-reads60'
BUDGET, THOUGHTS, CAP = b'  thinking_budget: 4096', b'  include_thoughts: true', b'  max_tool_calls: 28'
CELLS = ([(f'v2r-t{t}-c{c}', t, True, c) for t in (0, 512, 1024, 2048) for c in (28, 44, 60)]
         + [(f'v2r-nc-c{c}', 4096, False, c) for c in (28, 32, 44)]    # (name, thinking_budget, carry thoughts, calls)
         + [('v2r-t2048-c32', 2048, True, 32)])
# Cells added after 9 Nov: the day built, and why. Earlier bundles are never rebuilt (see main), so their bytes stand.
ADDED = {'v2r-t2048-c32': ('2026-11-11', 'Added after outside evidence (research/plan-20261109/EXTERNAL_EVIDENCE_2026-11-10.md): '
                           'a 297-task public test of thinking 2048 ran 8% faster with solves level, so c32 with 2048 may pay '
                           'for its four extra calls. The owner was told of the revised run order on 10 Nov. ')}


def swap(data, old, new):
    assert data.count(old) == 1, old
    return data.replace(old, new, 1)


def cell_bytes(sampling, evalc, budget, carry, calls):
    s = sampling if budget == 4096 else swap(sampling, BUDGET, f'  thinking_budget: {budget}'.encode())
    s = s if carry else swap(s, THOUGHTS, b'  include_thoughts: false')
    e = evalc if calls == 28 else swap(evalc, CAP, f'  max_tool_calls: {calls}'.encode())
    return s, e


def main():
    sampling, evalc = (BASE / 'configs/sampling.yaml').read_bytes(), (BASE / 'eval_config.yaml').read_bytes()
    source = (BASE / 'SOURCE.md').read_bytes()
    tail = source[source.index(b'\n---\n'):]
    assert b'\r' not in sampling + evalc
    grid = {}
    for n, budget, carry, calls in CELLS:
        day, why = ADDED.get(n, ('2026-11-09', ''))
        out = ROOT / 'submissions' / n
        if not out.exists():
            (out / 'configs').mkdir(parents=True)
            (out / 'prompts').mkdir()
            (out / 'agent.yaml').write_bytes((BASE / 'agent.yaml').read_bytes())
            (out / 'prompts/system.md').write_bytes((BASE / 'prompts/system.md').read_bytes())
            s, e = cell_bytes(sampling, evalc, budget, carry, calls)
            (out / 'configs/sampling.yaml').write_bytes(s)
            (out / 'eval_config.yaml').write_bytes(e)
            think = ('thinking off (thinking_budget 0)' if budget == 0 else
                     f'thinking_budget {budget}' + ('' if carry else ' with include_thoughts false (thinking stays on; earlier '
                                                    'thoughts are not carried forward)'))
            head = (f'# {n} ({day}, Claude): operating-point grid\n\n'
                    f'v2-reads60 (v2 plus the one bounded-read HARD LIMITS line) with {think} and max_tool_calls {calls}. '
                    'Nothing else changed: prompt (still says 28 calls, as in v2-c32), tools, 8 minutes, 240 s, 80 turns, '
                    'temperature and top_p are byte-identical to v2-reads60. One cell of the thinking x calls grid '
                    '(research/plan-20261109/build_grid.py; owner, 9 Nov: "Approved."). Question: does spending less of the '
                    'clock on thinking or on re-sent thoughts, and more on calls, leave fewer episodes without an edit and '
                    f'solve more? {why}No run of this bundle exists.\n').encode()
            (out / 'SOURCE.md').write_bytes(head + tail)
        pack = ROOT / 'eval/packages' / f"{n}-{day.replace('-', '')}"
        if not pack.exists():
            eu.package(out, pack)
        meta = json.loads((pack / 'package.json').read_text())
        files = {p.relative_to(out).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.rglob('*')) if p.is_file()}
        assert files == meta['members'], n
        grid[n] = {'thinking_budget': budget, 'carry_thoughts': carry, 'max_tool_calls': calls,
                   'package': f'eval/packages/{pack.name}', 'archive_sha256': meta['archive_sha256']}
    (Path(__file__).resolve().parent / 'grid.json').write_text(json.dumps(grid, indent=1))
    print(json.dumps({k: v['archive_sha256'][:8] for k, v in grid.items()}, indent=1))


if __name__ == '__main__':
    main()
