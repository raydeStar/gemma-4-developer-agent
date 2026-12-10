# Public SWE trajectory datasets: license vetting (2026-10-10)

Web research only, from dataset cards, HF API metadata and papers; nothing was downloaded.
**Legal bar:**
- The dataset license must permit training.
- The generator must be an open-weight model whose license lets its outputs train other models.
- GPT, Claude and Gemini-API outputs are excluded: their terms forbid training competing models.

| Dataset | Dataset license | Generator (its license) | Size / resolved / repos | Scaffold; reasoning | Verdict |
|---|---|---|---|---|---|
| nebius/SWE-rebench-openhands-trajectories (in use) | CC-BY-4.0 | Qwen3-Coder-480B (Apache-2.0) | 67,074 / 32,161 / 1,823 | OpenHands | **OK** |
| AweAI-Team/Scale-SWE-Distilled-DeepSeek-v4-Pro-High-41k | CC-BY-4.0 | DeepSeek-V4-Pro (MIT) | 41,057, all resolved; Python; repo count for the subset not stated (Scale-SWE overall: 5,200 repos) | OpenHands-style (str_replace_editor, execute_bash, finish); reasoning unverified | **OK** |
| nvidia/Open-SWE-Traces | CC-BY-4.0 | v1.0 MiniMax-M2.5 (MiniMax license) + Qwen3.5-122B (Apache); v1.1 DeepSeek-V4-Flash (MIT) + Qwen3.6-27B (Apache); v1.2 Qwen3.8-27B (Apache) | 521,712 rows, 9 languages; Python 34.3k / 162.4k / 65.6k by version; per-row `resolved` flag | OpenHands, SWE-agent, mini-swe-agent; reasoning in DeepSeek/Qwen3.8 rows | **OK** for v1.1/v1.2; MiniMax rows conditional |
| nvidia/Nemotron-SWE-v1, Nemotron-SFT-SWE-v2, SWE-Hero | CC-BY-4.0 | Qwen3-Coder-480B (+ DeepSeek-R1 for agentless) | ~35–51k each; no resolved flag; ~20 repos (SWE-Gym + R2E tasks) | OpenHands | OK legally; resolution unknown |
| nvidia/SWE-Zero-openhands-trajectories | CC-BY-4.0 | Qwen3-Coder-480B | 318k; execution-free (no tests run) | OpenHands | OK legally; no resolved data |
| Lego-X/SWE-Lego-Real-Data | Apache-2.0 | Qwen3-Coder-480B | 18k; 5.01k resolved; built on SWE-rebench (overlaps Nebius) | OpenHands | OK |
| allenai/Sera-* | ODC-By (research/educational wording) | GLM-4.6 / GLM-4.5-Air (MIT) | 200k+; synthetic bugs, soft-verified | SWE-agent | OK/conditional; not real issues |
| togethercomputer/CoderForge-Preview | **no license** | Qwen3-Coder-480B | 258k; 155k passing; 1,655 repos | OpenHands | conditional: ask Together for terms |
| LogicStar/SWE-Star | **no license** | Devstral-Small-2 (Apache) | 244k (100k filtered) | think/execute_bash/str_replace_editor/submit | conditional: ask for terms |
| nebius/SWE-agent-trajectories | CC-BY-4.0 + Llama 3.1 license | swe-agent-llama 8b/70b/405b | 80k; 13.4k resolved | old SWE-agent | effectively **NO** (a model trained on Llama outputs must be named "Llama…") |
| SWE-bench/SWE-smith-trajectories | MIT | Claude 3.5/3.7 Sonnet, GPT-4o | 5k unique | SWE-agent | **NO** |
| SWE-Gym SFT / Sampled | MIT / none | GPT-4o, Claude 3.5 Sonnet | 491 / 6,055 | OpenHands | **NO** |
| R2E-Gym SFT trajectories | none | Claude 3.5 Sonnet v2 | 3,321 | R2E | **NO** |
| GAIR/OpenSWE | gated, inconsistent license | not named | ~13k | — | NO for now |
| Kwai-Klear SWE-smith mini-swe-agent-plus 66k | MIT | not disclosed | 66k | mini-swe-agent | conditional (generator unclear) |

**Recommendation:**
1. **Scale-SWE DeepSeek-V4-Pro, about 41k resolved.** It uses a separate task pool and its tools map cleanly onto ours. Before relying on it, confirm on a streamed sample whether it includes reasoning text and how many repos it covers.
2. **Open-SWE-Traces, filtered to Python, resolved=1, v1.1/v1.2 only.** This adds about 90–100k resolved trajectories (estimate) with no license conditions. De-duplicate by instance; it partly overlaps Nebius and Scale-SWE.
3. Before training, de-duplicate against our reserved validation and holdout tasks. Our own runs exclude fastapi and rich tasks already; check any FastAPI/Rich instances in the public sets.

**Next step:** streaming a sample of these sets is a download, so it needs owner approval. We stream only the needed columns and row groups, as with Nebius.
