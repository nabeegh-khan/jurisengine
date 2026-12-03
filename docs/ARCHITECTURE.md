# Architecture as built

Written 13 Nov 2026 from the code on main (a473ed1) and brought up to date with main at b7a14dc the same evening (after #112 merged), not from the design's intentions. Section numbers point to docs/DESIGN.md. Module paths are under `src/jurisengine/`.

## One stage, not two

The answer path is one retrieval stage followed by quotation. There is no gather-then-select design.

1. `retrieve` asks the storage adapter for provisions of the governing jurisdiction that are in force on the as-of date (D1), ranked by full-text score. A provision counts as support only when it shares at least two content words with the question (`MIN_SCORE`), or, for a question routed by a term pair, every content word of the pair's English term, which is then the query (5.13). At most five are kept (`TOP_K`; the Postgres query has no `LIMIT`, the cut is made in Python):
   - the Postgres adapter filters in the SQL `WHERE` clause and ranks with `ts_rank`;
   - the in-memory adapter filters the same way and ranks with BM25.
   The topic rules, term pairs and retrieval terms see the question folded: lower case, accents and invisible format characters removed (5.5, 5.17); the stated-role check removes format characters, case-folds and turns the typographic apostrophe into a straight one, without removing accents.
2. When the question's topic cell is confirmed and the full-text search found support, the cell's own provisions are placed first (the topic-cell pin, 5.5).
3. The extractive generator quotes the first three provisions of that list, in that order (`service/generator.py`, `hits[:3]`).

No second scorer re-ranks or selects from a wider candidate set. A model is called on this path only when the key is set, and then only to phrase one to three sentences about the sections already chosen (DESIGN 5.23); it never ranks, selects or cites.

## Components

```mermaid
flowchart LR
  subgraph Clients
    page["Demo page (browser)<br/>web/page.html"]
    cli["Command line<br/>service/cli.py, demo/"]
  end
  subgraph Host["Host: Vercel function, region yul1 (D12)"]
    api["FastAPI app<br/>app.py -> web/deployed.py, web/app.py<br/>POST /api/answer, GET /api/records,<br/>GET /api/trace/{id}, GET /api/version"]
  end
  subgraph Pipeline["Answer pipeline: service/pipeline.py (section 5)"]
    resolver["Resolver<br/>resolver.py, scope_rules.py, facts.py<br/>(D6, 5.1)"]
    coverage["Coverage and consolidation window<br/>(D8, 5.8)"]
    topic["Named sections, topic gate, cells and exemptions<br/>named_sections.py, topics.py, term_path.py,<br/>concepts.py, exemptions.py<br/>(5.5 to 5.7, 5.13, 5.15, 5.16, 5.18)"]
    retrieve["Retrieve, D1 filter inside the query,<br/>plus topic-cell pin<br/>(D1, D9, 5.5)"]
    extract["Extractive generator: quote top three<br/>generator.py (D9)"]
    validator["Citation validator<br/>validator.py: ids, jurisdiction, in force,<br/>quotes, numbers (D3)"]
  end
  subgraph Ports["Storage adapters (Ports)"]
    pgports["Postgres adapter<br/>pg_ports.py (ts_rank)"]
    memports["In-memory adapter<br/>memory_ports.py (BM25)"]
  end
  subgraph DB["Postgres (Supabase, ca-central-1) (D11)"]
    corpus[("Corpus and seed tables<br/>instrument, section, section_text,<br/>topic_cell, person, employer, ...")]
    traces[("answer_trace<br/>append-only")]
  end
  fixtures["Statute fixtures and seed CSVs<br/>data/corpus, data/seed"]
  loader["Loader<br/>load/ (one transaction)"]
  checks["Integrity checks<br/>checks/ (section 4)"]
  harness["Evaluation harness<br/>harness/ (section 6)"]
  ci["CI: GitHub Actions<br/>ci.yml: checks, tests, load, database checks,<br/>evaluation and probe runs and harness on both adapters"]
  deploy["deploy.yml: gate, build, scan,<br/>deploy, version check (5.12)"]

  page --> api
  cli --> resolver
  api --> resolver --> coverage --> topic --> retrieve --> extract --> validator
  retrieve --> pgports
  retrieve --> memports
  resolver --> pgports
  pgports --> corpus
  api --> traces
  cli --> traces
  fixtures --> loader --> corpus
  fixtures --> memports
  fixtures --> checks
  cli --> harness
  ci --> checks
  ci --> harness
  ci --> deploy --> Host
```

What each box is:
- **Resolver.** Decides the governing jurisdiction from the employment record (place of work, federal character), not from the question's wording. When the record leaves it unknown, the question is refused JURISDICTION_UNRESOLVED and the refusal asks for the missing fact.
- **Filter.** Not a separate step: it is the `WHERE` clause of the retrieval query (`s.jurisdiction = ...` and `in_force_on(...)` in `pg_ports.py`), and the same condition in the in-memory adapter. The topic-cell pin passes the same filter.
- **Extraction.** Template quotation of the provision text, with no rewriting.
- **Citation validator.** A cited id that is not among the retrieved provisions, belongs to another jurisdiction, is not in force, or whose quoted text or numbers are not in the source makes the whole answer a CITATION_INVALID refusal.
- **Corpus.** Loaded once by the loader from the fixture files. The deployed function reads it through a role that may only read the corpus and append traces (5.12).
- **Harness.** Reads a run file of responses and scores them (section 6).
- **CI.** In order: the integrity checks (including `check_corpus`, section 4 check 7); the test suite; the evaluation set and the probe set on the in-memory adapter (probe-set checks, run, harness); then it loads a Postgres service container, runs the database-mode checks, and the evaluation set and the probe set through the Postgres adapter and the harness. Hard gates fail the build at each harness step.

## One request, the deployed path

```mermaid
sequenceDiagram
  participant B as Browser
  participant A as FastAPI (web/app.py)
  participant P as Pipeline (service/pipeline.py)
  participant G as Postgres adapter (pg_ports.py)
  participant D as Postgres
  B->>A: POST /api/answer {question, record_id | location}
  A->>P: Request(question, person, employer, as_of) from a record, or with the jurisdiction from a typed location (no resolver facts)
  P->>G: facts(person, employer)
  G->>D: employment events, locations, residence
  P->>P: resolve jurisdiction (5.1), then refuse JURISDICTION_UNRESOLVED if unknown
  P->>G: instruments(jurisdiction)
  P->>P: coverage (NOT_COVERED) and consolidation window (OUTSIDE_CONSOLIDATION)
  P->>G: lookup(instrument:sN) for each section the question names, then NO_SUPPORT naming it if absent (5.15)
  P->>P: topic gate: no topic gives NO_SUPPORT, with the several-topics text when two topics match (5.5, 5.16)
  P->>G: cell_status(topic, jurisdiction), concept_scope(topic, jurisdiction)
  P->>P: no read cell here gives NOT_COVERED naming the governing instrument, or NO_SUPPORT (5.18)
  P->>P: not_applicable cell gives NOT_APPLICABLE or the sibling topic's answer with an absent line (5.6)
  P->>P: stated role (5.7) or record role (5.10) excluded gives NOT_APPLICABLE
  P->>G: retrieve(question or term, jurisdiction, as_of): ts_rank, D1 filter in WHERE, support rule, top 5
  G->>D: full-text query
  P->>G: exists_out_of_force(...) when nothing is found, then NOT_IN_FORCE or NO_SUPPORT
  P->>G: cell_sections(topic, jurisdiction, as_of) when the cell is confirmed
  P->>P: extractive generator: quote the first three
  P->>G: lookup(section id) for each citation
  P->>P: validate ids, jurisdiction, in force, quotes, numbers (D3), then refuse CITATION_INVALID on any problem
  P-->>A: Outcome (answer or refusal with reason code, citations, trace)
  A->>D: INSERT answer_trace (trace id, request, outcome)
  A-->>B: JSON outcome (answer or refusal, citations, trace, timings), trace id, and the amount computed from the cited text outside the validated answer (5.10)
```

## Where this differs from what a reader might expect

- **No vectors.** Retrieval is full-text only (D9). The schema installs pgvector and `section_text` has an `embedding` column, but the column is left empty and is never queried.
- **A model only phrases, and only with a key.** The default generator is template quotation. With `OPENROUTER_API_KEY` set, `llm_phrased` (DESIGN 5.23) adds one to three plain sentences around the same quoted, code-cited sections; every reply is checked and any failure serves the extractive answer. The spending stop (`sim/budget.py`) is checked before each call; `sim/` also keeps a deterministic stub variant generator.
- **The topic gate.** A question the topic rules do not place in exactly one topic is refused before retrieval (5.5), and a topic with no read cell in the resolved jurisdiction is refused too, naming the governing instrument when the concept table has it (5.18). So ranking never decides whether an answer is given, only which provisions follow the pinned ones.
