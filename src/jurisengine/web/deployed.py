"""The deployed demo page (DESIGN 5.12): the 5.10 routes over the Postgres adapter, connected as
`jrag_app` through the pooler in transaction mode, with autocommit, no prepared statements and
SSL required. `app` is what the host loads. Importing this module needs no database and no
JRAG_DATABASE_URL: the connection is opened on the first request that needs one (held.py)."""
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from .. import dbconnect
from .app import app_over
from .held import HeldSession, Unavailable
from .records import load_records
from .version import COMMIT_FILE, version_info

# Found from the source checkout, as the memory app's files are. The bundle keeps that layout and
# the host's entrypoint (root app.py) imports this package from `src/`, so the path holds there
# too (DESIGN 5.12 step 3; tests/deploy/test_bundle_start.py).
RECORDS = Path(__file__).resolve().parents[3] / "data" / "demo" / "employees.json"
LANG = "en"
UNAVAILABLE = {"detail": "service unavailable"}


def open_connection():
    """The deployed connection: JRAG_DATABASE_URL, autocommit, prepared statements off, SSL."""
    return dbconnect.connect(autocommit=True, prepare=False, require_ssl=True)


def postgres_parts(conn) -> tuple[Any, Any]:
    from ..service.pg_ports import PgPorts
    from ..service.trace_store import PgTraceStore

    ports = PgPorts(conn, LANG)
    if os.environ.get("JRAG_RETRIEVAL") == "hybrid":  # DESIGN 5.33: off unless set on the host
        from ..service.embedding import from_env
        from ..service.hybrid import HybridPorts
        ports = HybridPorts(ports, from_env())
    return ports, PgTraceStore(conn)


async def _answer_unavailable(request, error) -> JSONResponse:
    """One fixed body: no error text, which can name the server, reaches the visitor."""
    return JSONResponse(UNAVAILABLE, status_code=503)


def build_app(connect: Callable[[], Any] = open_connection,
              parts: Callable[[Any], tuple[Any, Any]] = postgres_parts,
              records: Path = RECORDS, commit_file: Path = COMMIT_FILE) -> FastAPI:
    app = app_over(HeldSession(connect, parts), load_records(records), LANG)
    app.add_exception_handler(Unavailable, _answer_unavailable)

    @app.get("/api/version")
    def get_version() -> dict[str, str]:
        """The commit and function region, read by the post-deploy check (5.12); no database."""
        return version_info(commit_file)

    return app


app = build_app()
