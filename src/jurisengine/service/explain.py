"""Section explanation as a query type (DESIGN 5.29): "what does s. N say" is answered from that
section's own text in the resolved jurisdiction, through the same draft and D3 check as any answer.
A named Act must name the loaded statute; otherwise the question is refused, never answered from
another Act (blind pass 1 on #174: "the Code" for an Ontario worker had been answered from the ESA)."""
import re
from dataclasses import dataclass

from ..reference import JURISDICTIONS
from .retrieval import fold

_VERBS = r"say|says|mean|means|provide|provides|cover|covers|require|requires|state|states|set out|sets out"
_SHAPE = re.compile(
    r"(?:please\s+)?(?:explain|what\s+does|what\s+do)\s+(?:section|s\.)\s*(\d+(?:\.\d+)*)((?:\s*\([0-9a-z.]+\))*)"
    rf"(?:\s+of\s+(.+?))?(?:\s+(?:{_VERBS}))?\s*[?.]?\s*")
# words that start a further clause after the Act's name ("of the ESA for managers", "... please")
_CLAUSE = re.compile(r"\b(?:say|says|mean|means|provide|provides|cover|covers|about|and|how|apply|applies|to me|"
                     r"please|for|when|if|in my|on my)\b")
_NAMES = {j["code"]: j["name"] for j in JURISDICTIONS}
# Each loaded jurisdiction's statute: its instrument, its kind ("act" or "code") and the names people
# use for it (5.29). Checked against data/seed/instrument.csv and data/corpus, 15 Nov 2026. A name
# matches only its own instrument, so an ingested regulation is never quoted as the Act (pass 3 on #174).
STATUTES = {
    "CA-ON": ("on-esa-2000", "act", {"employment standards act", "esa"}),
    "CA-BC": ("bc-esa-1996", "act", {"employment standards act", "esa"}),
    "CA-AB": ("ab-esc-2000", "code", {"employment standards code", "esc"}),
    "CA": ("ca-clc-1985", "code", {"canada labour code", "labour code", "clc"}),
}
_PLACE_WORDS = ("british columbia", "ontario", "alberta", "canada", "federal", "of", "the")


@dataclass(frozen=True)
class ExplainQuery:
    number: str
    act: str | None  # folded, without a leading "the"
    label: str = ""  # a bracketed part, "(1)" in "s. 22(1)"


def explain_query(question: str) -> ExplainQuery | None:
    found = _SHAPE.fullmatch(fold(question).strip())
    if found is None:
        return None
    act = found.group(3)
    if act is not None:
        act = re.sub(r"^the\s+", "", act.strip())
        if _CLAUSE.search(act):  # "of the Act say about overtime": a question about something else
            return None
    return ExplainQuery(found.group(1), act, re.sub(r"\s+", "", found.group(2) or ""))


def short_cite(citation: str) -> str:
    """The instrument part of a citation: "ESA 2000, s. 67.2" -> "ESA 2000"."""
    return citation.split(", s.")[0].strip()


# Abbreviations of each loaded jurisdiction and of its statute volumes, after full stops become spaces
# ("B.C." -> "b c", "R.S.C." -> "r s c"): its own are dropped, another's never match (#175 item 7)
_ABBREVIATIONS = {  # a run of three or more initials is joined first ("r s b c" -> "rsbc")
    "CA-BC": ("rsbc", "sbc", "b c", "bc"),
    "CA-ON": ("rso", "s o", "ont"),
    "CA-AB": ("rsa", "s a", "alta"),
    "CA": ("rsc", "s c"),
}
# Each loaded instrument's chapter in its volume, from its corpus header's @title (data/corpus, read
# 15 Nov 2026): within a volume the chapter names the Act, so another chapter never matches (pass 2 on #183)
CHAPTERS = {"on-esa-2000": "41", "bc-esa-1996": "113", "ab-esc-2000": "e-9", "ca-clc-1985": "l-2",
            "nb-esa-1982": "e-7.2"}  # New Brunswick, read 17 Nov 2026; not in STATUTES (5.29 not extended)
# a chapter is a letter-number ("e-9", "l-2") or one to three digits; four digits after "c" are the year
# of an "S.C." volume ("s c 1985"), not a chapter (pass 3 on #183)
# a decimal letter-number chapter ("e-7.2") is read whole: its full stop is kept as "_" before the name is
# spaced, so only a full stop between the digits makes one (verifier pass 1 and delta check on #204)
_CHAPTER = re.compile(r"\b(?:c|ch|chapter)\s+([a-z]-?\d+(?:_\d+)?|\d{1,3})\b")
_DECIMAL_CHAPTER = re.compile(r"\b([a-z]-?\d+)\.(\d+)\b", re.I)


def _spaced(act: str) -> str:
    """The name with possessives dropped, full stops as spaces, and a run of three or more single letters
    joined inside each comma- or bracket-separated part: "ontario's esa" -> "ontario esa", "b.c. esa" ->
    "b c esa", "e.s.a. (ontario)" -> "esa ontario", "e.s.a., s.o. 2000" -> "esa s o 2000"; a bare "so",
    "sa" or "sc" before a year is the volume ("so 2000" -> "s o 2000") (passes 1 and 2 on #183)."""
    text = re.sub(r"[‐-―]", "-", re.sub(r"'s\b", "", act))  # dash variants ("E–9") fold (pass 3)
    joined = []
    for part in re.split(r"[,()\[\]]", text):
        run = []
        for word in part.replace(".", " ").split() + [""]:
            if len(word) == 1 and word.isalpha():
                run.append(word)
                continue
            joined += ["".join(run)] if len(run) >= 3 else run
            run = []
            if word:
                joined.append(word)
    return re.sub(r"\bs([oac])\s+(?=\d{4}\b)", r"s \1 ", " ".join(joined))


