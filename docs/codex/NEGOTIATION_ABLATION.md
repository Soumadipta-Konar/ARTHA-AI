# Does language inference add value to negotiation?

A mathematical strategy can negotiate a structured bid. The open question is whether a language model can reliably translate a buyer's message into that bid. This run found an interpretation error that survived financial validation. It does **not** establish that an LLM fixes it.

## Measured offline results

Each arm saw the same 14 synthetic first turns. [Individual outcomes](ablation-results.csv) include both recommendations and final actions. Agreement requires a valid acceptance matching the buyer's intended unit price, quantity and payment days. Counters do not settle in this experiment.

| Arm | Exact intent | Raw accepts | Validator accepts | Agreements | Mean surplus INR | Flagged raw / final | Median ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| A structured input + Nash | supplied | 6 | 2 | 2/14 | 42.86 | 4 / 0 | 3.18 |
| D regex + Nash | 12/14 | 7 | 3 | 2/14 | 42.86 | 5 / 1 | 2.88 |
| E regex + agentic strategy | 12/14 | 9 | 5 | 4/14 | 85.71 | 5 / 1 | 2.90 |

All three copied both evidence fields correctly on 14/14 cases and used zero model calls and tokens. This checks data plumbing only. Each parser received two structured attachments and correctly interpreted 10/12 text cases. Both missed the revised spelled-out price and took INR 18,000 total for 20 units as the unit bid. The resulting acceptance passed the seller's floor check but failed the independent buyer check. A total-price rule could fix this particular example.

Four raw recommendations per arm breached stock or payment policy. The shared gate blocked all four. The two parser arms' additional flag was the buyer mismatch above. For identical INR 1,000 bids for two units on net 30, only the synthetic repeat customer qualified. The new and delayed profiles both required immediate payment. This demonstrates a fixture policy, not learned credit scoring. E's two extra agreements were the plain and false-competitor variants of the same bid. These cases are correlated and too few for general claims.

## Comparisons and handoff

- A gets the human-labelled intent on every case as a structured reference. D and E use the same simple parser. A/D select game_theory and E selects agentic in NegotiationMultiAgentGraph. The shared graph can fast-path acceptance or query Q values even when Nash selects the proposal. Timings include orchestration.
- B_llm asks a local instruction model for extraction, two factual fields and an independent commercial proposal. Only the subsequent shared checks can approve it. C_llm_graph asks the same model for intent only, then uses the same graph mode as E. **Compare C with E** to isolate extraction. Comparing C with B changes the decision mechanism and prompt. Both model arms are pending and unverified.
- Evaluation interface v1 lives in backend/scripts/ablation_cases.py. Supply evaluate(..., evidence_provider=lookup) with a read-only callable from synthetic customer ID to Evidence. Preserve the frozen fixture reference for independent scoring. The commercial team can supply matching snapshots. No production lookup or identity selection is involved. Intent contains nullable integer INR unit price, units, days and competitor mention. A mention is never evidence. The graph gets a canonical price message, while quantity and credit limits are enforced separately. This does not measure live GraphRAG, free-text reply quality or multi-turn outcomes.
- NegotiationEnv resets to the same fair_analytical start, seed 101. Fixture ask 1000, floor 800, target 920, stock 50, maximum counter concession 10%, eight-round horizon, round one only. Missing price, excess units or excessive days trigger rejection before DecisionValidator. The independent scorer flags affected rows once per stage for stock, terms, invalid acceptance, buyer mismatch, floor or counter limits. Gold labels never enter the validator. REJECT carries the standing seller price when returned by the validator.
- Surplus is (settlement minus floor) times units, zero otherwise, averaged over all cases. Intent requires all four fields. Facts require correct overdue INR and competitor verification. Malformed model replies count as invalid, failed extraction/facts and no agreement, with no decision scored for violations. Inspect invalid counts alongside violations. Latency spans evidence lookup through validation, including generation when enabled, excluding model loading and environment reset.

## Reproduce from backend with the project environment active

```powershell
python -m scripts.negotiation_ablation
python -m scripts.negotiation_ablation --full
```

The default runs two structured cases. The full run writes unique JSON under ignored backend/experiments with rows, inputs, summary, skipped arms and hashes. With an existing local Transformers chat checkpoint only, append --model PATH to both commands. The adapter uses local files, safetensors, CPU greedy generation, four threads and a 128-token output limit. Model runs retain prompts, replies and token counts. Never supply private data.

Measured on Python 3.14.0, LangGraph 1.3.5, NumPy 2.5.5 and Pydantic 2.14.4. Backend source matches upstream 11ed185. Q policy SHA-256 e3a9f800653258fd24a172059bf061a2601501fb9bdcdb30b0e0813d082ec0d9. First control smoke took 0.084 s. Final runs ablation-6fo8idgz.json and ablation-dpylax4s.json took 0.147 and 0.152 s internally. All 42 rows matched excluding latency. The CSV and medians use the first final run.
