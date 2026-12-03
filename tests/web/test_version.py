"""DESIGN 5.12 step 3, test 4: the deployed page reports the commit written into its bundle and the
region its function runs in, and nothing else from the environment."""
import psycopg
import pytest
from fastapi.testclient import TestClient

from jurisengine.web.deployed import build_app
from jurisengine.web.version import UNKNOWN, deployed_commit, function_region

SHA = "0123456789abcdef0123456789abcdef01234567"


@pytest.mark.parametrize("text", ["", "abc1234", SHA.upper(), SHA + "0", "not a commit hash at all",
                                  SHA[:20] + " " + SHA[20:]])
def test_anything_but_a_full_hash_reads_unknown(tmp_path, text):
    path = tmp_path / "deployed_commit.txt"
    path.write_text(text, encoding="ascii")
    assert deployed_commit(path) == UNKNOWN


def test_no_commit_file_reads_unknown(tmp_path):
    assert deployed_commit(tmp_path / "absent.txt") == UNKNOWN


def test_a_full_hash_is_read_with_whitespace_removed(tmp_path):
    path = tmp_path / "deployed_commit.txt"
    path.write_text(f"  {SHA}\n", encoding="ascii")
    assert deployed_commit(path) == SHA


@pytest.mark.parametrize("environ, region", [({}, UNKNOWN), ({"VERCEL_REGION": ""}, UNKNOWN),
                                             ({"VERCEL_REGION": "yul1"}, "yul1"),
                                             ({"VERCEL_REGION": "iad1"}, "iad1"),
                                             ({"VERCEL_REGION": "YUL1"}, UNKNOWN),
                                             ({"VERCEL_REGION": "yul1, iad1"}, UNKNOWN),
                                             ({"VERCEL_REGION": "postgresql://x"}, UNKNOWN)])
def test_region_is_a_region_code_or_unknown(environ, region):
    assert function_region(environ) == region


def _no_connect():
    raise AssertionError("the version route must not open a database connection")


def test_the_route_reports_exactly_commit_and_region(tmp_path, monkeypatch):
    commit_file = tmp_path / "deployed_commit.txt"
    commit_file.write_text(SHA + "\n", encoding="ascii")
    monkeypatch.setenv("VERCEL_REGION", "yul1")
    monkeypatch.setenv("JRAG_DATABASE_URL", "postgresql://jrag_app:PLANTED7731@db.example.invalid/x")
    monkeypatch.setenv("SOME_OTHER_VALUE", "PLANTED8842")
    monkeypatch.setattr(psycopg, "connect", lambda *a, **k: _no_connect())
    client = TestClient(build_app(connect=_no_connect, commit_file=commit_file))
    response = client.get("/api/version")
    assert response.status_code == 200
    assert response.json() == {"commit": SHA, "region": "yul1"}
    assert "PLANTED" not in response.text


def test_the_route_reports_unknown_without_a_commit_file_or_region(tmp_path, monkeypatch):
    monkeypatch.delenv("VERCEL_REGION", raising=False)
    client = TestClient(build_app(connect=_no_connect, commit_file=tmp_path / "absent.txt"))
    assert client.get("/api/version").json() == {"commit": UNKNOWN, "region": UNKNOWN}
