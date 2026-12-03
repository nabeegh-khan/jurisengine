"""The answer card (DESIGN 5.25): a fixed shape built in code from the pipeline's outcome. The model
supplies at most the summary sentences, and only when its reply passed 5.23's checks; every other
card string is code's: the template sentence, the citation strings and the statute snippets."""
import re

from ..reference import JURISDICTIONS

MAX_SNIPPET = 200  # before + bold + after
MAX_BOLD = 160
CONTEXT = 40       # characters of context on each side, trimmed to whole words
_NAMES = {j["code"]: j["name"] for j in JURISDICTIONS}
_SENTENCE_END = re.compile(r"[.?!](?= [A-Z])")
_CLAUSE_STOP = ".;:,("
_JOINS = frozenset({"and", "or"})
_CLAUSE_END = re.compile(r"[.;:,](?=\s|$)|\s+or\b")
_TEXT_SENTENCE_END = re.compile(r"[.;](?=\s)")
_WORD = re.compile(r"[a-zà-ÿ]+")
_STOP = frozenset({"this", "that", "with", "from", "have", "what", "when", "where", "which", "does", "will",
                   "shall", "would", "could", "should", "their", "there", "these", "those", "under", "much",
                   "many", "about", "into", "than", "then", "each", "every", "your", "they", "them", "been",
                   # words that name a provision, not its subject (pass 2 on #179: an explanation's
                   # "section" steered the bold to a sentence citing "section 133")
                   "section", "sections", "subsection", "subsections", "explain"})


# a reference word, then optionally a list of earlier references ("section 33 or", "ss. 13 to"), at
# the end of the text before a number: that number is a cross-reference, not a figure (#175 probe)
_REFERENCE = re.compile(r"(?:section|sections|subsection|subsections|paragraph|clause|part|item|schedule|"
                        r"regulation|s\.|ss\.)\s*(?:[\w.()]+\s*(?:,|or|and|to)\s*)*$", re.I)
_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
         "sixteen seventeen eighteen nineteen").split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()


_ABBREVIATIONS = frozenset({"s", "ss", "c", "r", "p", "pp", "no", "art", "para", "paras", "subs", "cl", "ch",
                            "reg", "regs", "sched", "sch", "ont", "st", "vol", "mr", "ms", "dr"})


def _ends_sentence(text: str, dot: int) -> bool:
    """A full stop ends a sentence unless it closes an abbreviation from a closed list ("c." in
    "c. L-2", "s.", "ss.") or one with a full stop inside ("R.S.C."); a number or a short word ends one
    (pass 3 on #170: "is 44." and "me." are sentence ends). A single capital letter is an initial ("O." in
    "O. Reg."); a leading bracket is ignored; "e.g." and "i.e." fall under the inner-full-stop rule."""
    if text[dot] != ".":
        return True
    token = text[:dot].rsplit(None, 1)[-1] if text[:dot].strip() else ""
    token = token.lstrip("([")
    initial = len(token) == 1 and token.isupper()  # "O." in "O. Reg. 285/01" (delta check on #170)
    return not initial and token.lower() not in _ABBREVIATIONS and "." not in token


def two_sentences(text: str) -> str:
    """The first two sentences: a sentence ends at . ? ! followed by a space and a capital letter,
    never after an abbreviation (pass 2 on #170: "c. L-2" in a statute citation)."""
    ends = [m.end() for m in _SENTENCE_END.finditer(text) if _ends_sentence(text, m.start())]
    return text[:ends[1]] if len(ends) >= 2 else text


