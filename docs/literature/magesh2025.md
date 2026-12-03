# Magesh, Surani, Dahl, Suzgun, Manning, Ho (2025)

*Hallucination-Free? Assessing the Reliability of Leading AI Legal Research Tools.* Journal of Empirical Legal Studies 22(2):216-242. doi 10.1111/jels.12413. Open access.

Read: abstract and results (Figure 4 discussion), from the author PDF.

Findings
- First preregistered evaluation of RAG-based proprietary legal research tools; over 200 open-ended queries in four groups: general research, jurisdiction or time-specific, false premise, factual recall.
- Lexis+ AI and Ask Practical Law AI hallucinate between 17% and 33% of the time; Westlaw AI-Assisted Research hallucinates nearly twice as often as the others.
- Accurate (correct and grounded): Lexis+ AI 65%, Westlaw 41% to 42%, Practical Law AI 19%. Practical Law AI gives incomplete answers on over 60% of queries.
- Two kinds of hallucination: incorrect, and misgrounded (the law is stated correctly but the cited source does not support it).
- Tools tested: Lexis+ AI, Westlaw AI-Assisted Research, Ask Practical Law AI, GPT-4 as a baseline. Blue J and other tools were not tested.

Limits: US law; tools as of the 2024 test date.

For JurisEngine: the misgrounded category is what the citation validator checks (a cited ID must be in the gated set and support the sentence). The 17% to 33% figure is the evidence that retrieval alone does not solve the problem.

## Failure typology, sections 3.2 and 6.2 (16 Nov 2026)

Read in full: section 3.2 "Limitations of RAG" and section 6.2 "Hallucinations Can Be Insidious" (Tables 3, 4 and 5 with it), from the arXiv version, arXiv 2405.20362 (read 16 Nov 2026). One item, false premises, also draws on sections 6.1 and 6.3, and says so. Paraphrased; no quote is longer than 15 words.

| # | Failure | Where in the paper | What the paper says |
|---|---|---|---|
| M1 | Retrieval ranked by text similarity, not legal applicability | 3.2, second point | Retrieval systems rank by text similarity; text that only seems relevant distracts; relevance in law is "not based on text alone". |
| M2 | Inapplicable or superseded authority | 3.2, second point; 6.2, order of authority and misunderstanding holdings | The rule differs by jurisdiction and period; similar text in the right place may still not apply if a special condition is unmet; Table 4 row 2 (order of authority) presents an overruled case as good law, and row 3 (misunderstanding holdings) a struck-down statute. |
| M3 | Misread holdings | 6.2, misunderstanding holdings | Summaries that state the opposite of a case's holding (Table 3 rows 1, 4 to 6; Table 4 row 3). |
| M4 | Confused legal actors | 6.2, distinguishing between legal actors | A litigant's argument or action attributed to the court (Table 3 rows 8 and 10). |
| M5 | Order of authority ignored | 6.2, respecting the order of authority | Holdings swapped between court levels; a panel's holding given to the en banc court that overruled it. |
| M6 | Fabricated provisions | 6.2, fabrications | A rule of procedure said to state something its text does not contain (Table 3 row 3). |
| M7 | False premises | 3.2 (the fictional-judge example); 6.1 and 6.3 ("Sycophancy") | In 3.2 a tool names an opinion by a judge who never served (the paper notes a later sentence contradicts the premise). In 6.1 accuracy was highest on the false-premise group; in 6.3 Lexis+ AI, Westlaw's AI-assisted research and GPT-4 were "quite capable" on those queries and often corrected them. |
| M8 | Jurisdiction and time confusion | 3.2, second point | The applicable rule may differ across jurisdictions and periods; retrieval needs non-textual elements. |
| M9 | Citations possibly added after generation | 6.2, order of authority, last paragraph | The authors suspect one system adds citations in a second pass and suppresses flagged cases, leaving claims unverifiable. |

Each item's JurisEngine control, or the stated limit, is in DESIGN_MAP.md, "Magesh et al. typology, mapped".
