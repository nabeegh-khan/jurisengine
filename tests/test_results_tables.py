"""DESIGN 6.12: the results table in docs/RESULTS.md (moved from the README, DESIGN 6.15) and EVAL's scale
section quote the committed scale runs. This
test reads each committed report itself (each report is re-scored byte for byte by its own test) and
requires every figure, rendered as the tables write it, in both documents."""
import re
import sys
from pathlib import Path

import pytest

from jurisengine.harness.intervals import wilson

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "eval_runs"


def _read(name: str) -> str:
    return (RUNS / name / "report.txt").read_text(encoding="utf-8")


def _one(pattern: str, text: str) -> tuple[str, ...]:
    found = re.findall(pattern, text, re.M)
    assert len(found) == 1, (pattern, found)
    return found[0] if isinstance(found[0], tuple) else (found[0],)


def _n(value: str) -> str:
    return f"{int(value):,}"


def _pct(value: str, places: int) -> str:
    return f"{float(value):.{places}f}%"


def _ci(k: str, n: str, lo: str, hi: str, scale: float = 1.0) -> tuple[float, float]:
    """The exact Wilson bounds for k of n, checked against the report's printed (rounded) ones, so the
    tables round once, from the exact value."""
    exact = wilson(int(k), int(n))
    places = len(lo.split(".")[1])
    assert (round(exact[0] * scale, places), round(exact[1] * scale, places)) == (float(lo), float(hi))
    return exact


def _p3(value: float) -> str:
    return f"{value:.3f}"


def contamination_phrases() -> list[str]:
    text = _read("2026-11-16-distinct")
    gated, control = text.split("negative control")
    probes = _one(r"^probes \(text, home\): (\d+)$", text)[0]
    texts = _one(r"^distinct question texts: (\d+);", text)[0]
    k, n, lo, hi, bound = _one(r"contaminated paired question texts (\d+) of (\d+) serving a citation \([\d.]+%; "
                               r"Wilson 95% ([\d.]+)% to ([\d.]+)%\); rule of three over paired texts: under ([\d.]+)%",
                               gated)
    served, foreign = _one(r"served citations (\d+); contaminating citations (\d+)", gated)
    sets = _one(r"distinct served-citation sets per home: (\d+)", gated)[0]
    ck, cn, clo, chi = _one(r"contaminated paired question texts (\d+) of (\d+) serving a citation \([\d.]+%; "
                            r"Wilson 95% ([\d.]+)% to ([\d.]+)%\)", control)
    return [f"{_n(k)} of {_n(n)} distinct paired questions", f"{_n(texts)} questions in all",
            f"{_n(probes)} question-and-jurisdiction pairs", f"{_n(foreign)} of {_n(served)} served citations",
            f"under {float(bound):.3f}%",
            "Wilson 95% {:.2%} to {:.2%}".format(*_ci(k, n, lo, hi, 100)),
            f"{_n(sets)} distinct served-citation sets per home",
            "{} of {} paired questions contaminated ({:.1%} to {:.1%})".format(_n(ck), _n(cn), *_ci(ck, cn, clo, chi, 100))]


def refusal_phrases() -> list[str]:
    text = _read("2026-11-16-refusals")
    rk, rn, rlo, rhi = _one(r"^recall \(correct refusals (\d+) of (\d+) expected\): [\d.]+ \(Wilson 95% ([\d.]+) to ([\d.]+)\)", text)
    pk, pn, plo, phi = _one(r"^precision \(correct refusals (\d+) of (\d+) refusals\): [\d.]+ \(Wilson 95% ([\d.]+) to ([\d.]+)\)", text)
    (rlo, rhi), (plo, phi) = _ci(rk, rn, rlo, rhi), _ci(pk, pn, plo, phi)
    return [f"recall {_n(rk)} of {_n(rn)} ({_p3(rlo)} to {_p3(rhi)})",
            f"precision {_n(pk)} of {_n(pn)} ({_p3(plo)} to {_p3(phi)})"]


