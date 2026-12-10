# R13: Do skills work on the hosted scorer? Locator design and a probe upload (2026-10-19, Claude)

**Sources.** Two sources:
- **Harness:** adk_submission 0.2.13, swegemma 0.2.11 (0.2.10 and 0.2.7 diffed for the skill paths), adk_eval_core 0.1.0 and google-adk 1.36.1, all from `eval/harness-0213live-20261011/wheelhouse`, unzipped to scratch.
- **Forum:** thread 750350, read as untrusted data.

CPU only. No inference, no upload, no hidden or gold content.

**Bottom line.** We still have no hosted evidence that skills work, and none that they are broken.
- The code path is the same on our bench and on the scorer, except for the sandbox backend.
- A broken skill script is caught and handed back to the model as an error. It does not crash the task.
- So a 0.00 score most plausibly comes from a workflow that depends on the skill while the skill silently does nothing. The likeliest cause is a script that works relative to its own temp directory instead of `/workspace`.
- Another participant reports skills scoring 0.06-0.15 since early October. Skills are therefore not wholesale broken.
- Every one of our three skill uploads also ran 36 calls or sat at the 1% timing margin. That explains their timeouts without blaming skills.

## 1. The forum thread (#750350, "Submission with a skill scored 0.00 with no error")

- **OP, Oleksii Zhukov, 10-17.** Submission 57285365 scored 0.00 with no error message. It differs from his 0.15 submission (57052316) only by one skill on the root agent (a single standard-library `.py` under `skills/`) and the prompt lines that mention it. Model, sampling and budgets are unchanged. "Almost no task produced a patch." The zip passes `validate_directory` and `compile_submission` on wheelhouse 31. He suspects a scorer-side failure.
- **nusrati.** Has used a stdlib-script skill through `run_skill_script` since early October. Best score 0.15. Every later submission that kept the skill scored 0.06-0.12, and none scored 0.00, so "skills were not completely broken" on his side. He is re-submitting his exact 0.15 zip to check for drift (no result posted). He asks staff whether skill execution or the harness build changed since about 10-12.
- **Murugesan Narayanaswamy, two posts.**
  - Skills without scripts are ignored by the model unless it is forced to use them.
  - Anything beyond a plain root agent plus system.md drops him from 0.18 to 0.03-0.05. Even under a minute of extra overhead does this.
  - (He is describing the timing cliff, not skills specifically.)
- **Aaron Cattoir.** The agent runner changed between swegemma 0.2.7 and 0.2.11 and handles errors differently. He says that was the root cause of some similar behaviour he saw.
- **Staff:** no reply as of 10-19. Ryan Holbrook was tagged twice. The question is open.

**Verified against the wheels:**
- 0.2.11 adds `ToolErrorPlugin` (tool exceptions come back as error dicts) and `_wrap_skill_toolset_tools` (list-to-string coercion and exception capture for `load_skill`, `load_skill_resource` and `run_skill_script`).
- 0.2.7 has neither.
- Under 0.2.11 a crashing skill tool is less likely to kill a task, not more.
- The skill code paths in 0.2.10 and 0.2.11 are identical.

## 2. How skills actually run

**Packaging and compilation (adk_submission 0.2.13):**
- `agent.yaml` lists `skills: [skills/<name>]`, as paths relative to the bundle root.
- `resolve_skills` checks:
  - path traversal and symlinks;
  - a 50 MiB per-skill limit;
  - instruction length.
- It then calls ADK `load_skill_from_dir`:
  - `SKILL.md` must start with `---` YAML frontmatter and have `name` and `description`.
  - `name` must equal the directory name exactly.
  - `name` must be kebab-case `^[a-z0-9]+(-[a-z0-9]+)*$`. Snake case is behind the flag `SNAKE_CASE_SKILL_NAME`, which is off by default. So the README's own example `skills/repo_navigation/` would fail.
  - Scripts are read as text from `<skill>/scripts/` only. References and assets are read the same way from their own directories.
- The bundle's allowed extensions mean scripts are `.py` only in practice. ADK would also run `.sh` and `.bash`, but those files are rejected at upload.
- The result is one `SkillToolset` appended to that agent's tools. It exposes `list_skills`, `load_skill`, `load_skill_resource` and `run_skill_script`.
- It also injects ADK's default skill system text: "If a skill seems relevant ... you MUST use `load_skill` ... before proceeding". Expect at least one extra `load_skill` turn per task.