def _names_another_chapter(act: str, section_id: str) -> bool:
    """A chapter in the name must be the instrument's own ("c. 41" is Ontario's ESA, never BC's)."""
    kept = _DECIMAL_CHAPTER.sub(r"\1_\2", act)
    chapters = [c.replace("_", ".") for c in _CHAPTER.findall(_spaced(kept))]
    return bool(chapters) and any(c != CHAPTERS.get(section_id.split(":")[0]) for c in chapters)


def _plain(act: str, jurisdiction: str = "") -> str:
    """The Act's name without punctuation, years, a chapter ("c. 41", "ch. 41"), place words or the
    jurisdiction's own abbreviations: for Ontario, "ontario employment standards act, 2000" becomes
    "employment standards act" and "esa, s.o. 2000, c. 41" becomes "esa". The year and chapter are checked
    against the instrument before this (_names_another_year, _names_another_chapter)."""
    text = re.sub(r"\b\d{4}\b", " ", _spaced(act))
    text = _CHAPTER.sub(" ", text)
    for word in (*_ABBREVIATIONS.get(jurisdiction, ()), *_PLACE_WORDS):
        text = re.sub(rf"\b{word}\b", " ", text)
    return " ".join(text.split())


def _names_another_place(act: str, jurisdiction: str) -> bool:
    """True when the Act's name carries a province or territory other than the resolved one, by name or
    abbreviation ("the Ontario ESA" or "the ESA, S.O. 2000" asked for a BC worker)."""
    spaced = _spaced(act)
    own = {fold(_NAMES.get(jurisdiction, ""))} | ({"canada", "federal"} if jurisdiction == "CA" else set())
    places = [fold(name.split(" (")[0]) for name in _NAMES.values()] + ["federal"]  # pass 2 on #174
    if any(place not in own and re.search(rf"\b{re.escape(place)}\b", spaced) for place in places):
        return True
    return any(re.search(rf"\b{abbreviation}\b", spaced)
               for other, abbreviations in _ABBREVIATIONS.items() if other != jurisdiction
               for abbreviation in abbreviations)


def _year_of(section_id: str) -> str | None:
    """The instrument's year from its id: "on-esa-2000:s22" -> "2000"."""
    found = re.search(r"-(\d{4}):", section_id)
    return found.group(1) if found else None


def _names_another_year(act: str, section_id: str) -> bool:
    """A year in the name must be the instrument's own: "ESA 2000" is Ontario's Act, never BC's (1996),
    so a year is a name, not noise (pass 2 on #174)."""
    years = re.findall(r"\b\d{4}\b", act)
    return bool(years) and any(year != _year_of(section_id) for year in years)


def act_matches(act: str, citation: str, jurisdiction: str, section_id: str = "") -> bool:
    instrument, kind, names = STATUTES.get(jurisdiction, (None, None, set()))
    if (_names_another_place(act, jurisdiction) or _names_another_year(act, section_id)
            or _names_another_chapter(act, section_id)):
        return False
    plain = _plain(act, jurisdiction)
    own_statute = section_id.split(":")[0] == instrument  # the names below name this instrument only
    if plain in ("act", "this act", "code"):
        return own_statute and plain.split()[-1] == kind  # "the Code" never names an Act, nor "the Act" a Code
    return (own_statute and plain in names) or plain == _plain(fold(short_cite(citation)))


def _hits(query, ports, instrument_ids, as_of):
    """Each instrument's hit for the question's provision: the named subsection when one is named
    (never its parent section in its place: pass 2 on #174), else the section."""
    provision = f"s{query.number}{query.label}"
    return [h for h in (ports.section_hit(f"{i}:{provision}", as_of) for i in instrument_ids) if h]


def answer_section(query: ExplainQuery, request, ports, locale, generate, jurisdiction, instrument_ids,
                   trace, tested, timings):
    from .pipeline import _refuse, generate_and_validate
    hits = _hits(query, ports, instrument_ids, request.as_of)
    if not hits and query.label:  # the section exists (5.15); the subsection asked about does not
        provision = query.number + query.label
        trace.append({"step": "sections", "named": [provision], "absent": [provision]})
        outcome = _refuse("NO_SUPPORT", jurisdiction, locale, trace)
        outcome.text = locale["absent_section"].format(sections=provision)
        return outcome
    if not hits:  # 5.15 found the section in force; it has no text to answer from
        return _refuse("NO_SUPPORT", jurisdiction, locale, trace)
    if query.act is not None:
        matched = [h for h in hits if act_matches(query.act, h.citation, jurisdiction, h.section_id)]
        if not matched:
            trace.append({"step": "explain", "act": query.act, "matched": None})
            outcome = _refuse("NO_SUPPORT", jurisdiction, locale, trace)
            outcome.text = locale["explain.act_not_matched"].format(
                jurisdiction=_NAMES.get(jurisdiction, jurisdiction),
                acts=", ".join(sorted({short_cite(h.citation) for h in hits})))
            return outcome
        hits = matched
    if len(hits) > 1:
        trace.append({"step": "explain", "candidates": [h.section_id for h in hits]})
        outcome = _refuse("NO_SUPPORT", jurisdiction, locale, trace)
        outcome.text = locale["explain.ambiguous"].format(citations="; ".join(h.citation for h in hits))
        return outcome
    trace.append({"step": "explain", "section": hits[0].section_id})
    return generate_and_validate(request, ports, locale, generate, jurisdiction, trace, tested, timings, hits)
