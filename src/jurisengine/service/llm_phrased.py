"""The model-phrased generator (DESIGN 5.23). Code gates the sections; the model writes one to
three plain sentences about them; code composes the answer with verbatim quote lines. Any
rejection, API failure, missing key or budget stop returns the extractive answer with a reason
code, so the answer path never fails because the model did."""
import json
import os
import tempfile
from collections.abc import Callable, Mapping
from datetime import date
from pathlib import Path

from ..reference import display_name
from ..sim.budget import CAP_USD, Budget, BudgetExceeded, BudgetLockLeft, default_path
from . import llm_check, llm_client
from .generator import Draft, Retrieved, extractive_answer
from .jurisdiction_names import name_of
from .llm_client import (MAX_OUTPUT_TOKENS, PINS, TIMEOUT_S, ApiError, ApiTimeout, ModelPin, headers,
                         reply_cost, reply_text, request_body)

PROMPT_VERSION = "llm_phrased.v2"  # v1 kept: both models computed amounts with it (DECISIONS)
PROMPT = (Path(__file__).parent / "prompts" / f"{PROMPT_VERSION}.txt").read_text(encoding="utf-8")
TOP_K = 3  # the gated set: the same hits the extractive answer quotes
KEY_VAR = "OPENROUTER_API_KEY"
COSTS_VAR = "JRAG_COSTS_PATH"
CAP_VAR = "JRAG_COSTS_CAP"
LLM_CAP_USD = 5.0  # this generator's default cap (task JE_14nov_llm); JRAG_COSTS_CAP may lower it

Transport = Callable[[dict, dict, float], dict]


def make_llm_phrased(question: str, *, pin: ModelPin = PINS["flash-lite"], transport: Transport | None = None,
                     budget: Budget | None = None, env: Mapping[str, str] = os.environ,
                     computed: Mapping[str, str] | None = None):
    """A generator with the pipeline's signature for one question."""
    values = dict(computed or {})

    def llm_phrased(hits: list[Retrieved], jurisdiction: str, as_of: date, locale: dict[str, str]) -> Draft:
        gated = hits[:TOP_K]
        if not gated:
            return Draft("", [])
        meta: dict = {"answered_by": "llm_phrased", "model": pin.model, "prompt": PROMPT_VERSION}
        try:
            draft, relied_on, summary, cost = _ask(question, gated, jurisdiction, as_of, locale, pin, transport,
                                          budget, env, values)
        except _Fallback as stop:
            fallback = extractive_answer(hits, jurisdiction, as_of, locale)
            meta.update(answered_by="extractive", fallback=stop.reason)
            if stop.rejected:  # the cited IDs outside the gated set, for the card's blocked line (5.31)
                meta["rejected"] = stop.rejected
            if stop.cost is not None:  # a rejected reply was still charged
                meta["cost_usd"] = stop.cost
            return Draft(fallback.text, fallback.cited_ids, meta)
        meta["relied_on"] = relied_on
        meta["summary"] = summary  # the validated sentences, for the card's summary (5.25)
        if cost is not None:
            meta["cost_usd"] = cost
        return Draft(draft.text, draft.cited_ids, meta)

    return llm_phrased


class _Fallback(Exception):
    def __init__(self, reason: str, cost: float | None = None, rejected: list[str] | None = None):
        super().__init__(reason)
        self.reason, self.cost, self.rejected = reason, cost, rejected or []


