# Kaggle AI Models quota and parity route

Checked 25 September 2026. **Spend during this investigation: $0.00.** No model inference, benchmark task run, token creation, upload or Kaggle submission was made.

The signed-in account's [Settings quota section](https://www.kaggle.com/settings) showed **Daily AI Models $0.00 / $10.00** and **Monthly AI Models $0.00 / $100.00**. These are Model Proxy inference spend quotas, distinct from the separate Kaggle GPU/TPU hour quotas. The current [official Kaggle CLI Benchmarks documentation](https://github.com/Kaggle/kaggle-cli/blob/main/docs/benchmarks.md) describes `kaggle benchmarks quota` as the Model Proxy spend view; this workstation's installed Kaggle CLI **2.2.4** does not yet implement that subcommand, so the account page supplied the direct quota reading.

The authenticated read-only `kaggle benchmarks tasks models` catalog lists `gemma-4-31b-it` (Gemma 4 31B) and `gemma-4-26b-a4b-it`. It does **not** list the competition's exact `gemma-4-31b-it-qat-w4a16-ct` identifier. The [competition overview](https://www.kaggle.com/competitions/gemma-4-developer-agent) requires that CT variant in its own harness. The generic Benchmarks model may be a useful hosted 31B comparison, but its exact checkpoint, quantization, sampling, tools and runtime are not established as equivalent to the competition service.

Access routes from [Kaggle Benchmarks documentation](https://www.kaggle.com/docs/benchmarks) and the [official CLI command reference](https://github.com/Kaggle/kaggle-cli/blob/main/docs/benchmarks.md):

| Route | What is supported | Status for this account/task |
|---|---|---|
| Kaggle notebook | `kaggle_benchmarks` can list and call supported models inside task notebooks. | Documented; no notebook was run. |
| Kaggle Benchmarks task API | `kaggle benchmarks tasks run` schedules a previously pushed task on Kaggle infrastructure against the full model catalog. | Catalog read succeeded; no task was pushed or run. This is a separate evaluation system from the competition harness. |
| Local development Model Proxy | CLI `benchmarks auth/init` can issue a short-lived proxy token. Local tokens are limited to `LLMS_AVAILABLE`, a curated subset. | No token was minted. `gemma-4-31b-it` appears in the full task catalog, but access through a local proxy token is unverified. |
| Competition harness | Competition submissions use the required CT alias and organizer service. | Separate quota/service. No evidence the account's Benchmarks AI Models dollars can be applied to this endpoint or to local official-harness calls. |

The most direct next parity test would require confirmation from Kaggle that a public Model Proxy endpoint exposes the **exact** competition checkpoint and permits the same tool/sampling configuration. The current catalog does not establish that. A tiny generic `gemma-4-31b-it` call may be useful as an auxiliary comparison later, but it would not settle hosted parity. Since the exact CT route is absent and the local GPU benchmark is pending, this investigation stops at read-only evidence within the requested $0.25 cap.
