"""Write a metadata-only collection design and cost calculation; never launches."""
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[2]
REVIEW = ROOT / 'eval/lora/recovery-review-20261012'
ROSTER = REVIEW / 'prospective-roster'
OUT = REVIEW / 'collection-plan-v2-20261013'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def calculate_budget(*, tasks, input_cap, output_cap, input_rate, output_rate,
                     gpu_rate, minutes_before_slots, minutes_per_slot,
                     teardown_minutes, verification_minutes_per_slot):
    """Account for paid waiting and separately deferred CPU verification."""
    counts = (tasks, input_cap, output_cap)
    if any(type(x) is not int or x <= 0 for x in counts):
        raise ValueError('Positive integer counts required')
    numbers = [Decimal(str(x)) for x in
               (input_rate, output_rate, gpu_rate, minutes_before_slots,
                minutes_per_slot, teardown_minutes, verification_minutes_per_slot)]
    if any(not x.is_finite() or x < 0 for x in numbers):
        raise ValueError('Finite nonnegative prices and durations required')
    in_rate, out_rate, gpu, startup, slot, teardown, verification = numbers
    teacher = tasks * (input_cap * in_rate + output_cap * out_rate)
    paid_minutes = startup + tasks * slot + teardown
    verification_minutes = tasks * verification
    return {
        'teacher_token_charges_usd': str(teacher),
        'paid_gpu_minutes_with_verification_deferred': str(paid_minutes),
        'gpu_units_with_verification_deferred': str(paid_minutes * gpu / 60),
        'cpu_verification_minutes_after_gpu_deletion': str(verification_minutes),
        'gpu_units_if_left_allocated_during_verification':
            str((paid_minutes + verification_minutes) * gpu / 60),
        'not_a_provider_billing_guarantee': True,
    }


