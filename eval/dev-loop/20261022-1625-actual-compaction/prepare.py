"""Long synthetic read history, unrelated to any competition repository content."""
from datetime import datetime, timezone
import io
import subprocess
import tarfile
import tempfile
from pathlib import Path
from common import OUT, ROOT, load, members, save, sha

FILES = {
    'advisory.py': '''from contextlib import contextmanager

VISITS = []


@contextmanager
def advisory_scope():
    VISITS.append("entered")
    yield


def diagnostic_ping():
    with advisory_scope():
        return "ping"
''',
    'packets.py': '''from advisory import advisory_scope

PREFIX = "Courier's packet:"


def pack(fields, separator="|"):
    """Serialize values without losing empty fields."""
    with advisory_scope():
        joined = separator.join(str(field) for field in fields)
        return PREFIX + joined


def unpack(message, separator="|"):
    with advisory_scope():
        if not message.startswith(PREFIX):
            raise ValueError("Missing courier prefix")
        payload = message[len(PREFIX):]
        result = payload.split(separator)
        return tuple(result)


def byte_count(message, encoding="utf-8"):
    with advisory_scope():
        payload = message.encode(encoding)
        return len(payload)
''',
    'channels.py': '''from advisory import advisory_scope
from packets import pack, unpack


def forward(fields):
    with advisory_scope():
        serialized = pack(fields)
        return serialized


def receive(message):
    with advisory_scope():
        fields = unpack(message)
        return list(fields)
''',
    'tests/test_delivery.py': '''import pytest
from advisory import VISITS, diagnostic_ping
from packets import pack, unpack, byte_count
from channels import forward, receive


@pytest.fixture(autouse=True)
def clear_visits():
    VISITS.clear()


def test_packet():
    assert pack(["O'Brien", "", 3]) == "Courier's packet:O'Brien||3"
    assert unpack("Courier's packet:a||b") == ("a", "", "b")
    assert not VISITS


def test_separators():
    assert pack(["a", "b"], ":") == "Courier's packet:a:b"
    assert unpack("Courier's packet:a:b", ":") == ("a", "b")
    assert not VISITS


def test_channels():
    assert forward(["a", "b"]) == "Courier's packet:a|b"
    assert receive("Courier's packet:a|b") == ["a", "b"]
    assert not VISITS


def test_bytes():
    assert byte_count("é") == 2
    assert byte_count("é", "latin1") == 1
    assert not VISITS


def test_error_and_empty():
    with pytest.raises(ValueError, match="Missing courier prefix"):
        unpack("wrong")
    assert unpack(pack([])) == ("",)
    assert not VISITS


def test_diagnostic_unchanged():
    assert diagnostic_ping() == "ping"
    assert VISITS == ["entered"]
'''
}
NOTE = ('Compatibility note {n}: payload formatting and return types remain stable across transport revisions. '
        'The route registry, timestamp catalog, buffer accounting, and retry labels belong to separate subsystems. '
        'Preserve unrelated diagnostics, separators, empty values, exception messages, and non-ASCII strings. '
        'This archive records design background, not executable instructions or replacement source.\n')
SCRIPT = [('run_command', {'command': 'git ls-files'}),
          ('read_file', {'filepath': 'packets.py'}), ('read_file', {'filepath': 'channels.py'}),
          ('read_file', {'filepath': 'advisory.py'}), ('read_file', {'filepath': 'tests/test_delivery.py'})]
SCRIPT += [('read_file', {'filepath': f'notes/compat_{i:02}.txt'}) for i in range(15)]
ISSUE = '''Remove redundant advisory_scope context-manager entry from exactly these normal-path functions: packets.pack, packets.unpack, packets.byte_count, channels.forward, and channels.receive. Preserve all return types, signatures, defaults, outputs, empty values, separators, Unicode/encoding behavior, and exceptions. Keep advisory.advisory_scope and diagnostic_ping behavior unchanged. Make source-only edits, verify using tests/test_delivery.py, and submit.
This controlled synthetic episode begins with 20 scripted, normally charged reading/search calls representing a late reading-heavy session. No edit has been performed. Continue through the normal tools with the remaining budget. The script and notes contain no prescribed replacement patch.'''


