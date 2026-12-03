# Notebook web Deep Research, 14 Nov 2026: what it changes

Source: the JurisEngine Gemini notebook's web Deep Research report "The Architecture of Legal Trust: Empirical Reliability, Determinism, and Normative Compliance in Legal Retrieval-Augmented Generation" (generated 14 Nov 2026). Read 18,600 of 29,233 characters (64%): the hallucination benchmarks, the citation-failure taxonomy, jurisdiction scoping, non-determinism, and the start of the neuro-symbolic and EU AI Act sections. The remainder (EU AI Act, Canadian employment-law deployments, conclusion, reference list) was not read because the browser session closed; nothing below rests on it.

## Verdict: no architecture change

Each architectural point the report makes is already in the design and the code on `main` (ced28e8):

| Report's recommendation | Where JurisEngine already does it |
|---|---|
| Decide jurisdiction before retrieval with hard metadata filters, not by a model reading the query ("metadata pre-filtering" vs "model-decided scoping") | The jurisdiction gate runs before full-text retrieval and the generator never chooses the jurisdiction (DESIGN D3) |
| Enforce temporal validity from document metadata ("diachronic blindness") | `section.in_force_from` and `in_force_to`, and `in_force_on(from, to, as_of)`, in `db/schema.sql` |
| Store outputs immutably instead of re-running inference, for auditability | `answer_trace` is append-only (UPDATE, DELETE and TRUNCATE refused by trigger); an answer is read back by `trace_id` |
| Temperature 0 does not give identical outputs | Already the reason the reproducibility claim is limited to the extractive path and recorded responses (see `atil2025.md`) |

Kernel-level fixes the report lists (batch-invariant kernels, FP32 matrix-multiply upcasting) are not available through a hosted OpenRouter call and are out of scope.

## Claims not adopted

- "Guaranteed 100% jurisdictional isolation" for metadata filtering: an overclaim; isolation holds only as far as the jurisdiction labels on the corpus are correct. JurisEngine states the gate, not a guarantee.
- "< 1.0% to 2.1%" hallucination for metadata-aware hybrid RAG, attributed to Branch8 (2024) and IJACSA (2026): a vendor blog and an unread journal paper; not cited.
- Recall@20 0.64 to 0.92 and NDCG@10 0.48 to 0.87: source not identified in the part read; not cited.
- "80 to 100 distinct completions" from 1,000 identical temperature-0 queries (Thinking Machines Lab): the post (He and Thinking Machines Lab, "Defeating Nondeterminism in LLM Inference", Sep 2025) reports 80 unique completions, as do the secondary write-ups checked 14 Nov 2026; the "to 100" is not used.
- Inference-engine spread of up to 16.6 percentage points across backends: primary study not read; not cited.

## Consistent with notes already in this folder

Dahl 2024 (58 to 88%), Magesh 2025 (17 to 33%; Lexis+ AI 17%, Westlaw 33%), Atil 2025 (non-determinism at temperature 0).
