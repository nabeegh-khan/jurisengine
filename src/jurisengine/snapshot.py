"""Build a row snapshot from statute fixtures and seed CSVs (used by checks and harness)."""
from pathlib import Path

from .checks.seed import SeedError, read_seed_dir
from .parser import parse_fixture
from .reference import JURISDICTIONS, REASON_CODES


QUESTION_TABLES = ("question", "question_section", "question_scope")


def build_snapshot(fixtures: Path, seed: Path, questions: Path | None = None) -> dict[str, list[dict]]:
    """Seed rows plus parsed statutes. A questions directory (DESIGN 5.3 rule 5) replaces
    the question tables and drops error_case, which belongs to the seed's questions."""
    snapshot = read_seed_dir(seed)
    if questions is not None:
        _use_questions(snapshot, questions)
    snapshot["jurisdiction"] = list(JURISDICTIONS)
    snapshot["reason_code"] = [{"code": c} for c in REASON_CODES]
    instruments = snapshot.setdefault("instrument", [])
    sections = snapshot.setdefault("section", [])
    for row in instruments:
        if row["ingest_status"] != "not_licensed":
            raise SeedError(f"instrument.csv: {row['id']} is {row['ingest_status']}; seed "
                            "instruments are not_licensed only (DESIGN 3.6)")
    seeded = {row["id"] for row in instruments}
    for file in sorted(Path(fixtures).glob("*.txt")):
        doc = parse_fixture(file.read_text(encoding="utf-8"))
        inst = doc.instrument
        if inst.id in seeded:
            raise SeedError(f"instrument.csv: {inst.id} is also a statute fixture")
        instruments.append({**vars(inst), "ingest_status": "ingested"})
        sections += [{**vars(p), "instrument_id": inst.id, "jurisdiction": inst.jurisdiction,
                      "in_force_to": None} for p in doc.provisions]
    return snapshot


def _use_questions(snapshot: dict[str, list[dict]], questions: Path) -> None:
    replacement = read_seed_dir(questions)
    extra = sorted(set(replacement) - set(QUESTION_TABLES))
    if extra:
        raise SeedError(f"{questions}: {', '.join(t + '.csv' for t in extra)} not allowed in a "
                        f"questions directory ({', '.join(QUESTION_TABLES)} only)")
    for table in QUESTION_TABLES:
        snapshot[table] = replacement.get(table, [])
    snapshot["error_case"] = []
