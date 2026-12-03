"""check_terms (DESIGN section 4, check 6; 5.13, 5.18): each term row is complete, unique, in
English or French, drawn from an ingested instrument of its own jurisdiction whose loaded text
prints both terms, routes to a confirmed topic cell there, and is not already placed in a topic by
the English rules."""
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import date

from ..service.concepts import COLUMNS as CONCEPT_COLUMNS
from ..service.retrieval import terms
from ..service.terms import COLUMNS, contains_term
from ..service.topics import classify
from .common import Snapshot, blank, rows

Pair = Mapping[str, str]
LANGS = ("en", "fr")


def check_terms(snapshot: Snapshot, pairs: Sequence[Pair], rules: list[dict]) -> list[str]:
    counts = Counter(p.get("id") for p in pairs)
    problems: list[str] = []
    for number, pair in enumerate(pairs, start=1):
        name = f"term pair {pair['id']}" if not blank(pair.get("id")) else f"term pair row {number}"
        found = _missing(pair) + _lang(pair) + _duplicate(pair, counts) + _instrument(snapshot, pair) \
            + _source_text(snapshot, pair) + _topic(snapshot, pair) + _english_rules(pair, rules)
        problems += [f"{name}: {p}" for p in found]
    return problems


def _missing(pair: Pair) -> list[str]:
    return [f"missing {column}" for column in COLUMNS if blank(pair.get(column))]


def _lang(pair: Pair) -> list[str]:
    lang = pair.get("lang")
    return [] if blank(lang) or lang in LANGS else [f"lang {lang} is not en or fr"]


def _duplicate(pair: Pair, counts: Counter) -> list[str]:
    return ["duplicate id"] if not blank(pair.get("id")) and counts[pair["id"]] > 1 else []


def _instrument(snapshot: Snapshot, pair: Pair) -> list[str]:
    """Ingested (D8) and of the pair's jurisdiction."""
    inst = next((i for i in rows(snapshot, "instrument") if i["id"] == pair.get("instrument_id")), None)
    if inst is None or inst["ingest_status"] != "ingested":
        return [f"instrument {pair.get('instrument_id')} is not ingested"]
    if inst["jurisdiction"] != pair.get("jurisdiction"):
        return [f"instrument {inst['id']} belongs to {inst['jurisdiction']}, not {pair.get('jurisdiction')}"]
    return []


def _source_text(snapshot: Snapshot, pair: Pair) -> list[str]:
    """The source section is the instrument's, `source_citation` is its citation, and its loaded
    text holds the English term as whole words (as the matcher reads words, 5.13) and the row's
    term: a French term in parentheses, exactly as the source prints it; an English term as whole
    words (5.18)."""
    section_id = pair.get("source_section")
    section = next((s for s in rows(snapshot, "section") if s["id"] == section_id), None)
    if section is None or section["instrument_id"] != pair.get("instrument_id"):
        return [f"section {section_id} is not a section of {pair.get('instrument_id')}"]
    problems = []
    if not blank(pair.get("source_citation")) and pair["source_citation"] != section["citation"]:
        problems.append(f'source_citation "{pair["source_citation"]}" is not the citation of '
                        f'{section_id} ("{section["citation"]}")')
    text = section.get("text") or ""
    english, term = pair.get("term_en") or "", pair.get("term") or ""
    if not blank(english) and not terms(english):  # retrieval would need no word at all (5.13)
        problems.append(f'term_en "{english}" has no content words')
    elif not blank(english) and not contains_term(text, english):
        problems.append(f'section {section_id} text has no "{english}"')
    if blank(term):
        return problems
    if pair.get("lang") == "en" and not contains_term(text, term):
        problems.append(f'section {section_id} text has no "{term}"')
    elif pair.get("lang") != "en" and f"({term})" not in text:
        problems.append(f'section {section_id} text has no "({term})"')
    return problems


def _topic(snapshot: Snapshot, pair: Pair) -> list[str]:
    confirmed = any(c["topic"] == pair.get("topic") and c["jurisdiction"] == pair.get("jurisdiction")
                    and c["status"] == "confirmed" for c in rows(snapshot, "topic_cell"))
    return [] if confirmed else [f"topic {pair.get('topic')} has no confirmed cell in {pair.get('jurisdiction')}"]


def _english_rules(pair: Pair, rules: list[dict]) -> list[str]:
    """A term any English rule matches would never reach the term-pair path (5.13)."""
    term = pair.get("term") or ""
    if blank(term) or not any(classify(term, [rule]) for rule in rules):
        return []
    return [f'the English topic rules match "{term}"']


def check_concept_scope(snapshot: Snapshot, concepts: Sequence[Pair], locale: Mapping[str, str],
                        rules: list[dict]) -> list[str]:
    """The concept_scope rows (DESIGN 5.18, test 6): complete, with an ISO read date and a known
    language; the topic has an English rule, a locale name and the NOT_COVERED text, and no cell in
    the row's jurisdiction; and the row names no ingested instrument, by URL or by citation, so it
    can never stand in for a provision that is loaded."""
    topics = {r["topic"] for r in rules}
    cells = {(c["topic"], c["jurisdiction"]) for c in rows(snapshot, "topic_cell")}
    ingested = [i for i in rows(snapshot, "instrument") if i.get("ingest_status") == "ingested"]
    problems: list[str] = []
    for row in concepts:
        name = f"concept row {row.get('topic')}/{row.get('jurisdiction')}"
        found = _concept_fields(row) + _concept_topic(row, topics, cells, locale) + _names_ingested(row, ingested)
        problems += [f"{name}: {p}" for p in found]
    return problems


def _concept_fields(row: Pair) -> list[str]:
    found = [f"missing {column}" for column in CONCEPT_COLUMNS if blank(row.get(column))]
    lang, read = row.get("lang"), row.get("read_date")
    if not blank(lang) and lang not in LANGS:
        found.append(f"lang {lang} is not en or fr")
    if not blank(read):
        try:
            date.fromisoformat(read)
        except ValueError:
            found.append(f"read_date {read} is not an ISO date")
    return found


def _concept_topic(row: Pair, topics: set[str], cells: set, locale: Mapping[str, str]) -> list[str]:
    topic, jurisdiction = row.get("topic"), row.get("jurisdiction")
    found = [] if topic in topics else [f"topic {topic} has no English topic rule"]
    if f"topic.{topic}" not in locale:
        found.append(f"locale has no topic.{topic}")
    if "not_covered.concept" not in locale:
        found.append("locale has no not_covered.concept")
    if (topic, jurisdiction) in cells:  # a cell answers from loaded text; the row would never apply
        found.append(f"topic {topic} has a cell in {jurisdiction}")
    return found


def _names_ingested(row: Pair, ingested: list[Mapping[str, str]]) -> list[str]:
    url, citation = _document(row.get("url") or ""), (row.get("citation") or "").casefold()
    for inst in ingested:
        urls = {_document(inst.get(k) or "") for k in ("source_url", "scope_url")} - {""}
        title = (inst.get("title") or "").split(",")[0].strip().casefold()
        if url in urls or (title and citation.startswith(title)):
            return [f"names ingested instrument {inst['id']}"]
    return []


def _document(url: str) -> str:
    """The document a URL points into: no fragment, and no final per-section or full-text page
    (Justice Laws serves one statute as FullText.html and as section-N.html pages)."""
    base = url.split("#")[0].rstrip("/")
    last = base.rsplit("/", 1)[-1]
    if last == "FullText.html" or last.startswith("section-") or last == "index.html":
        return base.rsplit("/", 1)[0]
    return base
