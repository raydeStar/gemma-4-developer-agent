# `AgentTool` CPU contract report

## Verdict

**NOT SAFE ENOUGH FOR A COMPETITION CANDIDATE under the current harness.**

The exact installed `google-adk==1.36.1` and
`adk-submission==0.2.11` path passed normal state/return behavior but failed all
six resource, termination, cleanup, and compaction safety gates.

## Evidence identities

- Frozen plan:
  `AGENTTOOL_CPU_PLAN_2026-09-26.md`.
- Corrected diagnostic source SHA256:
  `1eaa86fad3be13026b7fae28697b2cbf42f2e080928bac64dd08c4bdafeaf0a4`.
- Authoritative revision-2 receipt:
  `runs/agent-tool-cpu-contract-r2-20260926.json`, SHA256
  `5757d957369d4083caf000a6cb12e35d1765a15523449d528530e6b73c1f4249`.
- Preserved revision-1 receipt:
  `runs/agent-tool-cpu-contract-20260926.json`, SHA256
  `8dc7955a44014745f24cc43487f8d9b92cffa23731d0590d145bb20d49fa59fb`.
  Its recording observer sat behind a short-circuiting display plugin; the
  revision-2 correction changes observer ordering only.

No network, neural inference, GPU, repository task, sandbox container, or
reference patch was used.

## Results

| Contract | Result |
| --- | --- |
| Ordinary state copied, `_adk` state filtered | Pass |
| Child state delta propagated | Pass |
| `skip_summarization` set | Pass |
| Parent 3-turn limit stops child | **Fail: child completed 5 LLM turns** |
| Tool budget error stops child | **Fail: two `BudgetExceeded` responses, then child continued** |
| Tool exception closes child runner | **Fail: exception propagated; plugin close count 0** |
| Child-agent exception closes child runner | **Fail: exception propagated; plugin close count 0** |
| Normal child cleanup preserves parent plugin lifecycle | **Fail: inherited parent plugin object was closed** |
| Parent compaction bounds large child output | **Fail: all 200,000 characters returned; zero compaction events** |

The installed implementation creates a child `Runner` but does not pass the
parent `RunConfig`. The inherited SWE-gemma event plugin still counts child LLM
events, so accounting is shared, but enforcement is delayed until the child
returns. Budget-gated repository tools start returning errors once the shared
turn counter is exhausted; those errors do not terminate the child loop.

Cleanup is also asymmetric. `runner.close()` is called on the normal path and
therefore closes the child plugin manager, which holds the same inherited
plugin objects as the parent. The call is not protected by `finally`, so tool or
agent exceptions skip it entirely. The current display and retry plugins have
little close-time state, but the lifecycle behavior is unsafe as a general
contract.

Finally, the child runner is created directly without the parent's application
compaction configuration. `skip_summarization` only changes the outer tool
response handling; it does not bound or compact the child result.

## Decision

Do not add the official analyzer `AgentTool` to B00 or a future candidate under
the present harness. A viable path requires an upstream/officially shippable
contract that propagates remaining `RunConfig`, terminates on shared-budget
exhaustion, closes in `finally` without closing parent-owned plugin objects, and
defines a bounded child-output policy. A competitor-only runtime patch would be
nonshippable and is not an admissible workaround.
