# Pre-execution scope clarification

Source comparison found that SWE-gemma kept version 0.2.7 while ten Python
members changed. Google ADK 1.36.1 is byte-identical. Therefore the paired
profiles load both archived adk-submission/SWE-gemma wheels versus both v28
wheels, in separate fresh processes on the same existing ADK dependencies.
This is an official bundle comparison, not an isolated attribution to the
adk-submission version bump. Per-function tests can attribute narrower deltas.

Before executing synthetic cases, extend coverage of the original tool/schema
contracts to nullable integer schemas, string-valued numeric arguments, and
structured tool results. Use a synthetic file in a temporary directory and
mocked sandbox responses. No actual task, Docker or external model operation.
Preserve normal and malformed controls. Use the actual request converter,
compiled six-tool B00 and installed ADK flow, rather than hand-coded stand-ins
for the behavior being measured. A fake provider is expected and is not Gemma
evidence. Changed behavior may be an upstream improvement without proving a
competition solve-rate improvement.
