# Model costs

Every paid model call made for the project, by task. Actual cost is the sum of `usage.cost` in each OpenRouter reply (OpenRouter usage accounting docs, read 14 Nov 2026), as recorded in the run files; the estimate is what the 6.3 budget charged before each call (DESIGN 6.3, 5.23), from the listed prices in `service/llm_client.py`. The budget stops on estimates, which are deliberately high (the full output ceiling is charged).

## 14 Nov 2026, task JE_14nov_llm (cap USD 5.00)

| Run | Calls | Actual USD |
|---|---|---|
| Smoke, prompt v1, one question, both models (two rounds; replies not stored) | 4 | about 0.003 (second round read: 0.00107 + 0.00025; first round not read, assumed equal) |
| Run 1 dev split, prompt v2 (flash-lite, haiku) | 16 | 0.00960 |
| Run 1 evaluation and probes (flash-lite, haiku) | 86 | 0.04307, plus rejected replies not recorded in run 1 (11 replies; estimated about USD 0.012 from run 2's recorded costs for rejected replies, not a bound) |
| Run 2 evaluation and probes (flash-lite, haiku) | 86 | 0.05408 |
| **Total** | **192** | **about 0.12** (0.10673 recorded + about 0.015 unrecorded, estimated) |

Budget estimate charged for the same 192 calls: USD 0.336 (`.claude/llm_costs_14nov.json` in the main checkout, git-ignored). Hosted page calls are not in this table; their cap is the OpenRouter key's credit limit (DECISIONS, 14 Nov 2026).
