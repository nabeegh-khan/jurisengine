"""Open the database named by JRAG_DATABASE_URL without ever printing it (D11).

psycopg puts the connection string, password included, into the message of a
parse error, and the host and user into a connection failure. Every caller
therefore gets one fixed message that names the variable and the error class
only."""
import logging
import os

ENV = "JRAG_DATABASE_URL"
CONNECT_TIMEOUT_S = 10  # a wrong host fails fast instead of stalling a command or CI (#37)

# psycopg logs a failed rollback with the connection summary (host, port, user); keep it
# off the terminal (D11). Python's fallback handler would otherwise print it.
logging.getLogger("psycopg").addHandler(logging.NullHandler())


def _timeout_unless_set(url: str) -> dict:
    """The URL's own connect_timeout wins: psycopg 3.3.6 lets a keyword argument replace a
    value in the URL, so the default is passed only when the URL sets none (D11).
    Parsing may raise psycopg.Error for a malformed URL; the caller's handler covers it."""
    from psycopg.conninfo import conninfo_to_dict

    set_in_url = conninfo_to_dict(url).get("connect_timeout")  # empty counts as unset
    return {} if set_in_url else {"connect_timeout": CONNECT_TIMEOUT_S}


# Modes that encrypt and never fall back to plain text; only the verify-* ones check the server.
AT_LEAST_REQUIRE_SSLMODES = ("require", "verify-ca", "verify-full")


def _sslmode_libpq_would_use(url: str) -> str | None:
    """The URL's sslmode, or PGSSLMODE when the URL sets none (libpq's order)."""
    from psycopg.conninfo import conninfo_to_dict

    return conninfo_to_dict(url).get("sslmode") or os.environ.get("PGSSLMODE")


def _ssl_unless_set(url: str) -> dict:
    """sslmode=require, unless the URL or, failing that, PGSSLMODE already asks for at least that:
    a keyword replaces both in psycopg 3.3.6, so passing require would downgrade verify-full
    (DESIGN 5.12)."""
    return {} if _sslmode_libpq_would_use(url) in AT_LEAST_REQUIRE_SSLMODES else {"sslmode": "require"}


def _options(url: str, autocommit: bool, prepare: bool, require_ssl: bool) -> dict:
    """The keyword arguments for psycopg.connect: only the timeout by default, as since D11. The
    deployed app (5.12) adds autocommit, no prepared statements (the pooler's transaction mode
    supports none; psycopg 3.3.6 disables them with prepare_threshold=None) and SSL. Parsing
    may raise psycopg.Error for a malformed URL; the caller's handler covers it."""
    options = _timeout_unless_set(url)
    if autocommit:
        options["autocommit"] = True
    if not prepare:
        options["prepare_threshold"] = None
    if require_ssl:
        options.update(_ssl_unless_set(url))
    return options


class DatabaseConnectError(ValueError):
    """The variable is unset, malformed, or names a server that cannot be reached."""


def connect(*, autocommit: bool = False, prepare: bool = True, require_ssl: bool = False):
    url = os.environ.get(ENV)
    if not url:
        raise DatabaseConnectError(f"set {ENV} to the database connection string")
    import psycopg

    try:
        return psycopg.connect(url, **_options(url, autocommit, prepare, require_ssl))
    except psycopg.Error as error:
        raise DatabaseConnectError(
            f"could not connect to the database named by {ENV} ({type(error).__name__}; "
            "details withheld because they can contain the connection string)") from None


def describe_error(error) -> str:
    """A data error (a bad row) is shown in full: it names rows, not the connection. A
    connection-level error can carry the host and user (D11), so only its class is shown."""
    import psycopg

    if isinstance(error, (psycopg.OperationalError, psycopg.InterfaceError)):
        return f"database connection error ({type(error).__name__})"
    return f"{type(error).__name__}: {error}"
