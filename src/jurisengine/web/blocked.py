"""The validator's block on the card (DESIGN 5.31): one locale sentence filled by code from the
generate step of the trace, never from model text. Shown only for the model path's rejections."""
from ..reference import JURISDICTIONS

_NAMES = {j["code"]: j["name"] for j in JURISDICTIONS}
_LEVELS = {j["code"]: j["level"] for j in JURISDICTIONS}
REJECTIONS = ("cited_outside_set", "ungrounded_number", "foreign_jurisdiction", "jurisdiction_code", "content",
              "bad_output")


def blocked_line(outcome, ports, as_of, locale: dict[str, str]) -> str | None:
    """The sentence for a rejected model draft; None when nothing was blocked (a clean model answer,
    the extractive default, or a fallback that is not the validator's verdict: no key, timeout, ...)."""
    step = next((s for s in outcome.trace if s.get("step") == "generate"), {})
    reason = step.get("fallback")
    if reason not in REJECTIONS:
        return None
    if reason != "cited_outside_set":
        return locale[f"blocked.{reason}"]
    return _outside_set(step.get("rejected", []), outcome.jurisdiction, ports, as_of, locale)


def _law_of(jurisdiction: str) -> str:
    """'federal' for the Canada Labour Code; the name of a province or territory otherwise."""
    return "federal" if _LEVELS.get(jurisdiction) == "federal" else _NAMES.get(jurisdiction, jurisdiction)


def _outside_set(rejected: list[str], jurisdiction: str, ports, as_of, locale: dict[str, str]) -> str:
    """The strongest reason among the rejected IDs: another jurisdiction, then not gated, then not
    in force, then unknown; a draft that named no section says so (5.31 after pass 1 on #181)."""
    if not rejected:
        return locale["blocked.cited_outside_set.none"]
    here = _law_of(jurisdiction)  # "not federal law" for a federal question (pass 2 on #181, S2)
    other, same, same_uncited, out_of_force = [], [], [], False
    for section_id in dict.fromkeys(rejected):  # each section named once (pass 3 on #181, S1)
        ref = ports.lookup(section_id)
        if ref is None:
            continue
        hit = ports.section_hit(section_id, as_of)
        if ref.jurisdiction != jurisdiction:  # jurisdiction first, then force (#184 (1))
            other.append((hit.citation if hit else None, ref.jurisdiction))
        elif hit is not None:
            same.append(hit.citation)
        elif _in_force(ref, as_of):
            same_uncited.append(section_id)  # in force, but no text to quote
        else:
            out_of_force = True
    if other:
        cited = [(c, j) for c, j in other if c]
        if not cited:
            laws = list(dict.fromkeys(_law_of(j) for _, j in other))
            return locale[_key("wrong_jurisdiction.uncited", other)].format(
                other=_join(laws, locale), jurisdiction=here)
        laws = list(dict.fromkeys(_law_of(j) for _, j in cited))
        return locale[_key("wrong_jurisdiction", cited)].format(
            cited=_join([c for c, _ in cited], locale), other=_join(laws, locale), jurisdiction=here)
    if same:
        return locale[_key("not_gated", same)].format(cited=_join(same, locale), jurisdiction=here)
    if same_uncited:
        return locale[_key("not_gated.uncited", same_uncited)].format(jurisdiction=here)
    if out_of_force:
        return locale["blocked.cited_outside_set.not_in_force"]
    return locale["blocked.cited_outside_set.unknown"]


def _in_force(ref, as_of) -> bool:
    """[in_force_from, in_force_to), as the SQL function in_force_on (D1); in_force_from is NOT NULL."""
    end = ref.in_force_to
    return ref.in_force_from <= as_of and (end is None or as_of < end)


def _key(kind: str, items: list) -> str:
    """'which is' for one cited section, 'which are' for several (pass 2 on #181, S3)."""
    return f"blocked.cited_outside_set.{kind}" + (".many" if len(items) > 1 else "")


def _join(items: list[str], locale: dict[str, str]) -> str:
    """A, B and C."""
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + locale["list.and"] + items[-1]