def build_plan():
    bindings = {}

    def bind(path, expected=None):
        path = path.resolve()
        relative = path.relative_to(ROOT).as_posix()
        actual = sha(path)
        if expected is not None and expected != actual:
            raise ValueError('Changed historical input: ' + relative)
        bindings[relative] = actual
        return actual

    final_path = REVIEW / 'final-verifier-check-20261013.json'
    final = read(final_path)
    for relative, expected in final['source_hashes'].items():
        bind(ROOT / relative, expected)
    bind(final_path)
    index_path = ROSTER / 'initial-image-plans-20261012/index.json'
    index = read(index_path)
    for relative, expected in index['source_hashes'].items():
        bind(ROOT / relative, expected)
    bind(index_path)
    roster_path = ROSTER / 'roster.json'
    roster = read(roster_path)['selected']
    bind(roster_path)
    if len(roster) != 16 or set(Counter(x['repository'] for x in roster).values()) != {2}:
        raise ValueError('Frozen 16-task/eight-repository roster changed')
    ready = set(index['plan_hashes'])
    unresolved = {x['task_id'] for x in index['unresolved']}
    if ready & unresolved or ready | unresolved != {x['instance_id'] for x in roster}:
        raise ValueError('Readiness partition differs from the frozen roster')
    for task_id, expected in index['plan_hashes'].items():
        bind(index_path.parent / (task_id + '.json'), expected)

    quote_path = OUT / 'provider-catalog.json'
    quote = read(quote_path)
    bind(quote_path)
    if quote['inference_calls'] != 0:
        raise ValueError('Catalog evidence must be read-only')
    endpoint = next(x for x in quote['catalog']['endpoints']
                    if x['provider_name'] == 'DeepInfra' and x['tag'] == 'deepinfra/turbo')
    required = {'tools', 'tool_choice', 'max_tokens', 'temperature', 'top_p'}
    if not required <= set(endpoint['supported_parameters']):
        raise ValueError('Proposed teacher endpoint lacks required advertised parameters')
    cost = calculate_budget(tasks=16, input_cap=65536, output_cap=8192,
        input_rate=endpoint['pricing']['prompt'], output_rate=endpoint['pricing']['completion'],
        gpu_rate='6.8', minutes_before_slots=45, minutes_per_slot='12.5',
        teardown_minutes=10, verification_minutes_per_slot=5)

    bundle_path = REVIEW / 'actual-bundle-audit-20261013/receipt.json'
    bundle = read(bundle_path)
    bind(bundle_path)
    bundle_members = {p.relative_to(ROOT).as_posix(): bind(p)
                      for p in sorted((ROOT / 'submissions/bf-tools36').rglob('*'))
                      if p.is_file()}
    for relative in bundle_members:
        if bundle['source_hashes'].get(relative) != bundle_members[relative]:
            raise ValueError('Actual bundle differs from CPU audit')
    for path in (ROOT / 'AGENTS.md', ROOT / 'DEV_LOOP.md',
                 ROOT / 'PROMOTION_POLICY.md', ROOT / 'dev/kaggle-ai/dataset/api_proxy.py',
                 ROOT / 'dev/colab/gemma_heldout_bench.ipy',
                 ROOT / 'eval/handoff-20261012/v9-closeout-20261012.json',
                 ROOT / 'eval/handoff-20261012/owner-gpu-hold-20261012T212648.json',
                 Path(__file__)):
        bind(path)
    return {
        'at_utc': datetime.now(timezone.utc).isoformat(),
        'state': 'COLLECTION_DESIGN_V2_NOT_LAUNCH_AUTHORIZATION',
        'supersedes_design_only': 'research/LORA_COLLECTION_PROTOCOL_DRAFT_2026-10-12.txt',
        'historical_receipts_unchanged': True,
        'scheduled_tasks': 16, 'scheduled_repositories': 8,
        'initial_controls_ready': len(ready),
        'roster': [{'slot': n + 1, 'task_id': x['instance_id'], 'repository': x['repository'],
                    'initial_control_ready': x['instance_id'] in ready}
                   for n, x in enumerate(roster)],
        'unresolved_environments': sorted(unresolved),
        'roster_decision': 'Keep all 16 recorded. No replacement, shrink or control retry is authorized.',
        'target': {
            'proposed_engine': 'Self-hosted vLLM 0.19.1 on remote Colab A100; local WSL CPU Docker',
            'model': 'gemma-4-31b-it-qat-w4a16-ct',
            'bundle_members': bundle_members, 'declared_tools': bundle['actual_declared_tools'],
            'max_model_requests_initial_plus_continuation': 80,
            'max_counted_tools_including_teacher_action': 36,
            'active_seconds_initial_plus_correction_and_continuation': 480,
            'command_default_seconds': 240, 'independent_verification_seconds': 300,
            'temperature': 0.2, 'top_p': 0.95, 'max_output_tokens': 8192,
            'thinking_budget': 4096, 'include_thoughts': True,
            'tool_and_reasoning_parsers': 'gemma4',
            'versioned_collection_changes': ['physical-request evidence', 'return_token_ids=true',
                                           'no transport or model-plugin retries'],
            'continuation': 'One after a locally verified correction; original remaining budgets only.',
            'fidelity_label': 'Proposed scorer-version engine on different hardware, not scorer equivalence.',
            'unbound': ['remote transport and credentials', 'checkpoint/tokenizer/wheel/server identities',
                        'live token-ID agreement', 'private authenticated remote connection',
                        'host graph assets and absence manifest', 'live save/restore lifecycle'],
            'kaggle_proxy_not_admitted': [
                'Existing proxy drops sampling and vLLM-specific fields.',
                'Existing proxy retries upstream failures.',
                'Immutable model revision, returned token IDs and scorer parser are unverified.',
                'Historical availability is real; this is a fidelity decision, not a claim it is unavailable.',
            ],
        },
        'teacher': {
            'proposal_only': True, 'router': 'OpenRouter', 'model': quote['catalog']['id'],
            'advertised_model': quote['catalog']['name'], 'endpoint': endpoint['tag'],
            'provider': endpoint['provider_name'], 'quantization': endpoint['quantization'],
            'fallbacks': False, 'retries': 0, 'required_parameters': sorted(required),
            'max_calls': 16, 'max_seconds_per_call': 90,
            'max_input_tokens_teacher_tokenizer_including_wrapper_and_tools': 65536,
            'max_output_tokens': 8192, 'temperature': 0, 'top_p': 1,
            'target_render_cap': 16384,
            'supervision': 'Full causal prefix; only one corrective action labeled; thoughts and context masked.',
            'input': 'Captured agent-visible prefix and tool schemas only; no evaluator or reference material.',
            'input_cap_requires_implementation': True,
            'one_action_adapter_requires_implementation': True,
            'quality_verified': False, 'immutable_served_revision_verified': False,
            'credential_present_and_read_only_key_check_succeeded': True,
            'key_allowance_at_quote': quote['key_metadata'],
            'token_price_source': quote['endpoint_source'],
            'public_terms_review': {
                'qwen_license': 'https://huggingface.co/Qwen/Qwen3-Coder-480B-A35B-Instruct/blob/main/LICENSE',
                'router': 'https://openrouter.ai/terms',
                'provider': 'https://deepinfra.com/terms',
                'assessment': 'Open-weight Apache-2.0 candidate. No express customer output-training restriction found in reviewed provider text; account/model-specific terms still bind. This is not an affirmative provider permission letter.',
                'alternatives_not_assumed_permitted': {
                    'Gemini_API': 'https://ai.google.dev/gemini-api/terms',
                    'Anthropic_API': 'https://www.anthropic.com/legal/commercial-terms',
                    'Nebius_Token_Factory': 'https://docs.nebius.com/legal/token-factory',
                },
                'direct_DeepSeek_alternative': {
                    'terms': 'https://cdn.deepseek.com/policies/en-US/deepseek-terms-of-use.html',
                    'finding': 'Section4.2(3) expressly includes training other models, subject to terms.',
                    'not_selected': 'No direct key present in process/user environment; current price fetch unavailable.',
                },
            },
        },
        'budget_scenario': {
            'status': 'PROPOSED_LIMITS_NOT_ENFORCED_OR_AUTHORIZED',
            'arithmetic': cost, 'teacher_token_charge_cap_proposed_usd': '1.00',
            'teacher_fees_or_taxes_not_a_verified_invoice': True,
            'target_call_cap_all_slots': 1280,
            'new_paid_probe_calls': 0,
            'gpu_rate_units_per_hour': '6.8',
            'gpu_rate_status': 'Historical handoff estimate; refresh actual allocation rate before launch.',
            'startup_download_minutes': 30, 'live_fidelity_minutes': 15,
            'per_slot_active_minutes': 8, 'per_slot_teacher_wait_minutes': '1.5',
            'per_slot_checkpoint_restore_minutes': 2, 'per_slot_other_cleanup_minutes': 1,
            'shutdown_export_delete_minutes': 10,
            'independent_verification': 'After remote GPU deletion; sequential local CPU, 16x300s plus setup/cleanup.',
            'initial_image_preparation': 'Before paid GPU allocation; CPU only. Not authorized by this plan.',
            'timing_limits_are_design_caps_not_measured_completion_predictions': True,
            'historical_daily_budget_units': 33,
            'historical_same_day_usage_estimate_units': '22.8',
            'current_remaining_cloud_allowance': None,
            'cpu_cores': 1, 'sandbox_memory_bytes': 4294967296,
            'disk_free_bytes_observed': shutil.disk_usage(ROOT).free,
            'capsule_export_max_bytes_each': 8 * 2**30,
            'sixteen_capsules_plus_32GiB_reserve_bytes': 160 * 2**30,
            'storage_caveat': '160GiB excludes temporary archives and added Docker layers. Current disk does not prove full-cohort capacity. No deletion, lossy compression or quota increase authorized.',
        },
        'driver_design': [
            'Check every binding, exclusions, roster decision, hold, free disk, actual rate and remaining budget before any launch.',
            'Reserve each study/task attempt exclusively in a campaign ledger before a side effect; a crash consumes the attempt. Never infer permission to retry from an empty result directory.',
            'Prepare initial images before GPU allocation, without evaluator input. Bind artifacts and ordered preparation times; retain failures.',
            'Start exactly one admitted remote engine. Run synthetic token/wire/lifecycle fidelity checks within the fixed startup allowance; failure deletes the owned allocation and ends the study.',
            'Visit all 16 frozen slots once in order. Record unstarted or blocked slots; do not substitute another task.',
            'Run one base attempt; first eligible event only, with at least12 model calls and120 active seconds remaining. Capture the next physical request without sending.',
            'Validate capsule and both tokenizer limits before reserving/sending the single teacher request; reserve worst-case charge before sending. Unknown billing stays reserved and does not trigger a retry.',
            'Execute one teacher action in the restored environment; require a separate action witness. Continue only on verified local action using the original remaining budgets.',
            'Persist terminal patches/traces and ordinary no-intervention outcomes. Close all owned agent containers. Delete only the admitted remote allocation before the verifier phase.',
            'One fresh initial-image verification per nonempty eligible terminal patch, fixed300s, candidate/evaluator separation. Bind terminal episode identity as well as patch hashes.',
            'Report scheduled16, started/completed, repositories, recovery events, TierA local corrections, TierB final repairs, ordinary verified successes, all rejections and spend. Admit no training automatically.',
        ],
        'implementation_gaps': [
            'Campaign-level exclusive attempt ledger and integrated driver are not implemented.',
            'Teacher request, input counting, single-call cost reservation and response provenance adapter are not implemented.',
            'No-boundary ordinary-success path needs integrated evidence/verification coverage.',
            'Remote authenticated transport, bounded watchdog and verified allocation deletion are not implemented for this collector.',
            'Live Docker/state and target token fidelity are unproven; synthetic tests cannot clear these.',
            'Five unresolved environments, source/graph assets and storage capacity remain unresolved.',
        ],
        'next_cpu_work': 'Implement teacher request admission and campaign attempt ledger with synthetic transport/filesystem fixtures; prepare one bounded live-fidelity proposal before seeking an execution decision.',
        'collection_launchable': False, 'training_admission': False,
        'owner_gpu_hold': 'Active; local GPU unavailable until owner clearance.',
        'model_calls_this_plan': 0, 'paid_calls_this_plan': 0,
        'real_task_tests_this_plan': 0, 'task_body_files_opened': 0,
        'evaluator_input_files_opened': 0, 'containers_created': 0,
        'source_hashes': bindings,
    }


def main():
    destination = OUT / 'plan.json'
    if destination.exists():
        raise SystemExit('Preserve the existing plan; prepare a new revision.')
    plan = build_plan()
    with destination.open('x', encoding='utf-8') as handle:
        json.dump(plan, handle, indent=2, sort_keys=True)
        handle.write('\n')
    print(json.dumps({'state': plan['state'], 'ready': plan['initial_controls_ready'],
                      'scheduled': plan['scheduled_tasks'], 'bound_files': len(plan['source_hashes']),
                      'cost_scenario': plan['budget_scenario']['arithmetic'],
                      'collection_launchable': False,
                      'quip': 'The ledger balances; the expedition is not yet provisioned.'}))


if __name__ == '__main__':
    main()
