"""One connection path, with a default timeout the URL can override (D11, #37)."""
import pytest

from jurisengine import dbconnect

SECRET = "S3CRET-sentinel-pw"


@pytest.fixture
def captured(monkeypatch):
    monkeypatch.delenv("PGSSLMODE", raising=False)  # libpq reads it; the tests below set it themselves
    calls = []
    import psycopg
    monkeypatch.setattr(psycopg, "connect", lambda url, **kw: calls.append((url, kw)) or object())
    return calls


def test_default_timeout_is_ten_seconds(monkeypatch, captured):
    monkeypatch.setenv("JRAG_DATABASE_URL", "postgresql://u@db.example/x")
    dbconnect.connect()
    assert captured == [("postgresql://u@db.example/x", {"connect_timeout": 10})]


def test_a_timeout_in_the_url_wins(monkeypatch, captured):
    url = "postgresql://u@db.example/x?connect_timeout=30"
    monkeypatch.setenv("JRAG_DATABASE_URL", url)
    dbconnect.connect()
    assert captured == [(url, {})]  # psycopg would let a keyword replace the URL's value


def test_a_malformed_url_still_never_prints_the_password(monkeypatch, capsys):
    monkeypatch.setenv("JRAG_DATABASE_URL", f"postgresql//admin:{SECRET}@db.example/x")
    with pytest.raises(dbconnect.DatabaseConnectError) as err:
        dbconnect.connect()
    assert SECRET not in str(err.value)
    out = capsys.readouterr()
    assert SECRET not in out.out + out.err


def test_an_empty_timeout_in_the_url_counts_as_unset(monkeypatch, captured):
    url = "postgresql://u@db.example/x?connect_timeout="
    monkeypatch.setenv("JRAG_DATABASE_URL", url)
    dbconnect.connect()
    assert captured == [(url, {"connect_timeout": 10})]


# DESIGN 5.12 step 2 tests 3 and 4: the deployed options, the URL's own sslmode, no leak.

DEPLOYED = {"autocommit": True, "prepare": False, "require_ssl": True}


def test_deployed_options_reach_psycopg(monkeypatch, captured):
    url = "postgresql://u@db.example/x"
    monkeypatch.setenv("JRAG_DATABASE_URL", url)
    dbconnect.connect(**DEPLOYED)
    assert captured == [(url, {"connect_timeout": 10, "autocommit": True, "prepare_threshold": None,
                               "sslmode": "require"})]


@pytest.mark.parametrize("option, passed", [
    ({"autocommit": True}, {"autocommit": True}),
    ({"prepare": False}, {"prepare_threshold": None}),
    ({"require_ssl": True}, {"sslmode": "require"}),
])
def test_each_option_alone_adds_only_its_own_argument(monkeypatch, captured, option, passed):
    monkeypatch.setenv("JRAG_DATABASE_URL", "postgresql://u@db.example/x")
    dbconnect.connect(**option)
    assert captured[0][1] == {"connect_timeout": 10, **passed}


@pytest.mark.parametrize("mode", ["require", "verify-ca", "verify-full"])
def test_a_url_sslmode_at_least_require_is_kept(monkeypatch, captured, mode):
    """psycopg 3.3.6 lets a keyword replace the URL's value: passing require would downgrade
    verify-full (DESIGN 5.12 step 2)."""
    url = f"postgresql://u@db.example/x?sslmode={mode}"
    monkeypatch.setenv("JRAG_DATABASE_URL", url)
    dbconnect.connect(require_ssl=True)
    assert "sslmode" not in captured[0][1]


@pytest.mark.parametrize("mode", ["disable", "allow", "prefer", ""])
def test_a_weaker_url_sslmode_becomes_require(monkeypatch, captured, mode):
    monkeypatch.setenv("JRAG_DATABASE_URL", f"postgresql://u@db.example/x?sslmode={mode}")
    dbconnect.connect(require_ssl=True)
    assert captured[0][1]["sslmode"] == "require"


@pytest.mark.parametrize("mode", ["require", "verify-ca", "verify-full"])
def test_an_environment_sslmode_at_least_require_is_kept(monkeypatch, captured, mode):
    """libpq reads PGSSLMODE when the URL sets no sslmode, and a keyword replaces both: passing
    require would downgrade an environment's verify-full (DESIGN 5.12 step 2)."""
    monkeypatch.setenv("PGSSLMODE", mode)
    monkeypatch.setenv("JRAG_DATABASE_URL", "postgresql://u@db.example/x")
    dbconnect.connect(require_ssl=True)
    assert "sslmode" not in captured[0][1]


@pytest.mark.parametrize("env_mode", ["disable", "allow", "prefer", ""])
def test_a_weaker_environment_sslmode_becomes_require(monkeypatch, captured, env_mode):
    monkeypatch.setenv("PGSSLMODE", env_mode)
    monkeypatch.setenv("JRAG_DATABASE_URL", "postgresql://u@db.example/x")
    dbconnect.connect(require_ssl=True)
    assert captured[0][1]["sslmode"] == "require"


def test_the_url_sslmode_wins_over_the_environment(monkeypatch, captured):
    """libpq takes the URL's value over PGSSLMODE, so a weak URL value is what gets replaced."""
    monkeypatch.setenv("PGSSLMODE", "verify-full")
    monkeypatch.setenv("JRAG_DATABASE_URL", "postgresql://u@db.example/x?sslmode=disable")
    dbconnect.connect(require_ssl=True)
    assert captured[0][1]["sslmode"] == "require"


@pytest.mark.parametrize("url", [f"postgresql//admin:{SECRET}@db.example/x",
                                 f"postgresql://admin:{SECRET}@127.0.0.1:1/x?connect_timeout=2"])
def test_the_deployed_path_never_prints_the_password(monkeypatch, capsys, caplog, url):
    import logging

    caplog.set_level(logging.DEBUG)
    monkeypatch.setenv("JRAG_DATABASE_URL", url)
    with pytest.raises(dbconnect.DatabaseConnectError) as err:
        dbconnect.connect(**DEPLOYED)
    assert str(err.value).startswith("could not connect to the database named by JRAG_DATABASE_URL")
    out = capsys.readouterr()
    assert SECRET not in str(err.value) + out.out + out.err + caplog.text
