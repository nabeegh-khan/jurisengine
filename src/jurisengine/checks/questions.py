"""check_questions (DESIGN section 4, check 2)."""
from collections import Counter

from .common import Snapshot, blank, rows

UNRESOLVED = "JURISDICTION_UNRESOLVED"


def check_questions(snapshot: Snapshot) -> list[str]:
    jurisdictions = {j["code"] for j in rows(snapshot, "jurisdiction")} or None
    codes = {r["code"] for r in rows(snapshot, "reason_code")} or None
    sections = {s["id"]: s["jurisdiction"] for s in rows(snapshot, "section")}
    question_jur = {q["id"]: q["jurisdiction"] for q in rows(snapshot, "question")}
    expected = Counter(link["question_id"] for link in rows(snapshot, "question_section"))
    scoped = {link["question_id"] for link in rows(snapshot, "question_scope")}
    problems: list[str] = []
    for question in rows(snapshot, "question"):
        problems += _question_problems(question, jurisdictions, expected, scoped)
        reason = question.get("expected_reason")
        if codes is not None and not blank(reason) and reason not in codes:
            problems.append(f"question {question['id']}: unknown reason code {reason}")
    for link in rows(snapshot, "question_section"):
        problems += _link_problems(link, sections, question_jur)
    return problems


def _link_problems(link, sections: dict, question_jur: dict) -> list[str]:
    qid, sid = link["question_id"], link["section_id"]
    if sid not in sections:
        return [f"question {qid}: expected section {sid} does not exist"]
    want = question_jur.get(qid)
    if want is not None and sections[sid] != want:
        return [f"question {qid}: expected section {sid} belongs to {sections[sid]}, not {want}"]
    return []


def _question_problems(question, jurisdictions, expected, scoped) -> list[str]:
    qid, jur = question["id"], question["jurisdiction"]
    unresolved = question.get("expected_reason") == UNRESOLVED
    problems: list[str] = []
    if question["expected"] == "refusal" and blank(question.get("expected_reason")):
        problems.append(f"question {qid}: refusal without a reason code")
    if blank(jur):
        if not unresolved:
            return problems + [f"question {qid}: no jurisdiction but not a {UNRESOLVED} case"]
        return problems + _unresolved_problems(question, expected, scoped)
    if jurisdictions is not None and jur not in jurisdictions:
        problems.append(f"question {qid}: unknown jurisdiction {jur}")
    if unresolved:
        problems.append(f"question {qid}: {UNRESOLVED} but has jurisdiction {jur}")
    return problems


def _unresolved_problems(question, expected, scoped) -> list[str]:
    qid = question["id"]
    problems: list[str] = []
    if blank(question.get("person_id")) or blank(question.get("employer_id")):
        problems.append(f"question {qid}: unresolved case needs person_id and employer_id")
    if qid not in scoped:
        problems.append(f"question {qid}: unresolved case has no question_scope row")
    if expected[qid]:
        problems.append(f"question {qid}: unresolved case lists {expected[qid]} expected section(s)")
    return problems
