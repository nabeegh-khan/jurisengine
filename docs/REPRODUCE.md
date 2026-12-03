# Reproduce: install, load, test, evaluate

Every command runs from the repository root. Each step is given for Windows PowerShell 5.1 and for bash (Linux, macOS, or Git Bash on Windows). PowerShell commands go one per line; after a command that must succeed, check `$LASTEXITCODE` (0 is success). No step calls a language model: every run here uses the extractive generator, so nothing is charged and no API key is needed.

Needs: Python 3.12 (the version CI uses; the `local` extra's pgserver 0.1.4 publishes wheels for Python 3.9 to 3.12 only, PyPI, read 15 Nov 2026), and Git. A Postgres server is optional: the evaluation runs on the in-memory adapter, and `python -m pytest` starts its own embedded Postgres (pgserver, from the `local` extra) for the tests marked `db` unless `JRAG_DATABASE_URL` names a local server (step 4 shows how to skip them).

## 1. Install

PowerShell:

```
git clone https://github.com/nabeegh-khan/jurisengine.git
cd jurisengine
py -3.12 -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[test,web,local]"
```

bash:

```
git clone https://github.com/nabeegh-khan/jurisengine.git
cd jurisengine
python3.12 -m venv .venv         # Git Bash on Windows: py -3.12 -m venv .venv
source .venv/bin/activate          # Git Bash on Windows: source .venv/Scripts/activate
python -m pip install -e ".[test,web,local]"
```

Extras: `test` (pytest), `web` (uvicorn and httpx; the page tests use httpx's test client), `local` (pgserver, an embedded Postgres with pgvector). Versions are pinned in `pyproject.toml`.

## 2. Check the corpus and seed

The integrity checks (DESIGN section 4) read the statute files, the seed and the locale files, and print one line per check. Same command in both shells:

```
python -m jurisengine.checks --fixtures data/corpus --seed data/seed --locales locales --terms data/terms/term_pair.csv --as-of 2026-11-12
```

## 3. Load the corpus into Postgres

Choose one.

**a. Embedded Postgres (no install, no Docker).** Starts a server in a new folder next to the repository (outside it, so git never sees it), applies `db/schema.sql`, loads the four statutes and the seed in one transaction, prints the connection string, and keeps running until you press Enter. Run it in its own terminal, with the virtual environment active:

```
python -m jurisengine.devdb ../jurisengine-pgdata --fixtures data/corpus --seed data/seed
```

Copy the `postgresql://...` line it prints. In the terminal you will use for the next steps:

PowerShell:

```
$env:JRAG_DATABASE_URL="<the printed postgresql:// line>"
```

bash:

```
export JRAG_DATABASE_URL="<the printed postgresql:// line>"
```

A second start on the same folder reuses the loaded data; to reload, delete `../jurisengine-pgdata` or use a new folder. To stop the server, press Enter in its terminal.

**b. Your own Postgres 17 with pgvector** (CI uses the image `pgvector/pgvector:0.8.7-pg17-bookworm`). Set `JRAG_DATABASE_URL` to its connection string as above, then load:

```
python -m jurisengine.load --fixtures data/corpus --seed data/seed
```

The connection string is read only from `JRAG_DATABASE_URL` and is never printed. (Option a was run for this guide on 15 Nov 2026; option b is what CI runs on every pull request.)

Then, either way, check the loaded database and answer the 40 evaluation questions through Postgres:

```
python -m jurisengine.checks --database --locales locales --as-of 2026-11-12
python -m jurisengine.service.cli run --adapter postgres --seed data/seed --as-of 2026-11-12 --out run-postgres.jsonl
python -m jurisengine.harness --run run-postgres.jsonl --fixtures data/corpus --seed data/seed --adapter postgres
```

## 4. Run the tests

```
python -m pytest
```

Tests marked `db` need Postgres. They use `JRAG_DATABASE_URL` only when it names a server on this machine (never a hosted database); otherwise they start pgserver themselves. To skip them:

```
python -m pytest -m "not db"
```

The full suite is about 2,700 tests; CI runs it on every pull request, and on a laptop with little free memory a single file is the better check. To run one file, name it, for example `python -m pytest tests/service/test_validator.py`.

## 5. Get the numbers in docs/EVAL.md

All runs below: in-memory adapter, extractive generator, as of 2026-11-12. The results quoted in the README are from main at commit `08fb564`; check out that commit (`git checkout 08fb564`) to reproduce them exactly. Later commits may move them, and EVAL.md records each refresh.

**The 40 evaluation questions** (what CI gates on):

```
python -m jurisengine.service.cli run --fixtures data/corpus --seed data/seed --as-of 2026-11-12 --out run.jsonl
python -m jurisengine.harness --run run.jsonl --fixtures data/corpus --seed data/seed --adapter in-memory
```

**B-public, 257 questions** (outcomes, citation resolution and accuracy, refusal precision and recall):

```
python -m jurisengine.service.cli run --fixtures data/corpus --seed data/seed --questions data/public --as-of 2026-11-12 --out public_run.jsonl
python -m jurisengine.harness --run public_run.jsonl --fixtures data/corpus --seed data/seed --questions data/public --adapter in-memory
```

The harness prints one `PASS`, `FAIL`, `INFO` or `SKIP` line per metric and slice (overall, per jurisdiction, per topic), scored metrics with their threshold and n. On this set it prints `FAIL refusal_precision overall: 0.80 (threshold 0.90, n=80)`: that is the known weakness, not a broken run. The exit code is non-zero only when a hard gate fails (DESIGN D7); this run exits 0.

**Paired probes, contamination** (3,486 probes; about two minutes on a laptop). The last argument is the repository root:

```
python -m jurisengine.harness.paired .
```

**Ablation: what the jurisdiction filter buys** (configuration B is the filter off, D the full pipeline). PowerShell:

```
$fx = (Get-ChildItem data\corpus\*.txt).FullName
python -m jurisengine.harness.ablation --fixtures $fx --seed data\seed --config B --as-of 2026-11-12
python -m jurisengine.harness.ablation --fixtures $fx --seed data\seed --config D --as-of 2026-11-12
python -m jurisengine.harness.ablation --fixtures $fx --seed data\seed --questions data\probes --config B --as-of 2026-11-12
python -m jurisengine.harness.ablation --fixtures $fx --seed data\seed --questions data\probes --config D --as-of 2026-11-12
```

bash:

```
python -m jurisengine.harness.ablation --fixtures data/corpus/*.txt --seed data/seed --config B --as-of 2026-11-12
python -m jurisengine.harness.ablation --fixtures data/corpus/*.txt --seed data/seed --config D --as-of 2026-11-12
python -m jurisengine.harness.ablation --fixtures data/corpus/*.txt --seed data/seed --questions data/probes --config B --as-of 2026-11-12
python -m jurisengine.harness.ablation --fixtures data/corpus/*.txt --seed data/seed --questions data/probes --config D --as-of 2026-11-12
```

The page's tests (`tests/web`) run in step 4. To serve the page locally over the in-memory adapter with synthetic records, use the short script in the README ([Run it locally](../README.md#run-it-locally)); how to use the page: [USER_GUIDE.md](USER_GUIDE.md). The hosted app of 17 Nov 2026 is not kept running; it required an SSL connection to its database.

## Other command-line tools

Overtime over a period from an hours record (DESIGN 5.20): one line per statutory week with its citation, the total, the weeks it could not compute, and the claimed hours against the hours the statute requires.

```
python -m jurisengine.period data/period/priya_october.json
python -m jurisengine.period data/period/priya_october.json --json
```

The same calculation from shift records (DESIGN 5.21): synthetic CSV files (shifts with UTC offsets, effective-dated attributes, locations with IANA time zones) and a request.

```
python -m jurisengine.shifts data/shifts data/shifts/requests/priya_october.json
python -m jurisengine.shifts data/shifts data/shifts/requests/priya_october.json --json
```
