"""Freeze CPU-only scope and inputs before executing the contract tests."""
from datetime import datetime, timezone
import importlib.metadata as md
import inspect
from pathlib import Path
from common import OUT, ROOT, load, save, members, sha


def main():
    from google.adk.apps import compaction, llm_event_summarizer
    from google.adk.flows.llm_flows import contents
    from swegemma.harness import agent_runner
    from swegemma.tools import workspace
    prior = ROOT/'eval/dev-loop/20261022-1625-actual-compaction'
    original = load(prior/'plan.json')
    assert members(OUT/'fixture') == original['fixture_members']
    assert members(ROOT/'submissions/ext-budgetaware-v2') == original['bundle_members']
    plan = {
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'scope': 'CPU-only infrastructure prototype; no model inference or promotion evidence',
        'mechanism': 'Carry bounded exact successful read_file observations through actual ADK compaction, independently of generated summary text.',
        'refutation': 'Absent/altered source after real compaction, stale carried source after mutation, cap violation, duplicate carry, cross-session leakage, or non-CPU execution.',
        'limit_chars': 8000, 'eligibility': 'Complete, untruncated Python read_file observations only; preserve tool-returned text, not original file bytes.',
        'invalidation': 'Clear all carried source before any tool except read_file/get_status/submit_patch; failed or partial reads supersede older observations.',
        'schedule': ['control', 'bounded'], 'script': original['script'],
        'compaction': {'compaction_interval': 5, 'overlap_size': 2, 'token_threshold': 14336, 'event_retention_size': 5},
        'limits': {'tool_calls': 28, 'minutes': 8, 'turns': 40, 'scripted_upstream_requests': 12, 'concurrency': 1, 'automatic_retries': 0},
        'acceptance': ['CPU safety contracts pass', 'Both fixture arms trigger actual compaction and lose original source tool messages',
                       'Same scripted responder: control lacks exact source and fails; bounded can derive exact edit from request and passes independent 6-test grader',
                       'Carried block stays <=8000 chars, appears once per request, preserves hashes, and drops stale entries immediately after mutation'],
        'resources': {'inference_calls': 0, 'owned_gpu_minutes': 0, 'api_usd': 0, 'vertex_usd': 0, 'full_panel': 'PARK'},
        'prior_gpu_minutes_today': 48.130048461755116,
        'bundle_members': original['bundle_members'], 'fixture_members': original['fixture_members'],
        'prototype_files': {p.name: sha(p) for p in OUT.glob('*.py')},
        'packages': {k: md.version(k) for k in ['swegemma', 'adk-submission', 'adk-eval-core', 'google-adk', 'litellm']},
        'runtime_files': {inspect.getfile(m): sha(inspect.getfile(m)) for m in [compaction, llm_event_summarizer, contents, agent_runner, workspace]},
        'limitations': ['Harness-only extension; competition bundle integration unproven', 'Scripted responder pass/fail is not model behavior',
                        'No extra source retrieval; no retained-source/no-compaction arm', 'Normal summary overhead remains; source overhead is capped in characters, not tokens'],
    }
    save(OUT/'plan.json', plan)
    print('CPU contract frozen. The GPU may keep its slippers on.')


if __name__ == '__main__':
    main()
