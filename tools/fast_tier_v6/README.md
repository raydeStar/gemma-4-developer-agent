# Prospective Tier 1 v6: candidate-owned episode budgets

This separately versioned copy preserves v5, its running experiment, and all historical records. No batch, inference, grader, container, or submission ran to verify this change. v6 needs a newly reviewed, source-frozen preparation plan and separate execution authorization; a prior v5 plan cannot admit v6.

`worker.configuration()` reads all four fields directly from the selected candidate's root `eval_config.yaml`: `timeout_seconds`, `max_tool_calls`, `max_time_minutes`, and `max_turns`. A directory or ZIP is accepted. There are no per-episode budget fields in `config.json`, no implicit replay budget branch, and no post-construction turn overrides. Explicit nulls remain null in the real `EvalConfig` budget/harness objects instead of reverting to dataclass defaults.

The CPU reader rejects missing fields, duplicate YAML keys, unsafe YAML tags, booleans, nonfinite or invalid numeric values, and oversized configurations. Count/timeout fields require integers; time accepts finite positive numbers. Tool count zero and explicit nulls are accepted. These are local fail-closed input checks, not verified hosted range limits. Additional unknown config fields are rejected rather than silently ignored. Archived bundles are safely materialized before compilation; escaping paths, duplicate members and symlinks are rejected.

Every actual episode receipt records effective budgets and the configuration member hash. Freezes include both B00 members, probe members and candidate files. The outer bridge/batch deadline remains an independent execution safeguard, including setup and grader allowance; it never substitutes an agent-session budget. Ordinary candidate time/tool exhaustion retains its gradeable patch and graded outcome; it is no longer relabeled as the old one-hour safety cap.

`PROBE-tier0` is a separately named bundle used only with explicit `PROBE` role. PROBE role on B00, or ordinary role on a named PROBE bundle, fails closed. Its agent/config bytes presently match B00; any different probe budget must be a new explicit probe configuration. Raw engine capacity requests are explicitly labeled ENGINE_CAPACITY_PROBE, record the named probe bundle identity, and state that they execute no agent instruction/tools or episode budget. No historical C01/C02 responses are copied/read by the v6 Tier 0 path. Tier 0 now runs the requested synthetic budget-contract tests instead of the historical model/recovery replay panel.

The new `B00/agent.yaml` and `B00/eval_config.yaml` are exact opaque-byte copies from the original archive, whose SHA-256 was verified before copying:

- Original archive: `85cde36a9e8f5f7d11f71e91c1bec09f43860621895893682754608c6710145d`
- Agent member: `2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765`
- Evaluation member: `65d90911a3889edcbbd5080389a4387fb5ca8be555402d3b567540e13fc98c2c`

The retained limits are 60-second commands, 60 tools, four minutes and 40 turns. B00's six tools and sampling member remain unchanged.

CPU verification:

```powershell
.\.venv-kaggle\Scripts\python.exe -B -m unittest discover -s tools\fast_tier_v6 -p 'test_*.py' -v
```

24 synthetic unit tests passed, including eight budget-contract tests. The tests execute the production `configuration()` function and instantiate `EvalConfig` from the actual retained local swegemma wheel. Only annotation types and unrelated optional app/cache classes are substituted to avoid importing serving/dispatch libraries. Non-default directory/ZIP values, null preservation, explicit PROBE separation and fail-closed malformed configurations are covered. No production episode, ADK model dispatch, compiler or hosted verifier was exercised. This does not establish local/hosted runtime parity or candidate correctness.

## Follow-up budget audit, 2026-10-07

Configuration now checks all four effective and declared episode values against the selected bundle, including their types. The same check runs immediately before agent dispatch. Construction-time substitutions and later budget/harness overrides fail with `EPISODE_BUDGET_MISMATCH`; no mismatch is repaired by silently changing the bundle or runner. Two new tests exercise each of the four mismatched limits. The dated follow-up receipts live in `runs/repair-screen-audit-20261007T1604`; the original verification receipt remains historical.

Missing budget fields fail closed. Explicit YAML nulls are preserved as nulls, but null does not establish unlimited execution: the retained `swegemma` agent runner uses 300 seconds when command timeout is null and 500 turns when the turn allowance is null. The exact B00/probe bundles use concrete values (60 seconds, 60 tools, four minutes, 40 turns), so these fallbacks are not used for them. Hosted enforcement and range bounds remain unverified. This audit launches no agent episode and certifies no repair candidate.
