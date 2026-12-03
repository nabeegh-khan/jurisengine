"""check_locales (DESIGN section 4, check 4; D5)."""
from collections.abc import Mapping

from ..reference import CLARIFY_CODES
from .common import Snapshot, rows


def check_locales(snapshot: Snapshot, locales: Mapping[str, Mapping[str, str]]) -> list[str]:
    """Every reason code (as `reason.<CODE>`), every clarifying-fact code (as `clarify.<code>`,
    DESIGN 5.3) when JURISDICTION_UNRESOLVED is a reason code, and every key used by any locale is in every locale;
    caveat keys name confirmed topic cells (DESIGN 5.7); silent keys name not_applicable cells (5.24)."""
    required = {f"reason.{r['code']}" for r in rows(snapshot, "reason_code")}
    if "reason.JURISDICTION_UNRESOLVED" in required:  # the refusal that carries clarify (DESIGN 5.3)
        required |= {f"clarify.{code}" for code in CLARIFY_CODES}
        required |= {f"fact.{code}" for code in CLARIFY_CODES}  # the page's statements (DESIGN 5.10)
    required |= {f"topic.{c['topic']}" for c in rows(snapshot, "topic_cell")}  # DESIGN 5.16
    for strings in locales.values():
        required |= set(strings)
    problems = [] if "en" in locales else ["locale en: missing"]  # D5: locales/en.json
    for name in sorted(locales):
        problems += [f"locale {name}: missing {key}"
                     for key in sorted(required - set(locales[name]))]
        problems += [f"locale {name}: {key} has a digit; answer numbers must come from cited sections"
                     for key, text in sorted(locales[name].items())
                     if key.startswith("answer.") and any(ch.isdigit() for ch in text)]  # DESIGN D3
        problems += _caveat_problems(snapshot, name, locales[name])
        problems += _silent_problems(snapshot, name, locales[name])
    return problems


def _caveat_problems(snapshot: Snapshot, name: str, strings: Mapping[str, str]) -> list[str]:
    """A caveat key `caveat.<topic>.<jurisdiction>` must name a confirmed topic cell (DESIGN 5.7).
    A snapshot without topic cells (a locale-only or questions-only run) cannot judge this."""
    cells = rows(snapshot, "topic_cell")
    if not cells:
        return []
    confirmed = {f"caveat.{c['topic']}.{c['jurisdiction']}" for c in cells if c["status"] == "confirmed"}
    return [f"locale {name}: {key} names no confirmed topic cell"
            for key in sorted(strings) if key.startswith("caveat.") and key not in confirmed]


def _silent_problems(snapshot: Snapshot, name: str, strings: Mapping[str, str]) -> list[str]:
    """A silent-statute key `silent.<topic>.<jurisdiction>` must name a not_applicable topic cell
    (DESIGN 5.24): a mistyped key would fall back to the generic refusal without a word."""
    cells = rows(snapshot, "topic_cell")
    if not cells:
        return []
    allowed = {f"silent.{c['topic']}.{c['jurisdiction']}" for c in cells if c["status"] == "not_applicable"}
    return [f"locale {name}: {key} names no not_applicable topic cell"
            for key in sorted(strings) if key.startswith("silent.") and key not in allowed]
