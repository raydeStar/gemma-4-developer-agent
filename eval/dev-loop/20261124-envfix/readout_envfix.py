"""Readout for the env-fix pair (24 Nov 2026, Claude Fable 5.2). CPU only, metadata and the candidate's own traces.

Applies the four lines fixed in README.md before the run:
  1 complete   23 of 23 episodes in each arm, no infrastructure rows
  2 call made  in at least 20 of 23 candidate episodes the first tool call is run_skill_script for envfix, and every
               such call returns ENVFIX_DONE or ENVFIX_SKIPPED
  3 no harm    candidate solved minus anchor solved >= -2
  4 time       candidate 23-task duration <= 1.05 x the anchor's in the same session
All four -> FIT FOR A HOSTED TRIAL (the upload stays a separate decision by the owner). Otherwise NOT FIT, with the
missed lines named. The pair numbers come from the screen readout already in force (readout_confirm.readout).

  python -I eval/dev-loop/20261124-envfix/readout_envfix.py <.../working/full54>   -> readout-envfix.json here
"""
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'eval/dev-loop/20261109-grid'))
import readout_confirm as rc  # noqa: E402

ANCHOR, NAME = 'v2-reads60', 'v2-reads60-envfix'
STATUS_RE = re.compile(r'ENVFIX_(DONE|SKIPPED|FAILED)')


def skill_stats(root, arm):
    rows = {}
    for path in sorted(Path(root).glob(f'groups/*/results/{arm}/traces/trace_*.json')):
        steps = json.loads(path.read_text(encoding='utf-8')).get('steps', [])
        calls = [(tc, st.get('observation')) for st in steps if st.get('source') == 'agent' for tc in (st.get('tool_calls') or [])]
        skill = [(tc, obs) for tc, obs in calls if tc.get('function_name') == 'run_skill_script']
        first = calls[0][0] if calls else {}
        args = first.get('arguments') or {}
        statuses = [m.group(0) if (m := STATUS_RE.search(json.dumps(obs))) else None for _, obs in skill]
        rows[path.stem[len('trace_'):]] = {
            'tool_calls': len(calls), 'first_call': first.get('function_name'),
            'first_is_envfix': first.get('function_name') == 'run_skill_script' and args.get('skill_name') == 'envfix'
                               and args.get('file_path') == 'scripts/envfix.py',
            'skill_calls': len(skill), 'statuses': statuses,
            'other_skill_tools': sorted({tc.get('function_name') for tc, _ in calls
                                         if tc.get('function_name') in ('list_skills', 'load_skill', 'load_skill_resource')})}
    return rows


def main(argv):
    root = Path(argv[0]).resolve()
    rc.HERE = HERE  # readout_friday's intermediate readout.json goes into this folder
    pair = rc.readout(ANCHOR, NAME, [root], 'envfix-pair')
    run = pair['runs'][0]
    solved = {arm: run['all'][arm] for arm in (ANCHOR, NAME)}
    duration = run['duration_seconds']
    cand, anchor = skill_stats(root, NAME), skill_stats(root, ANCHOR)
    first_ok = [t for t, r in cand.items() if r['first_is_envfix']]
    bad_status = [t for t, r in cand.items() if r['first_is_envfix'] and r['statuses'][:1] not in (['ENVFIX_DONE'], ['ENVFIX_SKIPPED'])]
    wins, losses = len(run['all']['wins']), len(run['all']['losses'])
    ratio = round(duration[NAME] / duration[ANCHOR], 4) if duration.get(ANCHOR) else None
    lines = {
        '1 complete: 23 of 23 episodes per arm, no infrastructure rows': (
            not run['missing_rows'] and not run['infrastructure_rows'] and len(cand) == 23 and len(anchor) == 23),
        '2 call made: first tool call is the envfix skill in at least 20 of 23 candidate episodes, each returning DONE or SKIPPED': (
            len(first_ok) >= 20 and not bad_status),
        '3 no harm: candidate minus anchor is -2 or better': wins - losses >= -2,
        '4 time: candidate duration at most 1.05 x the anchor': ratio is not None and ratio <= 1.05,
    }
    out = {
        'kind': 'envfix-pair', 'root': str(root.relative_to(ROOT)).replace('\\', '/'), 'anchor': ANCHOR, 'candidate': NAME,
        'solved': solved, 'wins': run['all']['wins'], 'losses': run['all']['losses'], 'net': wins - losses,
        'duration_seconds': duration, 'duration_ratio_vs_anchor': ratio,
        'missing_rows': run['missing_rows'], 'infrastructure_rows': run['infrastructure_rows'],
        'skill': {'candidate_episodes': len(cand), 'first_call_is_envfix': len(first_ok), 'bad_or_missing_status': bad_status,
                  'statuses': {s: sum(r['statuses'][:1] == [s] for r in cand.values()) for s in ('ENVFIX_DONE', 'ENVFIX_SKIPPED', 'ENVFIX_FAILED')},
                  'episodes_calling_it_more_than_once': [t for t, r in cand.items() if r['skill_calls'] > 1],
                  'episodes_using_list_or_load_skill': [t for t, r in cand.items() if r['other_skill_tools']],
                  'episodes_not_calling_it_first': {t: r['first_call'] for t, r in cand.items() if not r['first_is_envfix']},
                  'anchor_skill_calls': sum(r['skill_calls'] for r in anchor.values())},
        'lines': lines, 'verdict': 'FIT FOR A HOSTED TRIAL' if all(lines.values()) else 'NOT FIT',
        'missed': [k for k, v in lines.items() if not v],
        'note': 'This pair cannot show the claimed hosted gain; see README.md. The upload is a separate owner decision.',
        'screen_readout': {k: v for k, v in pair.items() if k != 'runs'},
        'per_episode': cand,
    }
    (HERE / 'readout-envfix.json').write_text(json.dumps(out, indent=1))
    print(json.dumps({k: out[k] for k in ('solved', 'net', 'duration_ratio_vs_anchor', 'skill', 'lines', 'verdict', 'missed')}, indent=1))


if __name__ == '__main__':
    main(sys.argv[1:])
