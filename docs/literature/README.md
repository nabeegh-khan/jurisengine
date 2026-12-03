# Literature notes

One file per source read for the design and the demo. Each note gives the citation, how much of the source was read, what it found, its limits, and what it means for JurisEngine. Sources checked 14 Nov 2026 unless stated. Synthesis tools (Gemini Deep Research, NotebookLM) are used only to find sources; every claim below was checked against the primary source, and claims that failed the check are listed in `tool_checks_2026-11-14.md`.

| Note | Source | Read |
|---|---|---|
| [magesh2025.md](magesh2025.md) | Magesh et al. 2025, J. Empirical Legal Studies | abstract and results |
| [dahl2024.md](dahl2024.md) | Dahl et al. 2024, J. Legal Analysis | sections 1, 3, 5.1 to 5.3, 6 |
| [zhao2026_canlegalragbench.md](zhao2026_canlegalragbench.md) | Zhao et al. 2026, NLLP (UBC, Vector Institute) | full text except prompt templates and the per-configuration table |
| [das2026.md](das2026.md) | Das 2026, arXiv 2608.14210 | method, validation, limitations |
| [curran2025.md](curran2025.md) | Curran et al. 2025, AI4A2J at ICAIL | abstract and introduction |
| [feng2026.md](feng2026.md) | Feng 2026, arXiv 2610.09458 | abstract and introduction |
| [molfetta2026.md](molfetta2026.md) | Molfetta et al. 2026, ACL | conclusion and limitations |
| [atil2025.md](atil2025.md) | Atil et al. 2025, arXiv 2408.04667 | methods, results, discussion |
| [ford2026.md](ford2026.md) | Ford, Rane, Leavy 2026, LREC workshop | method and evaluation |
| [maniyar2026.md](maniyar2026.md) | Maniyar et al. 2026, arXiv 2603.19251 | results |
| [faria2026_labourcrew.md](faria2026_labourcrew.md) | Faria et al. 2026, arXiv 2609.27814 | abstract and introduction |
| [cases_cost_of_failure.md](cases_cost_of_failure.md) | Moffatt v. Air Canada; Fulawka v. BNS | decision paragraphs cited |
| [commercial_tools.md](commercial_tools.md) | Blue J and other commercial tools | search record |
| [tool_checks_2026-11-14.md](tool_checks_2026-11-14.md) | Gemini and NotebookLM outputs | claims accepted and rejected |

## What the literature supports, in one place
- Retrieval does not remove legal hallucination: 17% to 33% for commercial tools (Magesh), 8% to 29% of claims on Canadian case law (Zhao).
- Models are weakest on jurisdiction: errors vary by place and court level (Dahl, Curran), and models return another jurisdiction's real value (Feng). Zhao records an answer that moved a BC decision to Yukon.
- No published study compares resolving jurisdiction in code with letting the model decide. JurisEngine's case rests on these failure modes and on its own CI probes, with the number of probes stated.
- Temperature 0 does not make a hosted model repeatable (Atil). In JurisEngine the facts, numbers and citations are fixed by code; only the sentence wording of `llm_phrased` can vary, and the validator rejects any version that changes a number or citation.
- `notebook_deep_research_2026-11-14.md`: the notebook's web Deep Research report; no architecture change, unadopted claims listed.
