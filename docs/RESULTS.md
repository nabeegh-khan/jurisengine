# Results

The full results tables, moved here from the README on 3 Dec 2026 (DESIGN 6.15). Each figure is pinned to its committed run by `tests/test_headline_metrics.py` and `tests/test_results_tables.py`.

Headline metrics (17 Nov 2026; definitions, sources and limits in [docs/EVAL.md](EVAL.md#headline-metrics-17-nov-2026)):

| Metric | Value (n) | Definition |
|---|---|---|
| Jurisdiction precision | 27,918 of 27,918 (100.00%) served citations; question level: 0 of 3,132 distinct paired questions contaminated, bound under 0.096% | Served citations in the jurisdiction the question's facts resolve to, over all served citations |
| Audit pass rate | 220 of 220 (100.00%) served answers: evaluation 27 of 27 (n=40), probes 16 of 16 (n=31), b-public 177 of 177 (n=257) | Served answers passing the seven checks of DESIGN 6.14 (the validator's checks, plus cross-jurisdiction), re-applied by the harness to the text the validator read: a consistency audit |
| Deterministic yield | 110 of 110 (100.00%) asks: 11 questions x 10 asks on the live page, page commit 91337f0, 17 Nov 2026 (99 of 99 repeats); generator per question: llm_phrased 7, extractive 0, none 4 | Asks whose answer JSON (trace id and timings removed, keys sorted) is byte for byte the question's first HTTP 200 answer; a non-200 ask is not identical |
| Probabilistic drift | 0 of 110 (0.00%) asks | 1 minus deterministic yield, same run |

The table below: our own runs on main at commit `08fb564` (15 Nov 2026), except the rows marked "16 Nov run", which quote the committed reports under `data/eval_runs/2026-11-16-*`: in-memory adapter, extractive generator (no model call), as of 2026-11-12. On the public question set B-public, 257 questions (193 expected answers, 64 expected refusals): 177 answered correctly, 64 refused correctly, 16 refused wrongly, 0 answered wrongly.

| Metric | Result (n) |
|---|---|
| Contamination (a served citation from another jurisdiction) | 0 of 3,132 distinct paired questions (3,672 questions in all, asked in 9,306 question-and-jurisdiction pairs; 0 of 27,918 served citations; 16 Nov run, `data/eval_runs/2026-11-16-distinct`): rule-of-three bound under 0.096%, Wilson 95% 0.00% to 0.12%, if each distinct paired question were an independent trial (the deterministic pipeline drew 232 distinct served-citation sets per home). With the jurisdiction filter and citation validator off on the same set: 3,008 of 3,132 paired questions contaminated (95.3% to 96.7%), so the test can fail. B-public: 0 (244 paired rows) |
| Citation resolution (every cited section exists in the loaded law) | 1.00 (530 citations) |
| Citation accuracy (answers citing an expected section) | 0.92 (193) |
| Refusal calibration | recall 1.00 (64 expected refusals); precision 0.80 (80 refusals), **below its 0.90 threshold**: all 16 wrong refusals are notice-of-termination wordings |
| Refusals at scale (16 Nov run, rerun 17 Nov with New Brunswick loaded; 1,528 generated cases in five kinds, expected codes computed from the data; 166 answerable controls) | recall 1,524 of 1,528 (0.993 to 0.999); precision 1,524 of 1,532 (0.990 to 0.997). A false premise about an entitlement and "not yet in force" have no case: they are not measured |
| Error replay at scale (16 Nov run; from the 25 logged mistakes and their mutations) | 507 of 507 wrong responses scored wrong (0.992 to 1.000); 25 of 25 right ones scored right (0.867 to 1.000); 100 of 100 replays through the pipeline (0.963 to 1.000). Only the 100 run the pipeline, over 25 requests |

Definitions, the full tables and their limits: [docs/EVAL.md](EVAL.md). Reproduce them: [docs/REPRODUCE.md](REPRODUCE.md).
