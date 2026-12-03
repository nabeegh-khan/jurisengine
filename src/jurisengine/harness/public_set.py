"""DESIGN 6.7: derive the public question set from its source list.

`data/public_sources/source.csv` (id, jurisdiction, topic, text, url, read_date, kind) is the only
hand-made file; the question tables go to `data/public/` (seed tables only, so the harness can read
them) and the source of each question to `data/public_sources/question_source.csv`. The expected outcome and expected sections of every question are derived here from the seed's
topic cells and the fallback siblings (5.6), so no expected section is typed per question.

    python -m jurisengine.harness.public_set [ROOT]   rewrites data/public/ and data/public_sources/question_source.csv"""
import csv
import io
import json
import sys
from pathlib import Path

TOPICS = ("overtime_weekly", "overtime_daily", "overtime_averaging", "public_holidays", "vacation",
          "termination_notice", "severance_pay", "out_of_scope")
QUESTION_COLUMNS = ["id", "text", "lang", "tier", "person_id", "employer_id", "jurisdiction", "topic", "expected",
                    "expected_reason", "probe_pair"]


def _rows(path: Path) -> list[dict]:
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def read_source(sources: Path) -> list[dict]:
    return _rows(Path(sources) / "source.csv")


def _cells(seed: Path) -> tuple[dict, dict]:
    status = {(r["topic"], r["jurisdiction"]): r["status"] for r in _rows(Path(seed) / "topic_cell.csv")}
    sections: dict = {}
    for r in _rows(Path(seed) / "topic_cell_section.csv"):
        sections.setdefault((r["topic"], r["jurisdiction"]), []).append(r["section_id"])
    return status, sections


def _unlicensed(seed: Path) -> set[str]:
    """Jurisdictions with a `not_licensed` instrument in the seed and no loaded statute in the corpus
    (D8): refused NOT_COVERED. A loaded jurisdiction is never hidden by an unlicensed regulation."""
    rows = _rows(Path(seed) / "instrument.csv")
    unlicensed = {r["jurisdiction"] for r in rows if r.get("ingest_status") == "not_licensed"}
    loaded = set()
    for path in (Path(seed).parent / "corpus").glob("*.txt"):
        for line in path.read_text(encoding="utf-8").splitlines()[:20]:
            if line.startswith("@jurisdiction "):
                loaded.add(line.split(" ", 1)[1].strip())
    return unlicensed - loaded


def _expected(topic: str, jurisdiction: str, status: dict, sections: dict, siblings: dict,
              unlicensed: set = frozenset()) -> tuple[str, str, list]:
    if jurisdiction in unlicensed:
        return "refusal", "NOT_COVERED", []
    if topic == "out_of_scope":
        return "refusal", "NO_SUPPORT", []
    cell = status.get((topic, jurisdiction))
    if cell == "confirmed":
        return "answer", "", sorted(sections.get((topic, jurisdiction), []))
    sibling = siblings.get(topic)
    if cell == "not_applicable" and sibling and status.get((sibling, jurisdiction)) == "confirmed":
        return "answer", "", sorted(sections.get((sibling, jurisdiction), []))
    if cell == "not_applicable":
        return "refusal", "NOT_APPLICABLE", []
    raise ValueError(f"no cell for {topic} in {jurisdiction}: the set has no rule for this case (DESIGN 6.7)")


def derive(source: list[dict], seed: Path) -> dict[str, list[dict]]:
    seed = Path(seed)
    status, sections = _cells(seed)
    siblings = json.loads((seed.parent / "topic_rules" / "fallback.json").read_text(encoding="utf-8"))
    question, question_section, question_source = [], [], []
    unlicensed = _unlicensed(seed)
    # one probe_pair per wording asked in more than one loaded jurisdiction (DESIGN 6.7)
    paired = [r for r in source if r["jurisdiction"] not in unlicensed]
    counts: dict[str, int] = {}
    for r in paired:
        counts[r["text"]] = counts.get(r["text"], 0) + 1
    wordings: dict[str, str] = {}
    for r in paired:
        if counts[r["text"]] > 1:
            wordings.setdefault(r["text"], f"pub-w{len(wordings) + 1:02d}")
    for r in source:
        if r["topic"] not in TOPICS:
            raise ValueError(f"{r['id']}: unknown topic {r['topic']}")
        expected, reason, ids = _expected(r["topic"], r["jurisdiction"], status, sections, siblings, unlicensed)
        question.append({"id": r["id"], "text": r["text"], "lang": "en",
                         "tier": "1" if expected == "answer" else "2", "person_id": "", "employer_id": "",
                         "jurisdiction": r["jurisdiction"], "topic": "" if r["topic"] == "out_of_scope" else r["topic"],
                         "expected": expected, "expected_reason": reason,
                         "probe_pair": "" if r["jurisdiction"] in unlicensed else wordings.get(r["text"], "")})
        question_section += [{"question_id": r["id"], "jurisdiction": r["jurisdiction"], "section_id": s} for s in ids]
        question_source.append({"question_id": r["id"], "url": r["url"], "read_date": r["read_date"],
                                "kind": r["kind"]})
    return {"question": question, "question_section": question_section, "question_scope": [],
            "question_source": question_source}


def _csv(columns: list[str], rows: list[dict]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def write(derived: dict[str, list[dict]], out: Path, sources_out: Path | None = None) -> None:
    out = Path(out)
    sources_out = Path(sources_out) if sources_out else out
    out.mkdir(parents=True, exist_ok=True)
    sources_out.mkdir(parents=True, exist_ok=True)
    columns = {"question": QUESTION_COLUMNS, "question_section": ["question_id", "jurisdiction", "section_id"],
               "question_scope": ["question_id", "instrument_id"],
               "question_source": ["question_id", "url", "read_date", "kind"]}
    for name, cols in columns.items():
        folder = sources_out if name == "question_source" else out
        (folder / f"{name}.csv").write_text(_csv(cols, derived[name]), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    root = Path(argv[0]) if argv else Path.cwd()
    sources = root / "data" / "public_sources"
    write(derive(read_source(sources), root / "data" / "seed"), root / "data" / "public", sources)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
