# Three-prefix bounded Q4 continuation

Completed **3/3 approved forwards** in 1 additional target load(s). Cumulative completed distinct forwards: **15/69**, across 2 target loads. The original 12-prefix report, raw measurements and deadline ledger are unchanged.

Original 60-minute cap preserved separately; last prior CPU reporting tool checkpoint 18:55:42 UTC. Continuation fresh ten-minute cap begins 18:57:16 UTC; unused original allowance is not pooled or reset. Cumulative approved caps 70 minutes.

Inclusive continuation start: **2026-10-06T18:57:16+00:00**; evaluation stop: **2026-10-06T19:05:16+00:00**; inclusive delivery/cleanup deadline: **2026-10-06T19:07:16+00:00**. Owned child exited: True, native graceful cleanup: True, exit code: 0, child completion: 2026-10-06T19:01:07.231938+00:00. Final inclusive completion is in `delivery-stop-receipt.json`.

Selection is **purposeful, not random**: the shortest frozen Pydicom failure in each of two previously unmeasured pre-point character windows, with one C01-system substitution. Neither this selection nor the earlier runtime-limited Astroid subset supports an unbiased cohort-wide prevalence estimate. The three selected forwards were fixed before this additional load. No duplicate forward or execution retry was performed.

Raw target logits use the same local Q4_0 GGUF, installed runtime DLLs, context 32,768, batch 1,024/microbatch 256, eight CPU threads, flash attention, f16 KV and full-vocabulary log-softmax as the original run. Token ID 52 is the native closing delimiter; historical ID 8347 is the backtick/comma piece. No sampler or draft model is installed. MTP-on/off labels share target-only scores; actual draft/acceptance remains unexercised. Higher target quant remains NOT_RUN. The wrapper changes only the fixed subset loop/cap and exact selected-prefix count guards. Frozen original IDs and the C01 replacement construction are unchanged.

| Sanitized result index | Case/config | Prefix tokens | Delimiter rank | Delimiter logP / P | Historical-token logP / P | Top token |
|---|---|---:|---:|---|---|---:|
| `results.jsonl:1` | slot-03-C02-pydicom__pydicom-1694-0024 / original | 2477 | 2 | -3.97898421866 / 0.0187046295 | -0.0189145622922 / 0.981263196 | 8347 |
| `results.jsonl:2` | slot-03-C02-pydicom__pydicom-1694-0024 / C01_system | 2464 | 2 | -3.61776397135 / 0.0268426303 | -0.0272431125895 / 0.973124634 | 8347 |
| `results.jsonl:3` | slot-03-C02-pydicom__pydicom-1694-0030 / original | 4704 | 2 | -4.47640030939 / 0.0113742835 | -0.0129737194271 / 0.987110076 | 8347 |

Every completed result includes all top-10 IDs, decoded pieces, logits, logprobs, probabilities and explicit scores for both known IDs. An unavailable forward is unmeasured, not zero probability. Source file and DLL hashes are recorded in `raw-logprobs.json`.

The C01 substitution changes only the first system chunk. It retains all later original prompt IDs and the historical C02 generated prefix, so it does not test a fresh C01 agent trajectory or replacement of the whole conversation/template.

slot-03-C02-pydicom__pydicom-1694-0024: Both measured system contexts favor a token other than the delimiter. This supports a conditional Q4 target preference on this frozen prefix; it does not establish MODEL across untested configurations. Pre-point ten-character window: `on as exc:`.

slot-03-C02-pydicom__pydicom-1694-0030: Raw original Q4 favors a token other than the delimiter. No system substitution was requested for this case; context sensitivity remains unmeasured. Pre-point ten-character window: ` self[key]`.

Cumulative defined failure originals measured: 7; delimiter uniquely top-1: 0; delimiter not uniquely top-1: 7. All 32 causal classifications remain **UNCLASSIFIED** because actual MTP/sampler paths and higher precision remain unavailable. Earlier clean-control observations are unchanged. This is a local target diagnostic, not a hosted/Kaggle runtime equivalence test.

Continuation completed-prefix compute: 126.511 seconds over 9,645 prefix tokens (76.239 tokens/sec). Cumulative completed-prefix compute: 2751.344 seconds. These exclude preparation/load/report/delivery and an incomplete stopped prefix; the inclusive ledgers account for those separately. Additional scratch bytes: 4,869,507 before report/raw generation, below the unchanged 1 GiB cap.

Post-stop permitted GPU telemetry: {"taken_utc": "2026-10-06T19:01:40.4352146Z", "query": "nvidia-smi timestamp,index,memory.total,memory.used,memory.free,utilization.gpu", "csv": "2026/10/06 13:01:40.423, 0, 24564, 1155, 22984, 11", "owned_child_already_exited": true}.

Prior denials and frozen artifacts were preserved. Normal permission review admitted this one new diagnostic load. No reference patches, hidden tests or private sessions were read; no agent dispatch, graders, repairs, containers, network expansion, installation, new quants, candidate changes, submissions or follow-on occurred. Library copies are delivery only. STOP after report/raw delivery and cleanup.