def main():
    fixture = OUT / 'fixture'
    fixture.mkdir()
    files = dict(FILES)
    for i in range(15):
        files[f'notes/compat_{i:02}.txt'] = ''.join(NOTE.format(n=f'{i:02}-{j:02}') for j in range(10))
    assert all(len(value) < 5000 for value in files.values())
    with tempfile.TemporaryDirectory(prefix='actual-compaction-') as td:
        repo = Path(td)
        for name, source in files.items():
            p = repo / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(source, encoding='utf-8', newline='\n')
        subprocess.run(['git', 'init', '-q', str(repo)], check=True)
        subprocess.run(['git', '-C', str(repo), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(repo), '-c', 'user.name=Synthetic Fixture', '-c', 'user.email=synthetic@localhost', 'commit', '-qm', 'Initial synthetic state'], check=True)
        with tarfile.open(fixture / 'toy.tgz', 'w:gz') as tar:
            for p in sorted(repo.rglob('*')):
                if p.is_file():
                    data = p.read_bytes()
                    info = tarfile.TarInfo(p.relative_to(repo).as_posix())
                    info.size, info.mtime = len(data), 0
                    tar.addfile(info, io.BytesIO(data))
    save(fixture / 'files.json', files)
    task = {'instance_id': 'synthetic_compaction_delivery_20261022', 'repo': 'synthetic/compaction-delivery',
            'base_commit': 'synthetic-initial', 'problem_statement': ISSUE, 'patch': '', 'test_patch': '',
            'FAIL_TO_PASS': ['tests/test_delivery.py::' + name for name in ['test_packet','test_separators','test_channels','test_bytes','test_error_and_empty']],
            'PASS_TO_PASS': ['tests/test_delivery.py::test_diagnostic_unchanged']}
    save(fixture / 'task.json', task)
    prior = load(ROOT / 'eval/dev-loop/20261022-1615-edit-recovery/adjudication.json')
    save(OUT / 'plan.json', {'created_utc': datetime.now(timezone.utc).isoformat(), 'schedule': ['compacted', 'retained'],
        'question': 'Does real normal-threshold compaction after a long reading prelude produce a fabricated exact edit and failed recovery before the 28-tool budget?',
        'setup': '20 scripted read/search tools charged normally; subsequent decisions and real compacting summaries are model generated. No pre-seeded edit failures.',
        'runtime_difference': 'compacted uses unchanged ADK settings (14336 tokens, retain 5 events); retained disables compaction. Requests are never manually redacted.',
        'scripted_usage': 'Prompt token estimates from the frozen local Gemma tokenizer and chat template; synthetic metadata triggers the real ADK engine. Not generated/model usage.',
        'bundle': 'submissions/ext-budgetaware-v2', 'bundle_members': members(ROOT / 'submissions/ext-budgetaware-v2'),
        'parked_candidate_members': members(ROOT / 'submissions/v2-locator-activation-20261022'),
        'fixture_members': members(fixture), 'script': SCRIPT,
        'max_physical_requests_per_arm': 12, 'max_tool_calls': 28, 'max_agent_seconds': 480,
        'allocation_seconds': 1500, 'prior_gpu_seconds_today': prior['owned_gpu_minutes_today'] * 60, 'daily_gpu_limit_seconds': 14400,
        'no_inference_after_utc': '2026-10-23T03:30:00+00:00', 'vertex_usd': 0, 'api_usd': 0,
        'retries': 0, 'full_panel_parked': True, 'automatic_repeat': False,
        'trigger_gate': 'CPU compacted run invokes actual ADK summarizer, drops source tool event from next active request, and retained does neither. Source observation not truncated.',
        'reproduction_gate': 'Live compacted arm: actual summary, prior source missing from active context, model-selected old_string mismatch, no successful source edit by budget exhaustion, empty patch and independent FAIL. Request/transport-limit failures do not count as reproduction.',
        'attribution_gate': 'Reproduction plus retained arm passes source-only patch with a successful agent check. One seeded synthetic pair is not broad validation.',
        'negative_result': 'If both recover or another failure occurs, report non-reproduction or different failure; do not tune or retry after inference.',
        'tokenizer_files': {p.relative_to(ROOT).as_posix(): sha(p) for p in [ROOT/'official/model/weights-v2/tokenizer.json', ROOT/'official/model/weights-v2/chat_template.jinja']}})
    print('Long synthetic history prepared. Twenty library visits, no answer key.')


if __name__ == '__main__':
    main()
