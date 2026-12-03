"""DESIGN 6.15: the README is one screen with two figures. Its numbers come from docs/EVAL.md, its figures
are committed and linked by their public raw URL, and the detail it no longer carries is linked."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = "https://raw.githubusercontent.com/nabeegh-khan/jurisengine/main/docs/img/"
FIGURES = ("architecture.png", "request-path.png")
MAX_LINES = 30
# a count with its total ("1,524 of 1,532") is matched as one phrase, so a swapped pair does not pass
NUMBER = re.compile(r"(?<![\w.,])\d[\d,]*(?: of \d[\d,]*)?(?:\.\d+)?%?(?![\w])")


def _readme() -> str:
    return (ROOT / "README.md").read_text(encoding="utf-8")


def _above_licences(text: str) -> str:
    return text[:text.index("## Sources and licences")]


def _section(text: str, name: str) -> str:
    start = text.index(f"## {name}")
    return text[start:text.index("\n## ", start + 5)]


def _results(text: str) -> str:
    """The README's results and limits lines, where its figures are."""
    return _section(text, "Results") + _section(text, "Limits")


def _whole(number: str, text: str) -> bool:
    return re.search(r"(?<![\w,.\-])" + re.escape(number) + r"(?!\w|[.,]\d)", text) is not None


def untraced(readme: str, eval_text: str) -> list[str]:
    """Numbers in the README's results lines that docs/EVAL.md does not contain as a whole number."""
    return [n for n in NUMBER.findall(_results(readme)) if not _whole(n, eval_text)]


def test_every_results_number_is_in_eval():
    eval_text = (ROOT / "docs" / "EVAL.md").read_text(encoding="utf-8")
    assert NUMBER.findall(_results(_readme()))
    assert untraced(_readme(), eval_text) == []


def test_a_number_eval_does_not_have_is_caught():
    readme = "## Results\n\n- 0 of 3,132 and 3,133 questions\n\n## Limits\n\n- 0.81\n\n## Next\n"
    assert untraced(readme, "0 of 3,132 here, 0.80") == ["3,133", "0.81"]


def test_a_swapped_pair_is_caught():
    readme = "## Results\n\n- 1,524 of 1,528\n\n## Limits\n\n- none\n\n## Next\n"
    assert untraced(readme, "1,524 of 1,532 and 1,528 cases") == ["1,524 of 1,528"]


def test_the_first_screen_stays_short():
    lines = [line for line in _above_licences(_readme()).splitlines() if line.strip()]
    assert len(lines) <= MAX_LINES, len(lines)


def test_both_figures_are_committed_and_linked_by_raw_url():
    readme = _readme()
    for name in FIGURES:
        assert (ROOT / "docs" / "img" / name).stat().st_size > 10_000, name
        assert re.search(r"!\[[^\]]+\]\(" + re.escape(RAW + name) + r"\)", readme), name


def test_the_detail_is_linked():
    readme = _readme()
    for path in ("docs/RESULTS.md", "docs/OVERVIEW.md", "docs/EVAL.md", "docs/REPRODUCE.md"):
        assert f"]({path}" in readme, path
