# External leads, checked 2026-10-14 (Claude)

The owner pasted a research summary from another assistant. This note checks it against our notes and the sources.

## Already known (no action)

- **Ayush's sweep (forum 746250).** Recorded in STATUS on 10-08/09.
  - Thinking on 48 vs off 23.
  - Tool budget 50 → 25 cost 14 tasks.
  - The analyzer gave +1, which is noise.
- **Thinking off now means `thinking_budget: 0`** (forum 747914). In STATUS since 10-10.
- **Graph tools return results since 10-08** (forum 748323). Known; this repaired retrieval, it did not improve solves.
- **No public notebook is verifiably above 0.18.** Confirmed on the live board 10-13:
  - Two teams at 0.24 and 13 at 0.22, mostly since 10-12; none of them has published.
  - "Apex Silver Agent LB 0.24" has no score; the 0.24 is only its title.
- **The "leaders trained LoRAs" thread (748051) is speculation.** Agreed. It does not change the LoRA lane, which continues on the owner's decision, behind its own gates.

## New and worth acting on: yiyu v19 harness (public 0.17, Apache 2.0)

Source page text: `research/external/yiyu-v19-harness-source-page.txt` (the 11 files, byte-mirrored by the author). Notebook: <https://www.kaggle.com/code/yiyu0716/g4-v19-complete-harness-source>.

Its public score (0.17) is no better than budget-fit's (0.18). Its value is that its **mechanisms target exactly the failures our audit measured** (`eval/audit-20261014/failure_audit.md`):

| Our measured failure (31B editguard, 33 scoreable tasks) | yiyu mechanism |
|---|---|
| 40 schema-invalid calls and 55 failed edit calls among non-passes. The vLLM gemma4 parser is fragile on structured or multi-line args (memory: array-arg freeze) | **No edit_file or write_file.** Edits go through `run_command` with a heredoc SEARCH/REPLACE into `/tmp/g4edit.py`, so multi-line text never passes through JSON escaping. The editor checks syntax and answers `NOT_APPLIED`, with the closest match, on a miss |
| Agent ran repo tests in 1/33 tasks; 7 wrong fixes passed our own verify-fix | `g4edit.py --check` restores test files, deletes scratch files, **names the closest existing tests** and shows the diff. The prompt requires running those tests before submitting |
| 6 patches with no source file in them, 5 of which describe a fix never applied | `--check` shows the real diff before `submit_patch`. Scratch files go to /tmp |
| Wrong-place fixes, localization | `g4edit.py --trace /tmp/repro.py` lists the repository functions a reproduction actually executes; the prompt requires a trace before the first edit |
| 12 timeouts from long thinking steps (one hit the 8,192 cap) | `max_output_tokens: 2048` per turn; `get_status` every ~8 calls; go straight to submit when less than 25% remains |

Settings differ from ours:
- 100 calls / 7.5 min / 120 turns (ours: 36 / 8 / 80);
- temperature 1.0, top-k 64;
- `include_thoughts: false`. Ayush's sweep had retained thoughts at 51 vs 35, so that is a point against yiyu's setting.

It also runs an analyzer sub-agent, which Ayush measured at noise level.

## Recommendation for the structural candidate

Build `v5-g4edit`: **v4-editguard + the yiyu editor skill** (`g4edit.py`: SEARCH/REPLACE, `--check`, `--trace`).
- Swap out edit_file and write_file.
- Add the prompt workflow steps: trace before the first edit; `--check` plus the closest tests before submitting.
- Set `max_output_tokens` to 2048.
- Keep 31B, thinking on, retained thoughts, and our sampling.
- Skip the analyzer.

Run it as one paired 54-task Colab panel vs editguard, once the runtime fix passes its gold/empty control.
- **Bar:** ≥ +5 tasks, no rise in timeouts.
- **Before any GPU run:** a CPU-only check that `g4edit.py` behaves inside the swegemma subprocess sandbox: /tmp mapping, heredoc through `run_command`, and `--check` vs protected paths.

Attribution: yiyu0716, Apache 2.0. Keep the license header if code is reused.
