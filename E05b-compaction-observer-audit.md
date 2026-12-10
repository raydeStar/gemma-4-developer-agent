# E05b: archived compaction observer audit

Status: frozen before execution. Lane: offline evidence qualification only.

## Purpose and boundary

E05 revision 1 proved that the documented Python-API context configuration ran
to a clean terminal verifier result, but failed its predeclared gate because the
official saved trace exposed zero internal `compaction` events. This follow-up
does not revise, overwrite, or retroactively pass E05 revision 1. It tests the
narrower hypothesis that the already preserved raw HTTP captures independently
prove the two compaction cycles which the trace adapter omitted.

This audit performs no inference, replay, task-container work, network access,
Kaggle action, or artifact mutation outside its new receipt. The archived E05
arm is read-only input:

`runs/gguf-bench-e05-compaction-fastapi_14482-r1-20260926t131413184625z`

Frozen input identities:

- `receipt.json`: SHA256
  `37c3fd8d4be83103bf2030cb81a321c98a4c3b25519907b764e422db670e8158`
- `smoke/task_results.jsonl`: SHA256
  `135809361f5797e13a53d5f5b05c16148a2c73496475343a4f55860df70824d0`
- `smoke/traces/trace_fastapi_14482.json`: SHA256
  `81b5a9a5319ecdd2ae4b7e0ea7efb3a7fc79fca83986caaa50f4796ed9ed8daa`
- 298 capture files, sorted `name<TAB>sha256` aggregate SHA256
  `940fa288f16de10169bbe054a9f94db67c2147f9ed8674e0a92aa590cc5a95e5`

## Falsifiable hypothesis

The captures qualify a compaction cycle when a no-tools request carrying the
exact default ADK summarization instruction is followed immediately by an
ordinary agent request which contains the returned summary byte-for-byte in the
ADK `[model] said: ` envelope, and whose prompt token count is lower than the
immediately preceding agent request.

## Frozen acceptance rules

Pass only if all of the following hold:

1. Every frozen input identity above matches before analysis.
2. Exactly 42 model generations exist: 40 ordinary agent calls and two calls
   classified `compaction-summary`, at sequences 21 and 32.
3. Both summary requests have no tools, one message, and the exact default ADK
   summarizer instruction prefix. Their returned-content SHA256 values are,
   respectively, `c6e86956c562846355af546056477e5f6b188e38d02c6d92c0f24967528bc77d`
   and `26d5233a558f189bda098a42f526b4be7717ac9053aaaa2fe4765fe9ef416711`.
4. The next requests, sequences 22 and 33, contain the exact returned summaries
   with only the prefix `[model] said: `. The immediately surrounding ordinary
   prompt counts fall 14,941 to 5,417 and 15,188 to 3,442.
5. Every model capture is complete with HTTP 200; all five independent forward
   parity gates are true; argument inspection is clean; no prompt exceeds
   32,768 tokens; and the E05 receipt reports no contract, HTTP, or argument
   errors.
6. The official evaluator result remains exactly one terminal result for
   `fastapi_14482`, with `resolved=true`, `test_exit_code=0`, `error=null`, and
   CLI exit code zero. Owned cleanup remains proven.
7. The audit explicitly records the official trace's zero exposed compaction
   events as the observer limitation. It must not relabel E05 revision 1 as a
   pass or claim hosted score parity, cache reuse, or agent-quality improvement.

Any mismatch fails closed. There is no retry and no alternate interpretation.

