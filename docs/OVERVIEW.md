# Overview

The longer introduction, moved here from the README on 3 Dec 2026 (DESIGN 6.15).

Built in five days of part-time work (12 to 17 Nov 2026) for the Vector Institute FastLane Machine Learning Associate (Winter 2027) shortlist, presented to an industry partner. Code AI-assisted; design and analysis my own.

## In 60 seconds

You give one question and a work location, for example "How much overtime do I get?" for a worker in Alberta, on a date.

1. **The code resolves the jurisdiction before any retrieval.** Each statute's own scope rule is applied to the facts. Retrieval can then only see that jurisdiction's sections that were in force on the date asked.
2. **You get a cited answer or a coded refusal.** Every answer cites its sections and shows the overtime computed in code. When the facts do not settle the jurisdiction, or the law is not loaded, you get a refusal with a code and a reason (`NOT_COVERED` for a jurisdiction whose text is not in the corpus), not a guess.
3. **A validator checks every citation, quote and number** before anything is shown. A citation outside the gate, a quote the statute does not contain, or a number the cited section does not support turns the answer into a refusal or the plain extractive answer.

Measured results, each with its n, are in [Results](RESULTS.md). They are on a small, synthetic and self-built question set, and [docs/EVAL.md](EVAL.md) says what they do not show.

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

Which paper motivated which constraint, the code that implements it and the test that enforces it in CI: [docs/literature/DESIGN_MAP.md](literature/DESIGN_MAP.md). What is not yet built is listed there too: there is no false-premise check today.

## Stack

Python 3.12, FastAPI, Postgres 17 with pgvector (psycopg), BM25 full-text search fused with dense vectors, OpenRouter for the optional model phrasing and the embeddings, pytest, GitHub Actions. The hosted demo used Vercel Functions and Supabase; it is not kept running, so no live URL is listed.

## Run the page locally

No API key and no Docker are needed for the first three steps: every run there uses the extractive generator and the in-memory adapter. Full commands for Windows PowerShell and bash are in [docs/REPRODUCE.md](REPRODUCE.md).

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