def replay_phrases() -> list[str]:
    text = _read("2026-11-16-error-replay")
    wk, wn, wlo, whi = _one(r"^detection: wrong responses scored wrong (\d+) of (\d+) \([\d.]+; Wilson 95% ([\d.]+) to ([\d.]+)\)", text)
    gk, gn, glo, ghi = _one(r"^detection: right responses scored right (\d+) of (\d+) \([\d.]+; Wilson 95% ([\d.]+) to ([\d.]+)\)", text)
    nk, nn, nlo, nhi = _one(r"^non-recurrence: correct outcome (\d+) of (\d+) \([\d.]+; Wilson 95% ([\d.]+) to ([\d.]+)\)", text)
    (wlo, whi), (glo, ghi), (nlo, nhi) = _ci(wk, wn, wlo, whi), _ci(gk, gn, glo, ghi), _ci(nk, nn, nlo, nhi)
    return [f"{_n(wk)} of {_n(wn)} wrong responses scored wrong ({_p3(wlo)} to {_p3(whi)})",
            f"{_n(gk)} of {_n(gn)} right ones scored right ({_p3(glo)} to {_p3(ghi)})",
            f"{_n(nk)} of {_n(nn)} replays through the pipeline ({_p3(nlo)} to {_p3(nhi)})"]


def _scale_section() -> str:
    text = (ROOT / "docs" / "EVAL.md").read_text(encoding="utf-8")
    start = text.index("## Scale runs, 16 Nov 2026")
    return text[start:text.index("\n## ", start + 5)]


def check_tables() -> None:
    results = (ROOT / "docs" / "RESULTS.md").read_text(encoding="utf-8")
    section = _scale_section()
    for phrase in contamination_phrases() + refusal_phrases() + replay_phrases():
        assert phrase in results, ("RESULTS", phrase)
        assert phrase in section, ("EVAL", phrase)


def test_every_figure_of_the_committed_runs_is_in_the_readme_and_the_eval_scale_section():
    check_tables()


def test_the_scale_section_names_each_committed_report():
    section = _scale_section()
    for name in ("2026-11-16-distinct", "2026-11-16-refusals", "2026-11-16-error-replay"):
        assert f"data/eval_runs/{name}/report.txt" in section


def test_a_changed_report_breaks_the_check(monkeypatch):
    # a report whose count moved (here recall 1,436 to 1,435) no longer matches the tables or its own
    # printed interval: either way the check fails
    real = _read
    monkeypatch.setattr(sys.modules[__name__], "_read",
                        lambda name: real(name).replace("recall (correct refusals 1524", "recall (correct refusals 1523"))
    with pytest.raises(AssertionError):
        check_tables()


def test_an_edited_table_breaks_the_check(monkeypatch):
    # verifier pass 1 on #200: a changed figure in the README (or EVAL) fails, not only a changed report
    real = Path.read_text

    def edited(self, *args, **kwargs):
        text = real(self, *args, **kwargs)
        return text.replace("0 of 3,132", "0 of 3,133") if self.name == "RESULTS.md" else text
    monkeypatch.setattr(Path, "read_text", edited)
    with pytest.raises(AssertionError, match="RESULTS"):
        check_tables()


def test_an_edited_eval_figure_breaks_the_check(monkeypatch):
    real = Path.read_text

    def edited(self, *args, **kwargs):
        text = real(self, *args, **kwargs)
        return text.replace("1,524 of 1,532", "1,525 of 1,532") if self.name == "EVAL.md" else text
    monkeypatch.setattr(Path, "read_text", edited)
    with pytest.raises(AssertionError, match="EVAL"):
        check_tables()


def test_the_eval_negative_control_row_quotes_the_control_run():
    """The control row's citation, probe and citation-set cells come from the report's control section
    (delta check on #204: a stale 6,314 there passed every other test)."""
    _, control = _read("2026-11-16-distinct").split("negative control")
    served, foreign = _one(r"served citations (\d+); contaminating citations (\d+)", control)
    pk, pn = _one(r"contaminated probes (\d+) of (\d+) serving a citation", control)
    sets = _one(r"distinct served-citation sets per home: (\d+)", control)[0]
    rows = [line for line in (ROOT / "docs" / "EVAL.md").read_text(encoding="utf-8").splitlines()
            if line.startswith("| Negative control: filter off, validator off |")]
    assert len(rows) == 1, rows
    for cell in (f"| {_n(foreign)} / {_n(served)} |", f"| {_n(pk)} / {_n(pn)} |", f"| {sets} |"):
        assert cell in rows[0], cell
