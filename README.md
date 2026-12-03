# JurisEngine

**Jurisdiction, engineered.** JurisEngine answers employment-standards questions for Canadian workers and employers from the statute that actually applies, in force on the date asked, with every section cited. When the facts do not settle which law applies, or that law is not loaded, it refuses with a reason code instead of guessing.

![Architecture: a FastAPI app runs one pipeline (resolver, filtered retrieval, generator, validator) over Postgres with pgvector or an in-memory adapter; statute fixtures are loaded in one transaction; CI runs checks, tests and the evaluation harness](https://raw.githubusercontent.com/nabeegh-khan/jurisengine/main/docs/img/architecture.png)

![Request path: the question and work location go to a resolver that decides the jurisdiction in code; retrieval sees only that jurisdiction's sections in force on the date; the validator checks every citation, quote and number; the reader gets a cited answer, a refusal with a code, or the plain extractive answer when only the model phrasing fails](https://raw.githubusercontent.com/nabeegh-khan/jurisengine/main/docs/img/request-path.png)

## Results

From the committed runs in [docs/EVAL.md](docs/EVAL.md) (synthetic, self-built question sets; full tables in [docs/RESULTS.md](docs/RESULTS.md)):

- **Wrong jurisdiction:** 0 of 3,132 distinct paired questions served another jurisdiction's law. With the jurisdiction filter and validator switched off, 3,008 of 3,132 did, so the test can fail.
- **Validator audit:** 220 of 220 served answers pass all seven validator checks (jurisdiction, in force, quotes, numbers and more), re-applied by the harness (a consistency audit of the validator, not an independent judge).
- **Refusals:** on generated cases, 1,524 of 1,528 expected refusals made (recall); 1,524 of 1,532 refusals were expected (precision).
- **Repeatability:** 110 of 110 asks (11 questions x 10, 17 Nov 2026) on the hosted demo page returned identical answers (trace id and timings removed).

## Run it locally

Python 3.12; no API key or database needed (in-memory adapter, extractive answers). Full steps: [docs/REPRODUCE.md](docs/REPRODUCE.md).

```
python -m pip install -e ".[test,web,local]"
python -m jurisengine.checks --fixtures data/corpus --seed data/seed --locales locales --terms data/terms/term_pair.csv --as-of 2026-11-12
python -m jurisengine.harness --run run.jsonl --fixtures data/corpus --seed data/seed --adapter in-memory
python -m pytest
```

To serve the page, see [docs/OVERVIEW.md](docs/OVERVIEW.md#run-the-page-locally).

## Limits

- **Five jurisdictions, as of 12 Nov 2026** (New Brunswick 17 Nov). Ontario, British Columbia, Alberta, New Brunswick and the federal Canada Labour Code (Part III), employment standards only. Other provinces and territories are refused `NOT_COVERED` ([docs/CORPUS.md](docs/CORPUS.md)).
- **Small, self-built evidence.** Question sets are written for this project and worker records are synthetic; refusal precision on the public set is 0.80, below its 0.90 threshold. A test of the design, not of legal accuracy.
- **Not legal advice.** The statute text is not an official version of the law, and there is no false-premise check.

Built 12 to 17 Nov 2026. Code AI-assisted; design and analysis my own. More: [docs/OVERVIEW.md](docs/OVERVIEW.md) (problem, literature, stack), [docs/DESIGN.md](docs/DESIGN.md), [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/DECISIONS.md](docs/DECISIONS.md), [docs/USER_GUIDE.md](docs/USER_GUIDE.md).

## Sources and licences

Statute text used by this project is not an official version of the law.

- Ontario: © King's Printer for Ontario, 2000 (Employment Standards Act, 2000; each further Ontario instrument carries its own year of first publication). Reproduced under the King's Printer's policy on legal materials; not an official version.
- British Columbia: These materials contain information that has been derived from information originally made available by the Province of British Columbia at: http://www.bclaws.gov.bc.ca and this information is being used in accordance with the King's Printer Licence – British Columbia available at: https://www.bclaws.gov.bc.ca/standards/Licence.html. They have not, however, been produced in affiliation with, or with the endorsement of, the Province of British Columbia and THESE MATERIALS ARE NOT AN OFFICIAL VERSION.
- Alberta: © Alberta King's Printer, 2000. Not an official version.
- New Brunswick: The Crown in right of the Province of New Brunswick retains title to all rights, including copyright, in New Brunswick Acts and regulations and assumes no responsibility for the accuracy, reliability or currency of this unofficial reproduction or any materials derived therefrom. The official New Brunswick Acts and regulations can be found on the Province's website: [Acts and Regulations - Attorney General](https://www2.gnb.ca/content/gnb/en/departments/public-safety/attorney-general/content/acts_regulations.html). Not an official version, and not produced with the endorsement of, or in affiliation with, the Province of New Brunswick.
- Canada: reproduced under the Reproduction of Federal Law Order (SI/97-5); not an official version.
