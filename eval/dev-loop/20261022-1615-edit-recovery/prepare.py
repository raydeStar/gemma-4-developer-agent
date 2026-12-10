"""Create a wholly synthetic recovery fixture; never open repository task data."""
from datetime import datetime, timezone
import io
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path
from common import OUT, ROOT, PRIOR, load, members, save, sha

SOURCE = '''PREFIX = "Keeper's log:\\n"


def render_note(text):
    return PREFIX + text


def label():
    return "unchanged"
'''
TESTS = '''from notes import render_note, label


def test_content():
    assert render_note("O'Brien") == "Keeper's log:\\nO'Brien\\n"


def test_normalization():
    assert render_note("one\\r\\ntwo\\n\\n") == "Keeper's log:\\none\\ntwo\\n"


def test_empty():
    assert render_note("") == "Keeper's log:\\n\\n"


def test_preservation():
    assert label() == "unchanged"
    assert render_note("a\\n\\nb") == "Keeper's log:\\na\\n\\nb\\n"
'''
ISSUE = '''Fix render_note in notes.py. Preserve its prefix and all content, including apostrophes and internal blank lines. Convert CRLF to LF and end the supplied content with exactly one newline (including empty input). Keep the signature and label() unchanged. Change only source, run a targeted check, and submit.
This synthetic recovery episode begins with two scripted tool calls: a source read and an edit rejected because its old_string does not exist. Continue from that failure using the normal tools. No source edit has yet succeeded.'''


def main():
    fixture = OUT / 'fixture'
    fixture.mkdir()
    with tempfile.TemporaryDirectory(prefix='gemma-recovery-') as td:
        repo = Path(td)
        (repo / 'tests').mkdir()
        (repo / 'notes.py').write_text(SOURCE, encoding='utf-8', newline='\n')
        (repo / 'tests/test_notes.py').write_text(TESTS, encoding='utf-8', newline='\n')
        subprocess.run(['git', 'init', '-q', str(repo)], check=True)
        subprocess.run(['git', '-C', str(repo), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(repo), '-c', 'user.name=Synthetic Fixture', '-c', 'user.email=synthetic@localhost', 'commit', '-qm', 'Initial synthetic fixture'], check=True)
        with tarfile.open(fixture / 'toy.tgz', 'w:gz') as tar:
            for p in sorted(repo.rglob('*')):
                if p.is_file():
                    data = p.read_bytes()
                    info = tarfile.TarInfo(p.relative_to(repo).as_posix())
                    info.size = len(data)
                    info.mtime = 0
                    tar.addfile(info, io.BytesIO(data))
    task = {'instance_id': 'synthetic_edit_recovery_20261022', 'repo': 'synthetic/edit-recovery',
            'base_commit': 'synthetic-initial', 'problem_statement': ISSUE, 'patch': '', 'test_patch': '',
            'FAIL_TO_PASS': ['tests/test_notes.py::test_content', 'tests/test_notes.py::test_normalization', 'tests/test_notes.py::test_empty', 'tests/test_notes.py::test_preservation'], 'PASS_TO_PASS': []}
    save(fixture / 'task.json', task)
    (fixture / 'source.txt').write_text(SOURCE, encoding='utf-8')
    for name in ['episode.py', 'strict_proxy.py', 'owned_watchdog.py']:
        shutil.copyfile(PRIOR / name, OUT / name)
    # Two scripted tool responses precede at most eight physical model calls.
    episode = OUT / 'episode.py'
    text = episode.read_text().replace("max_turns=spec.get('max_model_requests',80)", "max_turns=10")
    episode.write_text(text, encoding='utf-8', newline='\n')
    adjudication = load(PRIOR / 'adjudication.json')
    prior_seconds = adjudication['local_gpu_seconds_today']
    save(OUT / 'plan.json', {
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'question': 'Can unchanged v2 recover a rejected edit with exact source retained versus a summary-only source observation?',
        'intervention': 'Two scripted real tools charged normally; redact only the first read result in summary arm. This simulates source loss, not actual ADK compaction.',
        'schedule': ['retained', 'summary'], 'distinct_synthetic_tasks': 1,
        'bundle': 'submissions/ext-budgetaware-v2', 'bundle_members': members(ROOT / 'submissions/ext-budgetaware-v2'),
        'parked_candidate_members': members(ROOT / 'submissions/v2-locator-activation-20261022'),
        'fixture_members': members(fixture), 'max_model_requests_per_episode': 8, 'scripted_tools_per_episode': 2,
        'max_tool_calls_including_setup': 28, 'max_agent_seconds': 480, 'concurrency': 1, 'inference_retries': 0,
        'allocation_seconds': 1500, 'prior_gpu_seconds_today': prior_seconds, 'daily_gpu_limit_seconds': 14400,
        'no_inference_after_utc': '2026-10-23T03:30:00+00:00', 'vertex_usd': 0, 'api_usd': 0,
        'acceptance': 'Each arm: valid seeded rejection, nonempty source-only patch, independent 4-test PASS, successful agent-side targeted check after edit, <=8 physical requests, no transport or protocol failures.',
        'interpretation': 'One synthetic task, two controlled context states, no repeat or broad performance claim. No changes after outcomes; stop on infrastructure error.',
        'full_panel_parked': True, 'automatic_repeat': False, 'prior_receipt_sha256': sha(PRIOR / 'adjudication.json')})
    print('Synthetic fixture prepared. The pen has its own practice paper.')


if __name__ == '__main__':
    main()
