"""DESIGN 5.10: the amount reads a cited provision with its descendants, because a provision's
paragraphs are their own rows (CLC s. 169(1) is a lead-in; "forty hours in a week" is in (a))."""
from datetime import date
from pathlib import Path

import pytest

from jurisengine.service.adapters import open_ports

ROOT = Path(__file__).resolve().parents[2]
AS_OF = date(2026, 11, 12)


def check(ports):
    text = ports.provision_text("ca-clc-1985:s169(1)", AS_OF)
    assert text.startswith("Except as otherwise provided by or under this Division")
    assert "forty hours in a week" in text and "longer hours than eight hours" in text
    assert text.index("forty hours in a week") < text.index("longer hours than eight hours")  # (a) before (b)
    assert "averag" not in text  # s. 169(2) is a sibling, not a descendant
    assert ports.provision_text("on-esa-2000:s22(1)", AS_OF).count("44 hours") == 1
    assert ports.provision_text("ca-clc-1985:s999", AS_OF) == ""


def test_memory_adapter_joins_descendants():
    with open_ports("memory", ROOT / "data" / "corpus", ROOT / "data" / "seed", "en") as ports:
        check(ports)


@pytest.mark.db
def test_postgres_adapter_joins_descendants(conn):
    from jurisengine.load import load_all
    from jurisengine.service.pg_ports import PgPorts

    load_all(conn, sorted((ROOT / "data" / "corpus").glob("*.txt")), ROOT / "data" / "seed")
    check(PgPorts(conn, "en"))