def _ask(question, gated, jurisdiction, as_of, locale, pin, transport, budget, env, computed):
    key = env.get(KEY_VAR, "")
    if not key:
        raise _Fallback("no_key")
    user = _user_message(question, gated, jurisdiction, computed)
    _charge(budget or _default_budget(env), pin, user)
    try:
        send = transport or llm_client.http_transport  # looked up per call, so a test can replace it
        body = send(request_body(pin, PROMPT, user), headers(key), TIMEOUT_S)
        content = reply_text(body)
    except ApiTimeout:
        raise _Fallback("timeout") from None
    except Exception:  # ApiError and anything a transport raises: the answer never fails (5.23)
        raise _Fallback("api_error") from None
    try:
        cost = reply_cost(body)
    except Exception:  # never let the cost field break the answer
        cost = None
    try:
        draft, relied_on, summary = _checked(content, gated, jurisdiction, as_of, locale, computed)
    except _Fallback as stop:
        raise _Fallback(stop.reason, cost, stop.rejected) from None
    except Exception:  # any unexpected reply shape: the answer never fails (5.23)
        raise _Fallback("bad_output", cost) from None
    return draft, relied_on, summary, cost


def _user_message(question, gated, jurisdiction, computed) -> str:
    return json.dumps({
        "question": question,
        "jurisdiction": {"code": jurisdiction, "name": name_of(jurisdiction)},
        "sections": [{"id": h.section_id, "citation": h.citation, "text": h.text} for h in gated],
        "computed": computed,
    }, ensure_ascii=False)


def _charge(budget: Budget, pin: ModelPin, user: str) -> None:
    estimate = (len(PROMPT) + len(user)) / 3 * pin.usd_per_prompt_token + MAX_OUTPUT_TOKENS * pin.usd_per_output_token
    try:
        budget.charge(estimate, f"llm_phrased {pin.model}")
    except (BudgetExceeded, BudgetLockLeft):
        raise _Fallback("budget") from None


def _default_budget(env: Mapping[str, str]) -> Budget:
    """The 6.3 budget; JRAG_COSTS_PATH moves its file, JRAG_COSTS_CAP lowers its cap (never above
    the owner's CAP_USD: Budget rejects that). A cap that is not a number stops the call."""
    path = Path(env[COSTS_VAR]) if env.get(COSTS_VAR) else default_path()
    if not env.get(COSTS_VAR) and not _writable(path.parent):  # e.g. the hosted function (5.23)
        path = Path(tempfile.gettempdir()) / "jrag_costs.json"
    try:
        cap = float(env.get(CAP_VAR, LLM_CAP_USD))
        return Budget(path, cap=cap)
    except ValueError:
        raise _Fallback("budget") from None


def _writable(directory: Path) -> bool:
    """True when the costs file's folder exists and can be written, or can be created."""
    while not directory.exists():
        if directory.parent == directory:
            return False
        directory = directory.parent
    return os.access(directory, os.W_OK)


def _checked(content, gated, jurisdiction, as_of, locale, computed) -> tuple[Draft, list[str], str]:
    parsed = llm_check.parse_reply(content)
    if parsed is None:
        raise _Fallback("bad_output")
    sentences, cited_ids = parsed
    reason = llm_check.sentences_problem(sentences) or llm_check.cited_problem(cited_ids, gated)
    if reason:
        gated_ids = {h.section_id for h in gated}
        rejected = [c for c in dict.fromkeys(cited_ids) if c not in gated_ids] if reason == "cited_outside_set" else []
        raise _Fallback(reason, rejected=rejected)
    # Code cites and quotes every gated section, as the extractive answer does: choosing what
    # to cite is retrieval's job (5.23; a model citing a subset dropped a needed section).
    text = _compose(sentences, gated, jurisdiction, as_of, locale)
    reason = llm_check.composed_problem(text, sentences, gated, jurisdiction, computed)
    if reason:
        raise _Fallback(reason)
    return Draft(text, [h.section_id for h in gated]), list(dict.fromkeys(cited_ids)), sentences


def _compose(sentences, cited, jurisdiction, as_of, locale) -> str:
    intro = locale["answer.intro"].format(jurisdiction_name=display_name(jurisdiction), as_of=as_of.isoformat())
    lines = [intro, sentences]
    lines += [locale["answer.quote"].format(citation=h.citation, text=h.text) for h in cited]
    lines.append(locale["answer.disclaimer"])
    return "\n".join(lines)