**Compilation happens per task**, inside `run_agent_sandbox`'s outer `try`, after the container is set up.
- A compile exception becomes `agent_error = 'Sandbox execution error: ...'` with an empty patch, and the task scores 0 with no notebook error.
- That would give a 0.00 run, but only if the scorer compiled differently from the wheel the OP validated with. Same wheel, same result, so this is unlikely for him.

**Execution path for `run_skill_script(skill_name, file_path, args?)`:**
1. `_SkillScriptCodeExecutor` builds a self-extracting Python wrapper. Every file of the skill is embedded as a `repr` dict.
2. `AdkSandboxCodeExecutor` (adk_eval_core) handles budget and the file:
   - It calls `context.check_budget()`, so the call **counts as one tool call**, and the time cap applies.
   - It writes the wrapper to `/workspace/.adk_exec_<hex>.py`, an untracked file in the repo while the script runs.
   - It runs `cd /workspace && python3 /workspace/.adk_exec_<hex>.py` through the same `manager.exec` that `run_command` uses. On Docker that is `docker exec /bin/bash -c "timeout -k 5s T /bin/bash -c '...'"`, with T = min(command timeout, time left).
   - It then runs `rm -f` on the file.
3. The wrapper does the following:
   - extracts the skill into `tempfile.TemporaryDirectory()`, under `/tmp/tmpXXXX` in Docker;
   - **`os.chdir`s into that temp dir**;
   - sets `sys.argv = ['scripts/x.py', ...]`;
   - runs the script with `runpy.run_path` in the same `python3` process;
   - deletes the temp dir afterwards.
4. **Interpreter and environment:** the interpreter is whatever `python3` is on the container PATH, the same one `run_command` gets.
   - Docker runs with `network_mode="none"`, 4 GB RAM, 2 vCPU and workdir `/workspace`.
   - `PWD` is still `/workspace`, because bash exports it after `cd`.
   - The exec bit is irrelevant, since the script is run with `python3`.
5. **Results:**
   - `{stdout, stderr, status}` goes back to the model **uncapped**. The 5,000-character `run_command` truncation does not apply; only Docker's 10 MB cap does.
   - Any exception becomes `EXECUTION_ERROR` text. A nonzero `SystemExit` becomes an error dict. Neither kills the task.
6. **Arguments:**
   - A dict `args` becomes `--key value`.
   - A list `args` is used as argv as-is.
   - `positional_args` and `short_options` are also accepted.
   - The tool declaration itself advertises array-typed `args` and `positional_args`. That matters for the vLLM gemma4 array-parser freeze.

**Our bench is the same path.**
- `bench_main_gemma.py` in `screen-2phase/dataset` runs swegemma's own `Evaluator` with `sandbox='subprocess'`. Compile, `SkillToolset`, wrapper and `AdkSandboxCodeExecutor` are byte-for-byte the scorer's.
- Only the backend differs:
  - **Bench, `SubprocessManager`:**
    - It rewrites literal `/workspace` and `/tmp` in the **command string** to sandbox paths. It does not rewrite text inside the embedded script.
    - `python3` is the per-sandbox venv python, and `TMPDIR` is the sandbox tmp.
    - So a script that hard-codes `/workspace` fails on the bench but works in Docker. This is why `diffcheck.py` checks for `/workspace/.git` and `g4edit.py` maps paths back.
  - **Hosted, `ContainerManager`:** real Docker, with no rewriting. `/workspace` is literal and `python3` is the image's.
- The bench is therefore the more fragile side for paths. A skill that works on the bench via `PWD` or `git rev-parse` should work in Docker.
- Things the bench cannot see:
  - the image's Python version: r9 says 3.13, our freeze 3.12, so keep scripts 3.8-compatible stdlib;
  - Docker exec latency;
  - slower in-container tests, which are what made verify-fix's test reruns expensive.

## 3. Hosted failure modes that give 0.00 "with no error", ranked

1. **The skill silently does nothing, and the workflow depends on it.** Most likely.
   - The cwd is a temp dir that gets deleted.
   - A script that edits or writes `path/to/file.py` relative to cwd writes into the temp dir, reports success, and the edit disappears.
   - A script that runs `git grep` or `git diff` relative to cwd gets "not a git repository", which the model may read as "nothing found".
   - If the prompt routes edits or patch-making through the skill, almost no task gets a patch. That fits "almost no task produced a patch" exactly.
   - It also happens under our subprocess bench, so benching with the real harness would catch it. The OP's evidence was only `validate`/`compile`.
