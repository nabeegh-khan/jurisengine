"""The split-week breakdown on the card (DESIGN 5.30 rule 3): hours by place, the governing law and
the scope section that decided it, and the overtime, every number computed in code from the record,
the resolution and the amount. It reads no text the model wrote: not the answer, not the summary."""
from ..reference import JURISDICTIONS
from ..service.scope_rules import CLARIFY, RULES

_NAMES = {j["code"]: j["name"] for j in JURISDICTIONS}
_RULE_OF = {fact: rule for rule, fact in CLARIFY.items()}  # clarifying fact -> the rule it settles


def _number(value: float) -> float | int:
    return int(value) if float(value).is_integer() else value


def _rows(record) -> list[dict]:
    totals: dict[tuple[str, str], float] = {}
    for s in record.shifts:  # dict keeps the order of each place's first shift
        totals[(s.place, s.jurisdiction)] = totals.get((s.place, s.jurisdiction), 0) + s.hours
    return [{"place": place, "jurisdiction_name": _NAMES[j], "hours": _number(h)} for (place, j), h in totals.items()]


def _resolve_step(outcome) -> dict:
    return next((s for s in outcome.trace if s.get("step") == "resolve"), {})


def governing_rule(outcome) -> str | None:
    """The scope rule that resolved the outcome's jurisdiction, from the resolve trace step."""
    if outcome.jurisdiction is None:
        return None
    return next((c for c in _resolve_step(outcome).get("considered", []) if RULES[c][0] == outcome.jurisdiction), None)


def _reason(outcome, rule: str, worked_in, locale: dict[str, str]) -> str | None:
    fact = CLARIFY.get(rule)
    if _resolve_step(outcome).get("answered", {}).get(fact) is True and f"breakdown.reason.{fact}" in locale:
        return locale[f"breakdown.reason.{fact}"]  # the record's answer settled the rule (5.30 rule 1)
    key = "place_of_work" if rule.startswith("place_of_work_") else rule  # one reason for every prototype rule
    if rule == "qc_als_s2" and "CA-QC" not in worked_in:
        key = "qc_als_s2.outside"  # s. 2 through residence: none of the week was worked in Quebec
    return locale.get(f"breakdown.reason.{key}")


def _others(outcome, rule: str | None, rows_by: dict[str, float], scope: dict[str, str],
            locale: dict[str, str]) -> list[dict]:
    """Rules a record's answer of false settled to no (5.30 rule 5): each could reach the week if the
    answer were wrong, so the card names it with the hours worked in its jurisdiction, in the order
    the places first appear in the week."""
    settled = {}
    for fact, value in _resolve_step(outcome).get("answered", {}).items():
        other = _RULE_OF.get(fact)
        if value is False and other and other != rule and f"breakdown.other.{fact}" in locale:
            settled[RULES[other][0]] = (other, fact)
    out = []
    for jurisdiction, hours in rows_by.items():
        if jurisdiction in settled:
            other, fact = settled[jurisdiction]
            out.append({"name": _NAMES[jurisdiction], "citation": scope.get(other), "hours": _number(hours),
                        "text": locale[f"breakdown.other.{fact}"].format(hours=_number(hours))})
    return out


def _looks_to(employer_in: tuple[str, ...], worked_in, scope: dict[str, str], locale: dict[str, str]) -> list[dict]:
    """Nothing governs and nothing is left to ask: the scope rule of each jurisdiction where the
    employer is present and no hours were worked, with why it does not reach the work (its verdict was
    already no). A jurisdiction with hours is left out: when an answer set it aside, others names it."""
    out = []
    for jurisdiction in (j for j in employer_in if j not in worked_in):
        for code, (j, _) in RULES.items():
            if j == jurisdiction and f"breakdown.looks_to.{code}" in locale:
                out.append({"name": _NAMES[j], "citation": scope.get(code),
                            "text": locale[f"breakdown.looks_to.{code}"]})
    return out


