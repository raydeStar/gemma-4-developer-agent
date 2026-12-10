# CPU-only `AgentTool` contract diagnostic

Status: frozen before execution. This is an infrastructure diagnostic, not an
E08 revision and not a candidate behavior change.

## Question

Under the exact installed Google ADK 1.36.1 path used by the competition
harness, what happens to parent state, plugins, LLM-turn accounting, tool-budget
errors, large output, compaction configuration, exceptions, and child cleanup
when an `AgentTool` runs?

## Frozen versions and source facts

- `google-adk==1.36.1`
- `adk-submission==0.2.11`
- Official harness source SHA256:
  `e4b3fd60f69dbc2b9213e54eeb9636db78aefe92c1d06269d73d9f5f8f3c8ad6`
  for its task bundle; local harness source remains separately artifact-hashed.
- The released `AgentTool.run_async` creates a new `Runner` and in-memory child
  session, copies non-`_adk` parent state, inherits parent plugin objects by
  default, forwards child state deltas, calls `runner.run_async` without the
  parent's `RunConfig`, and calls `runner.close()` only on the normal path.

## Deterministic scenarios

No network, model server, GPU model, sandbox container, repository task, or
reference patch is used.

1. **Normal return and state:** child sees ordinary parent state but not `_adk`
   internal state; its state delta reaches the parent; `skip_summarization` is
   set; text returns exactly; child runner closes.
2. **Several child LLM turns and parent exhaustion:** a local scripted `BaseLlm`
   emits four tool calls then a final response. A budget-gated closure uses the
   real `SwegemmaContext.check_budget`. Parent turn budget is three. Record
   whether the child stops at three, whether later child tools receive
   `BudgetExceeded`, and final counters.
3. **Tool error:** a child tool raises a deterministic exception. Record whether
   ADK converts it to a tool result or propagates it, and whether the child
   runner closes on that path.
4. **Large output and compaction:** parent invocation carries an aggressive
   `EventsCompactionConfig`; child returns 200,000 characters. Record returned
   length, child events, compaction events, and cleanup.
5. **Plugin lifecycle and child termination:** a recording plugin is inherited
   by each child. Record normal-path and error-path `close()` counts to detect
   premature closure or leaks.

## Interpretation gates

The topology is locally safe enough for a future candidate only if all are
true:

- parent turn limit prevents child overrun, not merely counts it afterward;
- budget exhaustion terminates the child promptly;
- exceptions still close child resources;
- parent plugins are not prematurely closed as a side effect of child cleanup;
- large child output is bounded or compacted under the parent configuration;
- state propagation and normal return are correct.

Any failed invariant blocks `AgentTool` promotion until a shippable declarative
mitigation is proven. This diagnostic does not authorize a hot run.

## Preserved instrumentation correction

Revision 1 completed all scenarios, but the recording observer was registered
after `EventDisplayPlugin`; that plugin returns the event and therefore
short-circuits later event callbacks. The authoritative SWE-gemma counter still
observed child calls, and all non-event-list findings are preserved at
`runs/agent-tool-cpu-contract-20260926.json` (SHA256
`8dc7955a44014745f24cc43487f8d9b92cffa23731d0590d145bb20d49fa59fb`).
Revision 2 changes only observer ordering and makes the recorder return `None`;
scenario behavior, inputs, expectations, and gates remain unchanged.
