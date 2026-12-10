"""CPU check for the follow-up bundles v2-c32-lean and v2-c32p (same fake-model harness check as cpu_check.py).

Checks: only the intended files differ from v2; LF endings; parser-safe; 32 calls execute, refusal from 33, warning
from 22. The lean stop-line's effect on a real model is not testable with a fake that ignores prompts.
"""
import json
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cpu_check as cc  # noqa: E402


def main():
    base = cc.ROOT / 'submissions/ext-budgetaware-v2'
    work = HERE / time.strftime('cpu-check-followups-%Y%m%dT%H%M%S')
    work.mkdir()
    cc.m2_driver.OUT = work
    report = {}
    for name in ('v2-c32-lean', 'v2-c32p'):
        cand = cc.ROOT / 'submissions' / name
        same = {f: cc.sha(base / f) == cc.sha(cand / f) for f in ['agent.yaml', 'configs/sampling.yaml']}
        prompt = (cand / 'prompts/system.md').read_bytes()
        fake = cc.Fake()
        row = cc.m2_driver.episode(name, 'synthetic', str(cand), 'click_2397', fake.url, 'k', time.time() + 900)
        fake.server.shutdown()
        table = cc.call_table(work / name / 'episode/trace.json')
        parser = subprocess.run([sys.executable, str(cc.ROOT / 'dev/check_parser_safety.py'), str(cand)],
                                capture_output=True, text=True).stdout.strip()
        checks = {
            'agent.yaml and sampling byte-identical to v2': all(same.values()),
            'prompt has LF endings only': b'\r' not in prompt,
            'parser-safe': 'parser-safe' in parser,
            'executes 32, refuses from 33': (sum(r['executed'] for r in table) == 32 and cc.first(table, 'refused') == 33),
            'budget_warning from call 22': cc.first(table, 'warning') == 22,
        }
        report[name] = {'state': row['state'], 'checks': checks}
        for k, v in checks.items():
            print(('PASS ' if v else 'FAIL ') + f'{name}: {k}', flush=True)
    (work / 'cpu-check.json').write_text(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