def _in_words(number: str) -> str | None:
    """English words for a whole number under 100 ("40" -> "forty"), as statutes often write it."""
    if not number.isdigit() or int(number) >= 100:
        return None
    n = int(number)
    if n < 20:
        return _ONES[n]
    return _TENS[n // 10 - 2] + ("" if n % 10 == 0 else "-" + _ONES[n % 10])


def _occurrence(text: str, number: str) -> re.Match | None:
    """The first whole-token occurrence of the number (in digits, else in words) that is not a
    provision label, part of a longer number, or a cross-reference ("section 40")."""
    forms = [re.escape(number)] + ([re.escape(w)] if (w := _in_words(number)) else [])
    for form in forms:
        flags = re.I if form != re.escape(number) else 0
        for found in re.finditer(rf"(?<![\w(.,]){form}(?!\w|\)|\.\d|,\d)", text, flags):
            if not _REFERENCE.search(text[:found.start()]):
                return found
    return None


def _number_span(text: str, number: str) -> tuple[int, int] | None:
    found = _occurrence(text, number)
    if found is None:
        return None
    prefix = text[:found.start()]
    clause = max(prefix.rfind(c) for c in _CLAUSE_STOP) + 1
    words = list(re.finditer(r"\S+", prefix[clause:]))[-3:]
    # pass 3 on #170: the span starts after an "and"/"or" among those words, so "a day and forty
    # hours in a week" bolds the weekly limit only, never the daily one before it
    # #175 (5): an "and"/"or" between two numbers is a range ("between 40 and 44 hours"): kept
    joins = [i for i, w in enumerate(words) if w.group().lower() in _JOINS and not _is_range(words, i)]
    words = words[joins[-1] + 1:] if joins else words
    start = clause + words[0].start() if words else found.start()
    end_match = _CLAUSE_END.search(text, found.end())
    end = end_match.start() if end_match else len(text)
    return start, len(text[:end].rstrip())


def _is_range(words, i: int) -> bool:
    """An "and"/"or" with a number on each side (the one after it may be the figure itself, which
    follows the last word)."""
    before = i > 0 and _is_number_word(words[i - 1].group())
    after = i == len(words) - 1 or _is_number_word(words[i + 1].group())
    return before and after


def _is_number_word(word: str) -> bool:
    word = word.strip(",;:").lower()
    return word.isdigit() or word in _ONES or word in _TENS


def _is_list_label(text: str, dot: int) -> bool:
    """A full stop closing a list label: a number of one to three digits at the start of a line, of
    the text, or after a colon ("information:\n1. The name")."""
    found = re.search(r"(?:^|\n|:\s*)(\d{1,3})$", text[:dot])
    return text[dot] == "." and found is not None


def _sentences(text: str) -> list[tuple[int, int]]:
    spans, start = [], 0
    for m in _TEXT_SENTENCE_END.finditer(text):
        if not _ends_sentence(text, m.start()) or _is_list_label(text, m.start()):
            continue  # #175 (4): never after "s. 22" or "c. 41"; pass 2 on #179: nor after a list label "1."
        spans.append((start, m.end()))
        start = m.end()
    spans.append((start, len(text)))
    spans = [(a + len(text[a:b]) - len(text[a:b].lstrip()), b) for a, b in spans]
    return [(a, b) for a, b in spans if text[a:b].strip()]


def _content_words(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if len(w) >= 4 and w not in _STOP}


def _word_span(text: str, question: str) -> tuple[int, int]:
    wanted = _content_words(question)
    spans = _sentences(text) or [(0, len(text))]
    shared = [len(_content_words(text[a:b]) & wanted) for a, b in spans]
    best = max(range(len(spans)), key=lambda i: (shared[i], -i))
    start, end = spans[best] if shared[best] else spans[0]
    lead = re.match(r"(?:and|or)\s+", text[start:end], re.I)  # pass 3: never bold a leading conjunction
    return (start + lead.end(), end) if lead and start + lead.end() < end else (start, end)


def _cap_bold(text: str, start: int, end: int) -> tuple[int, int]:
    if end - start <= MAX_BOLD:
        return start, end
    cut = text.rfind(" ", start, start + MAX_BOLD + 1)
    return start, (cut if cut > start else start + MAX_BOLD)


def _before(text: str, start: int, room: int) -> int:
    begin = max(0, start - room)
    if begin > 0:
        space = text.find(" ", begin, start)
        begin = space + 1 if space != -1 else start
    while begin < start and text[begin].isspace():
        begin += 1
    return begin


def _after(text: str, end: int, room: int) -> int:
    stop = min(len(text), end + room)
    if stop < len(text):
        space = text.rfind(" ", end, stop + 1)
        stop = space if space != -1 else end
    while stop > end and text[stop - 1].isspace():
        stop -= 1
    return stop


def snippet_question(question: str, trace: list[dict]) -> str:
    """#175 (6): for a section explanation (5.29), the words after "section N of" name the Act, not
    the section's subject, so they are left out of the words the word rule matches. Only an "of" right
    after the section reference counts ("the hours of work section" keeps its words)."""
    if not any(step.get("step") == "explain" for step in trace):
        return question
    found = re.search(r"\b(?:section|s\.)\s*\d[\d.]*(?:\s*\([0-9a-z.]+\))*\s+of\s", question, re.I)
    return question[:found.end()].rsplit(" of", 1)[0] if found else question


def snippet(text: str, numbers: list[str], question: str) -> dict:
    """before + bold + after: an exact substring of `text`, at most MAX_SNIPPET characters."""
    full = next((s for s in (_number_span(text, n) for n in numbers) if s), None) or _word_span(text, question)
    start, end = _cap_bold(text, *full)
    bold_cut = end < full[1]
    room = MAX_SNIPPET - (end - start)
    after_end = end if bold_cut else _after(text, end, min(CONTEXT, room // 2))
    begin = _before(text, start, min(CONTEXT, room - (after_end - end)))
    return {"before": text[begin:start], "bold": text[start:end], "after": text[end:after_end],
            "cut_before": begin > 0, "cut_after": after_end < len(text)}


def _number(value) -> str:
    return str(int(value)) if float(value).is_integer() else str(value)


def _numbers(amount: dict | None) -> list[str]:
    """The computed numbers, in order; never the model's (so snippets never depend on model text)."""
    if not amount:
        return []
    found = [_number(amount[k]) for k in ("threshold", "daily_threshold", "cap") if amount.get(k) is not None]
    return list(dict.fromkeys(found))


def _step(outcome, name: str) -> dict:
    return next((s for s in outcome.trace if s.get("step") == name), {})


def model_summary(outcome) -> str | None:
    """The model's validated sentences, when llm_phrased answered (5.23); else None."""
    step = _step(outcome, "generate")
    if step.get("answered_by") != "llm_phrased" or not step.get("summary"):
        return None
    return two_sentences(step["summary"])


def template_summary(outcome, as_of: str, locale: dict[str, str]) -> str:
    topic_step = _step(outcome, "topic")
    topic = topic_step.get("fallback") or topic_step.get("topic")
    name = _NAMES.get(outcome.jurisdiction, outcome.jurisdiction)
    if topic and f"topic.{topic}" in locale:
        return locale["summary.template"].format(jurisdiction_name=name, as_of=as_of,
                                                 topic_name=locale[f"topic.{topic}"])
    return locale["summary.template_no_topic"].format(jurisdiction_name=name, as_of=as_of)


def answer_card(outcome, texts: list[tuple[str, str]], amount: dict | None, question: str, as_of: str,
                locale: dict[str, str]) -> dict:
    """The card for an answer: summary, then one snippet line per cited section, in citation order."""
    summary = model_summary(outcome)
    source = "model" if summary else "template"
    if summary is None:
        summary = template_summary(outcome, as_of, locale)
    numbers = _numbers(amount)
    name = _NAMES.get(outcome.jurisdiction, outcome.jurisdiction)
    lines = []
    for cited, (_, text) in zip(outcome.citations, texts):
        lines.append({"section_id": cited["section_id"], "citation": cited["citation"], "jurisdiction_name": name,
                      **snippet(text, numbers, snippet_question(question, outcome.trace))})
    return {"summary": summary, "summary_source": source, "citations": lines}


def refusal_card(text: str, code: str | None) -> dict:
    """A refusal's card: the served polite text (it already holds the plain reason) and the code."""
    return {"lead": text, "code": code}