def _nothing_engaged(outcome) -> bool:
    """Every scope rule returned no: the resolve step considered none (5.30 rule 5). A refusal with
    rules still engaged and nothing to ask (dual jurisdiction, a prototype candidate) is not this."""
    step = _resolve_step(outcome)
    return outcome.jurisdiction is None and "considered" in step and not step["considered"]


def _not_ingested(outcome) -> bool:
    """NOT_COVERED because the governing law's text is not loaded: the coverage step found nothing ingested."""
    step = next((s for s in outcome.trace if s.get("step") == "coverage"), None)
    return outcome.reason_code == "NOT_COVERED" and step is not None and not step.get("ingested")


def _laws(codes: list[str]) -> list[str]:
    return list(dict.fromkeys(_NAMES[RULES[c][0]] for c in codes if c in RULES))


def _note(outcome, amount: dict | None, governing: str | None, total, one_place: bool,
          locale: dict[str, str]) -> str:
    one = ".one" if one_place else ""
    if governing is None and _nothing_engaged(outcome):
        return locale["breakdown.note.none"].format(total=total)
    if governing is None and not _resolve_step(outcome).get("clarify"):
        laws = _laws(_resolve_step(outcome).get("considered", []))
        if len(laws) == 1:
            return locale["breakdown.note.one_open"].format(law=laws[0], total=total)
        return locale["breakdown.note.several"].format(laws=" and ".join([", ".join(laws[:-1]), laws[-1]]), total=total)
    if governing is None:
        return locale["breakdown.note.unresolved"].format(total=total)
    if _not_ingested(outcome):
        return locale["breakdown.note.not_covered"].format(governing=governing, total=total)
    if amount and not _plain_weekly(amount):
        return locale["breakdown.note.rule" + one].format(total=total)
    if amount:
        return locale["breakdown.note.answer" + one].format(threshold=_number(amount["threshold"]), total=total)
    return locale["breakdown.note.governs" + one].format(total=total)


def _plain_weekly(amount: dict) -> bool:
    """Overtime is total minus the weekly threshold only under the plain weekly rule with no daily cap;
    Alberta's greater-of rule and British Columbia's daily cap count differently (5.30, verifier pass 3)."""
    return amount.get("rule", "weekly") == "weekly" and not amount.get("capped")


def breakdown(record, outcome, amount: dict | None, citation: str | None, locale: dict[str, str],
              scope: dict[str, str] | None = None, employer_in: tuple[str, ...] = ()) -> dict | None:
    """The block for a record with shift entries; None for a record without. `citation` is the
    governing rule's scope citation as its instrument row stores it; `scope` maps rule codes to
    theirs, and `employer_in` lists the jurisdictions where the employer is present (5.30 rule 5)."""
    if record is None or not record.shifts:
        return None
    total = _number(sum(s.hours for s in record.shifts))
    rule = governing_rule(outcome)
    governing = _NAMES.get(outcome.jurisdiction) if rule else None
    decided = {"citation": citation, "reason": _reason(outcome, rule, {s.jurisdiction for s in record.shifts}, locale)} if rule else None
    owed = amount if amount else {}
    rows_by: dict[str, float] = {}
    for s in record.shifts:
        rows_by[s.jurisdiction] = rows_by.get(s.jurisdiction, 0) + s.hours
    nothing_left = governing is None and _nothing_engaged(outcome)
    return {"rows": _rows(record), "total": total, "governing": governing, "decided_by": decided,
            "others": _others(outcome, rule, rows_by, scope or {}, locale),
            "looks_to": _looks_to(employer_in, rows_by, scope or {}, locale) if nothing_left else [],
            "threshold": _number(owed["threshold"]) if owed and _plain_weekly(owed) else None,
            "rule": owed.get("rule") if owed else None,
            "overtime": _number(owed["owed"]) if owed else None,
            "rate": owed.get("rate"),
            "note": _note(outcome, amount, governing, total, len(rows_by) == 1, locale)}
