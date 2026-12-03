"""The test suite runs DDL, so it only uses JRAG_DATABASE_URL when that names a local
server (D11): a shell holding the hosted demo database's URL must not reach it."""
import pytest

from jurisengine.devdb import is_local_database


@pytest.mark.parametrize("url", [
    "postgresql://jrag@localhost:5432/jrag",
    "postgresql://u@127.0.0.1/db",
    "postgresql://u@[::1]/db",
    "postgresql://postgres:@/postgres?host=C%3A%5CUsers%5Cx%5Cpgdata",
    "postgresql:///postgres?host=/tmp/pg",
])
def test_local_servers_are_local(url, monkeypatch):
    for variable in ("PGHOSTADDR", "PGSERVICE"):
        monkeypatch.delenv(variable, raising=False)
    assert is_local_database(url) is True


@pytest.mark.parametrize("url", [
    "postgresql://postgres@db.abcdefghijklmnopqrst.supabase.co:5432/postgres",
    "postgresql://u@aws-0-ca-central-1.pooler.supabase.com:6543/postgres",
    "postgresql://u@10.0.0.5/db",
    "host=localhost hostaddr=52.60.1.2 dbname=db",
    "postgresql://u@localhost/db?hostaddr=52.60.1.2",
    "service=demo",
    "host=2::1 dbname=db",
])
def test_remote_servers_are_not(url):
    assert is_local_database(url) is False


@pytest.mark.parametrize("variable", ["PGHOST", "PGHOSTADDR", "PGSERVICE"])
def test_no_host_with_a_pg_variable_set_is_not_local(monkeypatch, variable):
    monkeypatch.setenv(variable, "db.example-remote.supabase.co")
    assert is_local_database("dbname=db") is False


def test_no_host_and_no_pg_variables_is_local(monkeypatch):
    for variable in ("PGHOST", "PGHOSTADDR", "PGSERVICE"):
        monkeypatch.delenv(variable, raising=False)
    assert is_local_database("postgresql://u@/db") is True


@pytest.mark.parametrize("variable", ["PGHOSTADDR", "PGSERVICE"])
def test_a_local_host_with_hostaddr_or_service_in_the_environment_is_not_local(monkeypatch, variable):
    """libpq takes hostaddr and service files from the environment even when the URL names a
    host, so the connection could go elsewhere (#27)."""
    monkeypatch.setenv(variable, "52.60.1.2" if variable == "PGHOSTADDR" else "demo")
    assert is_local_database("postgresql://jrag@localhost:5432/jrag") is False


def test_pghost_alone_does_not_override_an_explicit_local_host(monkeypatch):
    for variable in ("PGHOSTADDR", "PGSERVICE"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("PGHOST", "db.example-remote.supabase.co")
    assert is_local_database("postgresql://jrag@localhost:5432/jrag") is True
