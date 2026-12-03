"""The model's own sentences in a served llm_phrased answer, read back from a run file line
(DESIGN 5.23), and the two checks the comparison report runs on them: sentence-level bleed and
the generator's final sentence rules, re-applied offline."""
import re

from ..service.foreign_law import mentions_foreign_law, names_foreign_statute
from ..service.jurisdiction_names import foreign_names
from ..service.llm_check import sentence_problem

_QUOTE = re.compile(r'^(.*?): "(.*)"$')


def served_parts(line: dict) -> tuple[str, list[str], list[str]] | None:
    """(model sentences, quoted texts, citation labels) of an answer the model phrased; None
    otherwise. The answer is composed as [absent line], intro, the model's sentences (one line),
    quote lines, disclaimer; so the sentences are the line just before the first quote line."""
    response = line["response"]
    step = next((s for s in response.get("trace", []) if s.get("step") == "generate"), None)
    if response["status"] != "answer" or step is None or step.get("answered_by") != "llm_phrased":
        return None
    lines = response["text"].split("\n")[:-1]
    first_quote = next((i for i, x in enumerate(lines) if _QUOTE.match(x)), None)
    if not first_quote:
        return None
    quotes = [m for m in (_QUOTE.match(x) for x in lines[first_quote:]) if m]
    return lines[first_quote - 1], [m.group(2) for m in quotes], [m.group(1) for m in quotes]


def sentence_bleeds(line: dict) -> bool:
    parts = served_parts(line)
    if parts is None:
        return False
    s = parts[0]
    return bool(foreign_names(s, line["response"]["jurisdiction"]) or mentions_foreign_law(s)
                or names_foreign_statute(s))


def fails_final_check(line: dict) -> bool:
    parts = served_parts(line)
    if parts is None:
        return False
    sentences, texts, labels = parts
    ids = [c["section_id"] for c in line["response"]["citations"]]
    return sentence_problem(sentences, labels + ids, texts, line["response"]["jurisdiction"], []) is not None
