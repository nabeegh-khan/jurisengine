"""Named generators for the inspection and demo commands (DESIGN 5.2).

`extractive` is the default (D9). `cross_jurisdiction_double` is a demo double, not a
model: it takes the extractive draft and swaps its first citation for a fixed
section of another ingested jurisdiction, so the demo can show the D3
validator blocking a cross-jurisdiction citation end to end. The harness's
`run` command never reaches this registry."""
from datetime import date

from .generator import Draft, Retrieved, extractive_answer

# A real section of another jurisdiction: Ontario's 44-hour rule for a BC
# answer, BC's 40-hour rule for any other.
_FOREIGN = {"CA-BC": "on-esa-2000:s22(1)"}
_FOREIGN_DEFAULT = "bc-esa-1996:s35(1)"


def cross_jurisdiction_double(hits: list[Retrieved], jurisdiction: str, as_of: date,
                              locale: dict[str, str]) -> Draft:
    draft = extractive_answer(hits, jurisdiction, as_of, locale)
    if not draft.cited_ids:
        return draft
    foreign = _FOREIGN.get(jurisdiction, _FOREIGN_DEFAULT)
    return Draft(draft.text, [foreign, *draft.cited_ids[1:]])


GENERATORS = {"extractive": extractive_answer, "cross_jurisdiction_double": cross_jurisdiction_double}


def generator_named(name: str):
    if name not in GENERATORS:
        raise ValueError(f"unknown generator: {name}")
    return GENERATORS[name]


# DESIGN 5.23: a model generator is built per question (the pipeline's generate call carries
# no question), so it sits beside the registry above rather than in it.
MODEL_GENERATORS = ("llm_phrased",)
ALL_NAMES = tuple(sorted([*GENERATORS, *MODEL_GENERATORS]))
REAL_GENERATORS = ("extractive", *MODEL_GENERATORS)  # what `run` may measure: never the demo double (5.2)


def generator_for(name: str, question: str, model: str = "flash-lite"):  # DECISIONS 14 Nov
    """The named generator for one question; `model` picks a pinned model (llm_client.PINS)."""
    if name == "llm_phrased":
        from .llm_client import PINS
        from .llm_phrased import make_llm_phrased
        if model not in PINS:
            raise ValueError(f"unknown model: {model}")
        return make_llm_phrased(question, pin=PINS[model])
    return generator_named(name)
