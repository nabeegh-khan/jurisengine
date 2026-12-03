"""DESIGN 6.14: the four headline metrics. Each row is rendered from its source file on main and must
appear in EVAL's "Headline metrics, 17 Nov 2026" section and in docs/RESULTS.md (moved from the README, DESIGN 6.15)."""
import re
import sys
from datetime import datetime
from pathlib import Path

import pytest

from jurisengine.harness.stability import parse_record

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "eval_runs"
SECTION = "## Headline metrics, 17 Nov 2026"


def _source(path: str) -> str:
    return (RUNS / path).read_text(encoding="utf-8")


def _one(pattern: str, text: str) -> tuple[str, ...]:
    found = re.findall(pattern, text, re.M)
    assert len(found) == 1, (pattern, found)
    return found[0] if isinstance(found[0], tuple) else (found[0],)


def _share(k: int, n: int) -> str:
    return f"{k:,} of {n:,}" + f" ({100 * k / n:.2f}%)"


def precision_phrases() -> list[str]:
    gated = _source("2026-11-16-distinct/report.txt").split("negative control")[0]
    served, foreign = map(int, _one(r"served citations (\d+); contaminating citations (\d+)", gated))
    k, n, bound = _one(r"contaminated paired question texts (\d+) of (\d+) serving a citation .*?"
                       r"rule of three over paired texts: under ([\d.]+)%", gated)
    return [f"Jurisdiction precision | {_share(served - foreign, served)} served citations",
            f"{int(k):,} of {int(n):,} distinct paired questions", f"under {float(bound):.3f}%"]


def audit_phrases() -> list[str]:
    report = _source("2026-11-17-audit/report.txt")
    served, passed = map(int, _one(r"^all: answers served (\d+); passing every check (\d+)$", report))
    sets = re.findall(r"^set (\S+) .*?: questions (\d+); answers served (\d+); passing every check (\d+)$", report, re.M)
    assert len(sets) == 3
    return [f"Audit pass rate | {_share(passed, served)} served answers"] + \
        [f"{name} {int(p):,} of {int(s):,} (n={int(q):,})" for name, q, s, p in sets]


def stability_phrases() -> list[str]:
    record = parse_record(_source("2026-11-17-stability/record.txt"))
    asks, same = record["asks"], record["identical"]
    return [f"Deterministic yield | {_share(same, asks)} asks", f"{len(record['rows'])} questions x "
            f"{record['asks_per_question']} asks", f"page commit {record['commit'][:7]}, {_day(record['date'])}",
            f"{record['repeats_identical']:,} of {record['repeats']:,} repeats", _generators(record["rows"])]


def _day(stamp: str) -> str:
    """The record's ISO date and time as the tables write the day: 2026-11-17T11:00:06-05:00 -> 17 Nov 2026."""
    when = datetime.fromisoformat(stamp)
    return f"{when.day} {when:%b} {when.year}"


def _generators(rows: list[dict]) -> str:
    """How many questions each generator answered, read from the record (DESIGN 6.14 item 3)."""
    count = {name: sum(row["generators"] == [name] for row in rows) for name in ("llm_phrased", "extractive", "none")}
    assert sum(count.values()) == len(rows), "a question answered by more than one generator"
    return "generator per question: " + ", ".join(f"{name} {n}" for name, n in count.items())


def drift_phrases() -> list[str]:
    record = parse_record(_source("2026-11-17-stability/record.txt"))
    return [f"Probabilistic drift | {_share(record['asks'] - record['identical'], record['asks'])} asks"]


ROWS = (("Jurisdiction precision", precision_phrases), ("Audit pass rate", audit_phrases),
        ("Deterministic yield", stability_phrases), ("Probabilistic drift", drift_phrases))


def _eval_section() -> str:
    text = (ROOT / "docs" / "EVAL.md").read_text(encoding="utf-8")
    start = text.index(SECTION)
    return text[start:text.index("\n## ", start + 5)]


def _found(phrase: str, text: str) -> bool:
    """The phrase as a whole: no letter, digit, minus, comma or point glued to its start; no letter or digit,
    and no comma or point followed by a digit, glued to its end ("10 of 3,132" and "-0 of 3,132" are not
    "0 of 3,132"; "x 100 asks" is not "x 10 asks"; "91337f0a" and "91337f0.5" are not "91337f0")."""
    return re.search(r"(?<![\w,.\-])" + re.escape(phrase) + r"(?!\w|[.,]\d)", text) is not None


