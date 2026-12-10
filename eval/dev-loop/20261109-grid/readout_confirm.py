"""Readout for a grid confirmation run (11 Nov 2026, Claude Opus 5.5). CPU only, metadata only.

The rule is the 23-task screen rule already in force (eval/dev-loop/20261030-friday/readout_friday.py, screen_verdict;
owner, 29 Oct), applied unchanged with control = v2-reads60 (the anchor) and candidate = the cell:
  pair 1 alone: net <= -3 PARK (pair 2 does not run), otherwise CONTINUE to pair 2;
  pooled over two pairs: >= +3 ADVANCE, +1..+2 HOLD (a third pair only on the owner's word), <= 0 PARK;
  a positive label must hold with flagged tasks removed (owner, 27 Oct); an incomplete pair is INCONCLUSIVE.
The pooled duration ratio (cell / anchor) is reported beside it. Fixed 11 Nov, before any grid result.
ADVANCE means the cell may go on the daily upload slot from about 22 Nov on the owner's word, naming the archive.

  python -I eval/dev-loop/20261109-grid/readout_confirm.py <cell> <pair 1 root> [<pair 2 root>]
      -> readout-confirm-<cell>.json here
  python -I eval/dev-loop/20261109-grid/readout_confirm.py --selftest
      reproduces the finished info23-v2-reads60 readout (v2 vs v2-reads60, pooled +6, ADVANCE) through this wrapper
"""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'eval/dev-loop/20261030-friday'))
import readout_friday as F  # noqa: E402

ANCHOR = 'v2-reads60'
GRID = json.loads((ROOT / 'research/plan-20261109/grid.json').read_text())
SELFTEST_ROOTS = [ROOT / f'eval/dev-loop/20261030-friday/info23-v2-reads60-vs-v2/out-v{i}/kaggle-l4-ext-budgetaware-v2-vs-v2-reads60/working/full54'
                  for i in (1, 2)]


def readout(control, candidate, roots, kind):
    """Register the pair with readout_friday (8-minute time caps, the 23-task panel) and apply its screen rule."""
    F.ARMS[kind] = (control, candidate)
    F.CAPS.setdefault(control, 8)
    F.CAPS.setdefault(candidate, 8)
    F.OUT = HERE  # readout_friday's intermediate readout.json goes here, not into the 30 Oct folder
    results = [F.run_one(kind, str(r)) for r in roots]
    return {'kind': kind, 'control': control, 'candidate': candidate, 'runs': results, **F.screen_verdict(kind, results)}


def selftest():
    known = json.loads((ROOT / 'eval/dev-loop/20261030-friday/readout-info23-v2-reads60.json').read_text())
    got = readout('ext-budgetaware-v2', 'v2-reads60', SELFTEST_ROOTS, 'info23-selftest-v2-reads60')
    keys = ('attempts', 'complete', 'pooled_net', 'pooled_duration_ratio', 'verdict')
    same = {k: got[k] == known[k] for k in keys}
    one = readout('ext-budgetaware-v2', 'v2-reads60', SELFTEST_ROOTS[:1], 'info23-selftest-v2-reads60')
    checks = {f'two pairs reproduce the finished readout: {k}': v for k, v in same.items()}
    checks['pair 1 alone (net +2) reads CONTINUE: run pair 2'] = one['verdict'] == 'CONTINUE: run pair 2' and one['pooled_net'] == 2
    for name, good in checks.items():
        print(('PASS ' if good else 'FAIL ') + name)
    print(f"{sum(checks.values())}/{len(checks)} {'ALL PASS' if all(checks.values()) else 'SOME FAILED'}")
    (HERE / 'readout-confirm-check.json').write_text(json.dumps(checks, indent=1))
    (HERE / 'readout.json').unlink(missing_ok=True)
    return all(checks.values())


def main(argv):
    if argv == ['--selftest']:
        sys.exit(0 if selftest() else 1)
    cell, roots = argv[0], argv[1:]
    if cell not in GRID or not 1 <= len(roots) <= 2:
        raise SystemExit('usage: readout_confirm.py <grid cell> <pair 1 root> [<pair 2 root>]')
    out = readout(ANCHOR, cell, roots, f'info23-grid-{cell}')
    (HERE / 'readout.json').unlink(missing_ok=True)
    (HERE / f'readout-confirm-{cell}.json').write_text(json.dumps(out, indent=2))
    print(json.dumps({k: v for k, v in out.items() if k != 'runs'}, indent=2))


if __name__ == '__main__':
    main(sys.argv[1:])
