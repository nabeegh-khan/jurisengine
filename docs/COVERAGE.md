# Unit test coverage

Measured 13 Nov 2026. Both rows below come from one commit, 80f8f05: main at c3a9350 plus the tests this change adds.

Tools: Python 3.12, pytest 9.1.1 (the project's pin), pytest-cov 7.1.0, coverage 7.17.3 and pgserver 0.1.4. The coverage tools are not project dependencies; they were installed in a throwaway environment for this measurement.

Limits of this snapshot:
- It is line coverage only. Branch coverage was not measured.
- CI does not report coverage (`.github/workflows/ci.yml` runs plain pytest), so this file is not kept current automatically.

## Two figures, same code

| Run | Tests | Lines covered | Line coverage |
|---|---|---|---|
| Without a database (pgserver hidden, so the Postgres tests skip) | 1222 passed, 157 skipped | 3118 of 3300 | 94.5% |
| With a local Postgres (pgserver), every test run | 1379 passed | 3243 of 3300 | 98.3% |

The second row is the CI-equivalent figure, because CI also runs the database tests. The first row is what a laptop without Postgres measures. There, the loader, the Postgres adapter and the local-database helper are exercised only by tests that skip.

## Modules under 80% line coverage

Without a database, six modules are under 80%:
- `load/seed.py` 27.0%
- `load/fixtures.py` 41.2%
- `devdb.py` 46.3%
- `service/pg_ports.py` 46.8%
- `load/__main__.py` 48.3%
- `load/__init__.py` 66.7%

With a database, only one is: `devdb.py` at 72.2%. Its untested lines are:
- the interactive command line (`main`, which waits for Enter);
- the clean-up when loading fails.

Every other module is at 86% or more. The next lowest are:
- `demo/cited.py` 86.7%
- `load/__main__.py` 89.7%

## Tests added for the lowest module

At main d5a59a5, before these tests, `demo/__main__.py` was the lowest module with a database run, at 68.3%. Nothing ran two of its paths:
- the `--adapter postgres` path (connect, run the flow, commit the stored traces);
- the database-error branch, which must print only the error's class (D11).

`tests/demo/test_demo_main.py` adds six tests. They need no database: a fake connection stands in for Postgres. They check that:
- the Postgres path runs the flow with the Postgres ports and trace store, then commits, then closes, in that order;
- the event and column files reach the flow, both the defaults and given ones;
- it returns the flow's exit code;
- a psycopg error from the flow prints only `error: database error (OperationalError)` and exits 2;
- a failed connection does the same, without the error's text, which can hold the host and password;
- any other exception is raised, not swallowed.

The module is now at 97.6%. The one line left is the `if __name__ == "__main__"` guard.

Each test was shown to catch a fault. Six mutants of `demo/__main__.py` were each killed:
- commit removed;
- error text printed;
- memory trace store used on Postgres;
- exit 1 instead of 2;
- `raise` replaced by `return 2`;
- event and column files not passed to the flow.

An independent review of this change killed five more:
- language "fr";
- `return 0`;
- stderr changed to stdout;
- the psycopg check removed;
- commit after close.

Before these tests, no test executed the mutated lines (the coverage run at d5a59a5 lists them as missing), so no existing test could catch these faults.