2. **Per-task compile or `SkillToolset` failure on a different scorer ADK build.** Each task errors and gets an empty patch.
   - It would hit every skill bundle, but nusrati's non-zero scores argue against a global break.
   - A version drift around 10-16 is possible but unconfirmed.
3. **A one-off scorer or queue fault.**
   - The forum is full of these: "Kaggle Error" queue recovery, and "Different public scores from an identical ZIP".
   - The OP's resubmission was not reported.
4. **vLLM gemma4 array-arg freeze from `run_skill_script`'s own array-typed parameters.**
   - Example: the model fills `positional_args` with a bracketed test id.
   - This would hang the server. The likelier outcome is a notebook **timeout**, not 0.00.
   - Low probability: hundreds of v5c, v5d and v5l skill task-runs on real vLLM never froze. Still, keep every skill zero-arg or single-string-arg and say so in prose.
5. **Ruled out or minor:**
   - **Network off:** skills never needed the network.
   - **Exec bit:** not used.
   - **Skill dir not copied into the container:** by design it is never copied. The wrapper embeds it on every call.
   - **Name validation:** a bad name fails compile, which is item 2, and the OP's compile passes.
   - **The untracked `.adk_exec_*.py` during the run:** harmless, unless a script runs `git add -A` or `git clean`.

**Our own three timeouts:**
- bf-verifyskill4 and v5c ran 36 calls / 8 min.
- v5l ran 28/8 at +6% time over budget-fit, and r7 puts budget-fit's margin at ~1%.
- Timing alone explains all three. Skills are neither implicated nor cleared.

## 4. Design: `g4-locate` (not built)

**Goal:** turn v2's search-and-slice-read ping-pong into one call that returns candidate symbols with line ranges.

**Calls (parser-safe route):**
- Call 1: `run_skill_script` with `skill_name` `g4-locate` and `file_path` `scripts/install.py`, with no other arguments. It installs `/tmp/locate.py`, plus `/tmp/g4edit.py` for the apply role.
  - This is the g4-edit pattern, proven on our bench: `PWD`-based workspace, never installed inside the repo.
- Call 2: `run_command` with `python3 /tmp/locate.py 'KeyError parse_header HTTPConnection "invalid literal"'`. Every later lookup is the same one-string command.
- **Alternative (one call fewer):** call `run_skill_script` with dict `args` holding one string key, so argv is `--q '...'`. Only after a real-vLLM bench shows the object argument is clean. Never document a list form.

**locate.py, stdlib only, Python 3.8-compatible, finishes in under 2 s, output at most 3,000 characters:**
1. **Workspace:** taken from `PWD`, checked with `git rev-parse --show-toplevel`. `/workspace` is the fallback.
2. **Terms:**
   - Quoted phrases are kept whole (error strings).
   - Identifiers are pulled from CamelCase, snake_case and dotted paths. Dotted paths are split, and their last segment is kept too.
   - A stopword list and generic names (`self`, `test`, `value`, `get`, ...) are dropped.
   - At most 12 terms.
3. **Recall:** `git grep -n -I -F -w <term>` per term, excluding tests, docs, examples and vendored code. A separate pass collects test paths.
4. **Ranking:**
   - A file scores the sum over matched terms of `1/log(2+global_hits)`, times 3 for a definition hit (`def term` / `class term` / `term =` at module level), times 1.5 for a term in the path.
   - Phrase hits weigh 2×.
   - Keep the top 5 files.
5. **Skeleton:**
   - For each top file, `ast.parse`. Map each hit line to its innermost enclosing def or class.
   - Print `file:start-end  def name(sig)  [terms]` for the top ~8 symbols, plus up to 2 hit lines each (trimmed to 120 characters).
   - Non-Python files fall back to the hit lines alone.
6. **Tail:** the 3 test files that mention the most terms, and one line "next: read_file <best file> <start>-<end>".

**Apply role:**
- Use the existing `g4edit.py` (yiyu, Apache 2.0, hash-verified): exact-once SEARCH/REPLACE through a heredoc, a syntax check, no changes on error, and `--check` cleanup of scratch files.
- It already covers r11's f bucket (backslash/`$`-heavy edits where `edit_file` drops `old_string`).
- Keep `edit_file` as the default editor in the prompt, with the heredoc as the fallback "when an edit has backslashes or `$`, or `edit_file` fails twice".

