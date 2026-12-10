"""Freeze a separately versioned, declarative skill candidate for CPU tests."""
from cpu_guard import install
install()
from datetime import datetime, timezone
import inspect
import shutil
from common import OUT, ROOT, load, save, members, sha


INSTALLER = '''"""Install only the frozen read-only helper outside the repository."""
import os
from pathlib import Path

SOURCE = {source!r}

def main():
    workspace = Path(os.environ.get('PWD') or '/workspace').resolve()
    target = Path(os.environ.get('TMPDIR') or '/tmp').resolve()
    if target == workspace or target.is_relative_to(workspace):
        raise RuntimeError('Refusing to install within the repository')
    target.mkdir(parents=True, exist_ok=True)
    destination = target/'g4_source_refresh.py'
    if destination.is_symlink():
        raise RuntimeError('Refusing to replace a symlink')
    data = SOURCE.encode('utf-8')
    if destination.exists():
        if destination.read_bytes() != data:
            raise RuntimeError('Existing helper differs; refusing to overwrite it')
    else:
        with destination.open('xb') as handle:
            handle.write(data)
        destination.chmod(0o700)
    print("INSTALLED /tmp/g4_source_refresh.py. The source is fresh; no archaeological guesses.\\n"
          "Next: run_command with python3 /tmp/g4_source_refresh.py 'path.py::function' 'path.py:40:65'. Output <=4800 characters.")

if __name__ == '__main__':
    main()
'''


def main():
    from swegemma.harness import agent_runner
    from google.adk.apps import compaction
    prior = ROOT/'eval/dev-loop/20261022-1838-source-ranges'
    old = load(prior/'plan.json')
    assert members(OUT/'fixture') == old['fixture_members']
    baseline = ROOT/'submissions/ext-budgetaware-v2'
    assert members(baseline) == old['bundle_members']
    candidate = ROOT/'submissions/v2-source-refresh-20261022'
    shutil.copytree(baseline, candidate)
    skill = candidate/'skills/g4-source-refresh'
    (skill/'scripts').mkdir(parents=True)
    shutil.copyfile(OUT/'SKILL.template.md', skill/'SKILL.md')
    (skill/'scripts/install.py').write_text(INSTALLER.format(source=(OUT/'source_refresh.py').read_text()), encoding='utf-8')
    agent = candidate/'agent.yaml'
    text = agent.read_text()
    assert 'skills:' not in text
    agent.write_text(text.replace('generate_content_config:', 'skills:\n  - skills/g4-source-refresh\ngenerate_content_config:', 1))
    prompt = candidate/'prompts/system.md'
    with prompt.open('a', encoding='utf-8') as handle:
        handle.write('\n\n# SOURCE REFRESH AFTER CONTEXT LOSS\nIf compaction has removed the exact source you need to edit, or an exact replacement fails because your old text is stale, use the g4-source-refresh skill on already located files. Load the skill, install its helper once, then retrieve the relevant named functions or ranges in one command. Edit from that fresh source immediately. Do not refresh visible unchanged source. Count skill loading, installation and retrieval within your 28-call plan.\n')
    plan = {'created_utc': datetime.now(timezone.utc).isoformat(),
            'scope': 'CPU-only supported skill compilation and tool-path proof; no model activation claim',
            'candidate': str(candidate.relative_to(ROOT)), 'candidate_members': members(candidate),
            'bundle_members': members(baseline), 'fixture_members': old['fixture_members'],
            'script': old['script'], 'schedule': ['control', 'refresh'], 'compaction': old['compaction'],
            'limits': {**old['limits'], 'conservative_all_nonexempt_tools': 28},
            'limits_note': 'Count load_skill even if host does not; charge run_skill_script installation and retrieval. No limit extension.',
            'refresh_selectors': ['packets.py::pack', 'packets.py::unpack', 'packets.py::byte_count', 'channels.py::forward', 'channels.py::receive'],
            'scripted_summary': 'Remove advisory_scope from packets.pack, packets.unpack, packets.byte_count, channels.forward, channels.receive. Preserve behavior and advisory.diagnostic_ping. No edit yet. Verify tests/test_delivery.py.',
            'acceptance': ['Unmodified released compiler exposes the declared skill', 'Actual compaction removes target source in both arms',
                           'Refresh arm loads and installs skill, invokes normal run_command, obtains fresh exact source <=4800 chars',
                           'No custom App/plugin/callback/summarizer injection; independently graded repair passes all six tests',
                           'Conservative tool count <=28, physical scripted backend requests <=12, no retries'],
            'prototype_files': {p.name: sha(p) for p in OUT.glob('*.py')},
            'runtime_files': {inspect.getfile(m): sha(inspect.getfile(m)) for m in [agent_runner, compaction]},
            'prior_gpu_minutes_today': old['prior_gpu_minutes_today'], 'gpu_minutes_added': 0,
            'vertex_usd': 0, 'api_usd': 0, 'model_calls': 0, 'full_panel': 'PARK',
            'cpu_readiness_target_utc': '2026-10-23T02:30:00+00:00',
            'future_model_pair': 'Requires separate authorization; not launched by these scripts'}
    save(OUT/'plan.json', plan)
    print('Supported skill candidate frozen. No backstage hooks in the waistcoat.')


if __name__ == '__main__':
    main()