def _row(label: str, text: str) -> str:
    """The table row for a metric: the one line starting `| <label> |` (the same figure elsewhere does not count)."""
    rows = [line for line in text.splitlines() if line.startswith(f"| {label} |")]
    assert len(rows) == 1, (label, len(rows))
    return rows[0]


def check_headlines() -> None:
    results = (ROOT / "docs" / "RESULTS.md").read_text(encoding="utf-8")
    section = _eval_section()
    for label, phrases in ROWS:
        for phrase in phrases():
            assert _found(phrase, _row(label, section)), ("EVAL", phrase)
            assert _found(phrase, _row(label, results)), ("RESULTS", phrase)


def test_every_headline_figure_is_in_eval_and_the_readme():
    check_headlines()


def test_the_section_names_each_source_file():
    section = _eval_section()
    for path in ("2026-11-16-distinct/report.txt", "2026-11-17-audit/report.txt", "2026-11-17-stability/record.txt"):
        assert f"data/eval_runs/{path}" in section


def test_a_changed_source_breaks_the_check(monkeypatch):
    real = _source
    monkeypatch.setattr(sys.modules[__name__], "_source",
                        lambda path: real(path).replace("contaminating citations 0", "contaminating citations 1"))
    with pytest.raises(AssertionError):
        check_headlines()


@pytest.mark.parametrize("name", ["RESULTS.md", "EVAL.md"])
def test_an_edited_table_breaks_the_check(monkeypatch, name):
    real = Path.read_text

    def edited(self, *args, **kwargs):
        text = real(self, *args, **kwargs)
        return text.replace("Deterministic yield | ", "Deterministic yield | 1") if self.name == name else text
    monkeypatch.setattr(Path, "read_text", edited)
    with pytest.raises(AssertionError, match=name.split(".")[0]):
        check_headlines()


@pytest.mark.parametrize("old, new", [("0 of 3,132 distinct", "10 of 3,132 distinct"),
                                      ("11 questions x", "111 questions x"),
                                      ("x 10 asks", "x 100 asks"),
                                      ("99 of 99 repeats", "99 of 990 repeats")])
@pytest.mark.parametrize("name", ["RESULTS.md", "EVAL.md"])
def test_a_figure_edited_into_a_longer_number_breaks_the_check(monkeypatch, name, old, new):
    # verifier pass 1 on #208: a phrase matched as a substring let "10 of 3,132" pass for "0 of 3,132"
    real = Path.read_text

    def edited(self, *args, **kwargs):
        text = real(self, *args, **kwargs)
        return text.replace(old, new) if self.name == name else text
    monkeypatch.setattr(Path, "read_text", edited)
    with pytest.raises(AssertionError, match=name.split(".")[0]):
        check_headlines()


@pytest.mark.parametrize("old, new", [("question level: 0 of 3,132", "question level: 10 of 3,132"),
                                      ("bound under 0.096%", "bound under 0.0961%"),
                                      ("page commit 91337f0", "page commit 91337f0a"),
                                      ("page commit 91337f0", "page commit 91337f0.5"),
                                      ("question level: 0 of 3,132", "question level: -0 of 3,132"),
                                      ("(99 of 99 repeats", "(-99 of 99 repeats"),
                                      ("llm_phrased 7", "extractive 7"),
                                      ("91337f0, 17 Nov 2026", "91337f0, 18 Nov 2026")])
def test_a_figure_edited_in_the_headline_row_only_breaks_the_check(monkeypatch, old, new):
    # delta check on #208: the same figure elsewhere in the README (the contamination row) must not rescue it
    real = Path.read_text

    def edited(self, *args, **kwargs):
        text = real(self, *args, **kwargs)
        if self.name != "RESULTS.md":
            return text
        return "\n".join(line.replace(old, new) if line.startswith(("| Jurisdiction precision |",
                                                                     "| Deterministic yield |")) else line
                         for line in text.split("\n"))
    monkeypatch.setattr(Path, "read_text", edited)
    with pytest.raises(AssertionError, match="RESULTS"):
        check_headlines()