**Savings estimate vs v2 (r11 §2):**
- **v2's call pattern:**
  - Failing runs on solvable tasks use 12 reads + 8.5 searches and first edit at call ~19.5, if they edit at all.
  - Resolved runs use 7.5 + 5 and first edit at 11.5.
  - Failing runs reach the right file by call ~1. So the locator's file recall adds little; its value is the symbol line ranges that replace slice reads.
- **Realistic effect:**
  - It replaces ~3-5 searches and ~2-3 slice reads, at a cost of 2 calls (install + locate).
  - Net about 3-5 calls saved on runs that trust it.
  - First edit moves from ~19.5 to ~14-16 on failing runs and ~11.5 to ~8-9 on wins.
- **Expected solves:** P(res | edit before call 12) is 69% vs 40% on mixed tasks. So the expected gain is **+0 to +2 per 54**, inside r11's +2-3 ceiling for any single fix.
- **Main risk:** compliance. v2-act was neutral, and v2-2phase showed the model ignores budget text.
- **Second risk:** extra observation tokens bring compaction earlier.

**Why a skill and not a `run_command` one-liner (r11 idea 2):**
- The ranking and AST logic is ~120 lines. The model cannot type that reliably, and it is too long to sit in the prompt.
- The skill is the only way bundle code reaches the sandbox.

**Cheapest test:** bench, not upload. Run swing20 at time_scale ~0.65, v2 vs v2+locate. Judge on reads + searches before the first edit and the no-edit rate first, then min/task (must be ≤ v2), then solves.

## 5. Recommendation: one learning upload, gated

**Yes, it is worth one learning upload**, because the answer gates the whole skill lane (locator, g4edit, verify-fix). It qualifies under the no-bumps rule. But a plain "v2 + a trivial skill used once" is **not decisive**: a failing skill returns an error, v2 carries on, and the run still scores ~0.22 either way. Two changes make it decisive and timing-safe.

1. **Make the score depend on the skill.**
   - `skills/g4-probe/scripts/probe.py` takes no arguments. It finds the workspace from `PWD`, runs `git -C <ws> rev-parse HEAD`, and prints `SKILL_OK <8-hex of HEAD>` on stdout. It writes no files.
   - The prompt's first-call line says: run it once; "if the result does not contain SKILL_OK, call submit_patch immediately with no changes. Otherwise continue as normal."
   - Readout:
     - Skills work: ~0.17-0.24. This is v2's 0.22 ±2 tasks, minus the small time cut in item 2.
     - Skills broken in Docker: ~0.00, and quickly, with no timeout.
     - Partly broken: somewhere in between.
     - A notebook timeout would point at the freeze or timing.
   - Bonus: the probe proves that `git` and the workspace resolve from inside a skill, which is exactly what `g4-locate` needs.
2. **Pay for the extra turns.**
   - The probe costs 1 counted call plus ~1 uncounted `load_skill` turn: about 15-25 s/task, or roughly 30-50 min over 120-129 tasks.
   - v2 and budget-fit sit at ~1% margin (r7), so leave calls, thinking and sampling unchanged and set `max_time_minutes: 7` (r7: -0.6 h, ~4% of solves at risk, about -0.01 score). That small confound does not touch the 0.00-vs-0.2 question.
   - Keep `max_tool_calls: 28`. The probe call comes out of the 28, so total calls do not grow.

**Before uploading:**
1. CPU checks:
   - compile with adk_submission 0.2.13;
   - `dev/check_parser_safety.py`;
   - a synthetic test that feeds `probe.py` through ADK's real `_SkillScriptCodeExecutor` wrapper against a temp git repo, with cwd set elsewhere and `PWD` pointing at the repo.
2. One small real-vLLM bench sanity run (swing20 or sanity12, ~10-15 CU) to confirm the probe path and the gate on vLLM and measure min/task against v2.
3. If the 10-17 budget-fit re-upload (57312769) has resolved, factor its finish or timeout into the margin.
4. Owner approval for the upload slot, through `submit_qualified_candidate.py` as a named exploratory exception: archive, missing gates, cost, and the learning question "do skills execute in the hosted container?".

**If the probe passes:** screen `g4-locate` on the bench as above. Hosted uploads of skill bundles then only need the usual timing gate.
**If it fails:** drop the skill lane. Locator ideas go back to `run_command` one-liners (r11 idea 2).
