# JurisEngine

**Jurisdiction, engineered.** Employment-standards answers for Canadian workers and employers, from the statute that actually applies, in force on the date asked, with every section cited. Not legal advice.

Built in five days of part-time work (12 to 17 Nov 2026) for the Vector Institute FastLane Machine Learning Associate (Winter 2027) shortlist, presented to an industry partner. Code AI-assisted; design and analysis my own.

A screen recording of the page is not in the repository yet. The page can be run locally (see [Run it locally](#run-it-locally)).

## In 60 seconds

You give one question and a work location, for example "How much overtime do I get?" for a worker in Alberta, on a date.

1. **The code resolves the jurisdiction before any retrieval.** Each statute's own scope rule is applied to the facts. Retrieval can then only see that jurisdiction's sections that were in force on the date asked.
2. **You get a cited answer or a coded refusal.** Every answer cites its sections and shows the overtime computed in code. When the facts do not settle the jurisdiction, or the law is not loaded, you get a refusal with a code and a reason (`NOT_COVERED` for a jurisdiction whose text is not in the corpus), not a guess.
3. **A validator checks every citation, quote and number** before anything is shown. A citation outside the gate, a quote the statute does not contain, or a number the cited section does not support turns the answer into a refusal or the plain extractive answer.

Measured results, each with its n, are in [Results](#results). They are on a small, synthetic and self-built question set, and the page lists what they do not show.

## Stack

Python 3.12, FastAPI, Postgres 17 with pgvector (psycopg), BM25 full-text search fused with dense vectors, OpenRouter for the optional model phrasing and the embeddings, pytest, GitHub Actions. The hosted demo used Vercel Functions and Supabase; it is not kept running, so no live URL is listed.

## Run it locally

No API key and no Docker are needed for the first three steps: every run there uses the extractive generator and the in-memory adapter. Full commands for Windows PowerShell and bash are in [docs/REPRODUCE.md](docs/REPRODUCE.md).

1. Install (Python 3.12): `python -m pip install -e ".[test,web,local]"`
2. Check the corpus and seed: `python -m jurisengine.checks --fixtures data/corpus --seed data/seed --locales locales --terms data/terms/term_pair.csv --as-of 2026-11-12`
3. Evaluate: `python -m jurisengine.harness --run run.jsonl --fixtures data/corpus --seed data/seed --adapter in-memory`, then `python -m pytest`.
4. The page: it is a FastAPI app (`jurisengine.web.app.create_app`; no one-line launcher is committed). Serve it with uvicorn:

```
import uvicorn
from pathlib import Path
from jurisengine.web.app import create_app
uvicorn.run(create_app("memory", Path("data/corpus"), Path("data/seed"), Path("data/demo/employees.json")), port=8077)
```

Save that as `serve.py` at the repository root and run `python serve.py` with `PYTHONPATH=src` if the package is not installed (checked on 2 Dec 2026: the page answers on http://127.0.0.1:8077/). To have a model phrase the answers, set your own `OPENROUTER_API_KEY` first; without it the page serves the extractive answer. The validator checks the model's text either way.

## Limits

- **Corpus scope.** Ontario, British Columbia, Alberta, New Brunswick and the federal Canada Labour Code (Part III), employment standards only, as of 12 Nov 2026 (New Brunswick 17 Nov). A Yukon load is in an open pull request and is not part of this version.
- **`NOT_COVERED`.** Quebec, Prince Edward Island, Nova Scotia, Manitoba, Saskatchewan, Newfoundland and Labrador, the Northwest Territories and Nunavut are known jurisdictions whose text is not stored, because their reuse terms were not clearly open for storing (register: [docs/CORPUS.md](docs/CORPUS.md)). Questions for them are refused with `NOT_COVERED` and no citation.
- **Not built.** There is no false-premise check, and "not yet in force" has no measured case ([docs/literature/DESIGN_MAP.md](docs/literature/DESIGN_MAP.md)).
- **Evidence is small and self-built.** The question sets are written for this project, the worker records are synthetic, and one refusal-precision figure is below its own threshold (see the results tables). Treat the results as a test of the design, not as a measure of legal accuracy.
- **Not legal advice.** The statute text is not an official version of the law.

## The problem

The same week of work can owe different overtime in different provinces. One 46-hour week with no day over eight hours owes 2 hours of overtime in Ontario and Alberta and 6 in British Columbia. Getting it wrong is expensive: an unpaid-overtime class action against CIBC, covering about 31,000 employees, settled for $153 million (*Fresco v. Canadian Imperial Bank of Commerce*; fee appeal 2024 ONCA 628).

Language models, including retrieval-augmented ones, are unreliable at exactly the steps this needs:

- **Even the paid legal tools get it wrong.** A preregistered Stanford and Yale evaluation found commercial legal research tools from LexisNexis and Thomson Reuters gave misleading or false answers to 17% to 33% of questions (Magesh et al., *Journal of Empirical Legal Studies* 22(2), 2025).
- **Having the right documents is not enough.** On Canadian case law, at least one generated claim in five was not supported by the documents the system was given (Zhao et al., CanLegalRAGBench, NLLP 2026). Across eight legal RAG systems, even the best-performing systems put an unsupported or contradicted claim in about one answer in five on GDPR questions, against under 10% on French civil-law questions (Das et al., 2026).
- **Right rule, wrong jurisdiction.** Given the same facts under three legal systems, GPT-5.6 chose the correct set of conclusions 98% of the time but assigned each conclusion to the right jurisdiction only 44% of the time (Yang et al., CrossLex, 2026). Errors rise in less prominent courts and jurisdictions (Dahl et al., *Journal of Legal Analysis* 16(1), 2024).
- **Right law, wrong date.** Retrieval over a current-only corpus cannot return an earlier version of a provision, and in a French tax benchmark it answered confidently from the current text; selecting the version in force on the asked date lifted accuracy from 2.7% to 98.3% on questions chosen so the current text gives the wrong answer (Cymbler et al., 2026). In German statutes, date-filtered retrieval lifted Claude Sonnet 3.7 from 24% with no retrieval to 87% on questions about amendments made after its training cutoff (Prior et al., ICAIL 2026).
- **Today's law applied to yesterday's facts.** Nine current models, including GPT-5.4, Claude Opus 4.6 and Gemini 3.1 Pro, scored below 0.25 on Chinese civil cases governed by the statutes in force before a 2021 codification, against above 0.70 on cases under the new Code; most errors applied the current law to past facts (Huang et al., 2026).
- **Checking citations with a model is not enough.** Given the full court decision, models still marked 15% of unsupported legal claims as supported, and fabricated but plausible citations were the hardest case (Demir and Canbaz, ICAIL 2026).
- **Wrong numbers.** Models make arithmetic errors; one widely used model added two short decimals correctly only about 90% of the time (Yang et al., *Number Cookbook*, ICLR 2025).
- **In practice.** New York City's MyCity chatbot, built on the city's own business pages, told employers "Yes, you can take a cut of your worker's tips." The city added a disclaimer, and in February 2026 took the bot down (The Markup, 2024 and 2026).

Legal hallucination is not only invented cases. It is a claim attached to authority that does not apply: wrong jurisdiction, wrong date, or a real section that does not say what the answer claims (Taranukhin and Shwartz, ICML 2026).

## What JurisEngine does, in four steps

1. **Decides the jurisdiction in code, before any search.** Each statute's own scope rule is applied to the facts of the employment. If the facts do not settle it, the answer is a refusal that names the missing fact, or shows each law checked and why it was set aside.
2. **Retrieves behind a gate.** A filter on every retrieval query (an SQL `WHERE` clause on Postgres; the same rule in the in-memory adapter) admits only sections of that jurisdiction in force on the date asked.
3. **Computes in code.** The overtime amount is computed from the cited thresholds and shown beside the answer; the model does no arithmetic.
4. **Lets the model phrase, then checks it.** The model's one job is a plain-language sentence over the sections it was handed. A validator rejects any answer that cites a section outside the gate, quotes text the statute does not contain, or states a number the cited section does not support. When a check fails, the user gets a refusal with its reason, or the plain extractive answer if only the model's phrasing failed, not a guess.

Which paper motivated which constraint, the code that implements it and the test that enforces it in CI: [docs/literature/DESIGN_MAP.md](docs/literature/DESIGN_MAP.md). What is not yet built is listed there too: there is no false-premise check today.

## Try it

The page runs locally with synthetic worker records (see [Run it locally](#run-it-locally)). The hosted demo of 17 Nov 2026 is not kept running. How to use the page: [docs/USER_GUIDE.md](docs/USER_GUIDE.md).

## Results

Headline metrics (17 Nov 2026; definitions, sources and limits in [docs/EVAL.md](docs/EVAL.md#headline-metrics-17-nov-2026)):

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

Definitions, the full tables and their limits: [docs/EVAL.md](docs/EVAL.md). Reproduce them: [docs/REPRODUCE.md](docs/REPRODUCE.md).

## More

- Design and decisions: [docs/DESIGN.md](docs/DESIGN.md), [docs/DECISIONS.md](docs/DECISIONS.md), [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
- Corpus, sources, dates and licences: [docs/CORPUS.md](docs/CORPUS.md). Quebec and Prince Edward Island are known jurisdictions whose text is not ingested until reuse is authorised (DESIGN D8); a Quebec worker's question is refused `NOT_COVERED`.
- Overtime over a period from an hours record or from shift records (command-line tools): [docs/REPRODUCE.md](docs/REPRODUCE.md#other-command-line-tools).

## Sources and licences

Statute text used by this project is not an official version of the law.

- Ontario: © King's Printer for Ontario, 2000 (Employment Standards Act, 2000; each further Ontario instrument carries its own year of first publication). Reproduced under the King's Printer's policy on legal materials; not an official version.
- British Columbia: These materials contain information that has been derived from information originally made available by the Province of British Columbia at: http://www.bclaws.gov.bc.ca and this information is being used in accordance with the King's Printer Licence – British Columbia available at: https://www.bclaws.gov.bc.ca/standards/Licence.html. They have not, however, been produced in affiliation with, or with the endorsement of, the Province of British Columbia and THESE MATERIALS ARE NOT AN OFFICIAL VERSION.
- Alberta: © Alberta King's Printer, 2000. Not an official version.
- New Brunswick: The Crown in right of the Province of New Brunswick retains title to all rights, including copyright, in New Brunswick Acts and regulations and assumes no responsibility for the accuracy, reliability or currency of this unofficial reproduction or any materials derived therefrom. The official New Brunswick Acts and regulations can be found on the Province's website: [Acts and Regulations - Attorney General](https://www2.gnb.ca/content/gnb/en/departments/public-safety/attorney-general/content/acts_regulations.html). Not an official version, and not produced with the endorsement of, or in affiliation with, the Province of New Brunswick.
- Canada: reproduced under the Reproduction of Federal Law Order (SI/97-5); not an official version.
