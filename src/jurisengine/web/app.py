"""The demo page's HTTP surface (DESIGN 5.10). One request, one response: a cited answer or a
refusal with its code. The answer comes from the section 5 pipeline unchanged; the amount is
arithmetic on the cited texts and the record's hours, shown outside the validated text."""
import os
from dataclasses import asdict
from functools import partial
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi import Request as HttpRequest
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..demo.amount import compute_amount
from ..demo.cited import provision_texts
from ..reference import display_name
from ..service.inspect import format_inspection
from ..service.trace_store import is_trace_id
from ..service.llm_phrased import KEY_VAR, make_llm_phrased
from ..service.locale import load_locale
from ..service.pipeline import Request, answer
from ..service.facts import in_force
from ..service.scope_rules import RULES, work_set
from .breakdown import breakdown, governing_rule
from .card import answer_card, refusal_card
from .locations import jurisdiction_of, location_hint
from .blocked import blocked_line
from .prepared import load_prepared
from .validator_check import load_check, recorded_generator
from .records import Record, load_records
from .roles import header_role, role_for_header, role_for_record
from .session import FixedSession

PAGE = Path(__file__).with_name("page.html")
QUESTION_MAX = 500  # characters; the page is for one plain question
FIELD_MAX = 100     # a record id or a typed place name


class AnswerBody(BaseModel):
    """Exactly one of record_id and location; nothing else (no hours, no role, no history)."""
    model_config = ConfigDict(extra="forbid")
    question: str
    record_id: str | None = Field(default=None, max_length=FIELD_MAX)
    location: str | None = Field(default=None, max_length=FIELD_MAX)

    @model_validator(mode="after")
    def one_location(self) -> "AnswerBody":
        if (self.record_id is None) == (self.location is None):
            raise ValueError("give record_id or location, not both and not neither")
        if not self.question.strip() or len(self.question) > QUESTION_MAX:
            raise ValueError(f"question must be 1 to {QUESTION_MAX} characters")
        return self


def _weekly_question(outcome) -> bool:
    """The weekly amount belongs only to an answer to a weekly-overtime question: a daily
    question answered from the weekly cell (5.6 fallback) gets no weekly figure as its headline."""
    if outcome.status != "answer":
        return False
    step = next((s for s in outcome.trace if s.get("step") == "topic"), {})
    return step.get("topic") == "overtime_weekly" and not step.get("fallback")


def _answer_and_store(request: Request, record: Record | None, locale, ports, store, generate=None):
    """One answer, its stored trace and its amount: the unit of work a session runs (and the
    deployed session may run again from the start, DESIGN 5.12). `generate` is set only by the
    validator check's fixed draft (5.31); no request chooses it."""
    if record is not None and record.shifts:
        _check_shifts(record, ports)  # before anything is answered or stored (5.30 rule 2)
    outcome = answer(request, ports, locale, generate or _generator(request.question))
    trace_id = store.put(request, outcome)
    amount = None
    if record is not None and _weekly_question(outcome):
        found = compute_amount(list(record.hours), provision_texts(ports, request.as_of, outcome))
        amount = asdict(found) if found else None
    card = _card(request, outcome, amount, locale, ports)
    block = breakdown(record, outcome, amount, _scope_citation(outcome, ports), locale,
                      _scope_citations(ports), _employer_in(record, ports)) if record is not None else None
    if block is not None:
        card["breakdown"] = block  # 5.30: computed in code, under the summary or the refusal's lead
    return outcome, trace_id, amount, card


def _scope_citation(outcome, ports) -> str | None:
    """The governing rule's scope citation as its instrument row stores it ("ESA 2000, s. 3(1)")."""
    rule = governing_rule(outcome)
    found = ports.instruments_for_rules((rule,)) if rule else []
    return found[0].scope_citation if found else None


def _scope_citations(ports) -> dict[str, str]:
    """Every scope rule's citation as its instrument row stores it (5.30 rule 5)."""
    return {i.scope_rule: i.scope_citation for i in ports.instruments_for_rules(tuple(RULES))}


def _check_shifts(record, ports) -> None:
    """The record's shift places must be its employment's work set on the as-of date, so the record
    never tells the resolver one story and the card another (5.30 rule 2)."""
    facts = ports.facts(record.person_id, record.employer_id)
    if {s.jurisdiction for s in record.shifts} != work_set(facts, record.as_of, record.as_of):
        raise HTTPException(500, "the record's shifts disagree with its employment record")


def _employer_in(record, ports) -> tuple[str, ...]:
    """Jurisdictions where the record's employer is present on the as-of date, as the resolver read them."""
    if not record.shifts:
        return ()
    found = ports.facts(record.person_id, record.employer_id).presences
    return tuple(sorted({p.jurisdiction for p in found if in_force(p, record.as_of)}))


def _card(request: Request, outcome, amount, locale, ports) -> dict:
    """The answer card (5.25), from the outcome and each cited provision's own text with its in-force
    descendants (the text the amount reads); no second retrieval (pass 2 on #170); after the timed answer."""
    if outcome.status != "answer":
        return refusal_card(outcome.text, outcome.reason_code)
    texts = provision_texts(ports, request.as_of, outcome)
    card = answer_card(outcome, texts, amount, request.question, request.as_of.isoformat(), locale)
    blocked = blocked_line(outcome, ports, request.as_of, locale)
    if blocked:
        card["blocked"] = blocked  # 5.31: the validator's verdict from the trace, never model text
    return card


def _generator(question: str):
    """DESIGN 5.23: the model-phrased generator when the key is in the function's environment;
    otherwise None, the pipeline's extractive default."""
    return make_llm_phrased(question) if os.environ.get(KEY_VAR) else None


def answered_by(outcome) -> str:
    """Which generator wrote the served text (5.23): the generate step's `answered_by`, else
    the extractive default; None for a refusal made before generation."""
    step = next((s for s in outcome.trace if s.get("step") == "generate"), None)
    return None if step is None else step.get("answered_by", "extractive")


def app_with(ports, store, records: dict[str, Record], lang: str = "en") -> FastAPI:
    """The app over open ports and a trace store (memory adapter, tests, local runs)."""
    return app_over(FixedSession(ports, store), records, lang)


def app_over(session, records: dict[str, Record], lang: str = "en") -> FastAPI:
    """The app over a session (session.py, held.py), which runs each request's database work
    under one lock, so a shared connection is never used by two requests at once."""
    locale = load_locale(lang)
    as_of = next(iter(records.values())).as_of
    app = FastAPI(title="JurisEngine demo", docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/", response_class=HTMLResponse)
    def page() -> str:
        return PAGE.read_text(encoding="utf-8")

    @app.get("/api/prepared")
    def list_prepared() -> list[dict]:  # DESIGN 5.27: the demo's questions, nothing typed live
        return load_prepared()

    @app.get("/api/records")
    def list_records() -> list[dict]:
        return [{"id": r.id, "label": r.label} for r in records.values()]

    @app.post("/api/answer")
    def post_answer(body: AnswerBody, http: HttpRequest) -> dict:
        header = header_role(http.headers.getlist("x-user-role"))  # 422 before the pipeline (5.26)
        record = None
        if body.record_id is not None:
            record = records.get(body.record_id)
            if record is None:
                raise HTTPException(404, "unknown record")
            role, step = role_for_record(record.role, header)
            request = Request(body.question, record.person_id, record.employer_id, None,
                              record.as_of, role=role, stated_roles=False, role_step=step,
                              answered=record.answered)
        else:
            role, step = role_for_header(header)
            request = Request(body.question, None, None, jurisdiction_of(body.location or ""), as_of,
                              role=role, stated_roles=False, role_step=step)
        return respond(request, record, body.location)

    def respond(request: Request, record, location, generate=None) -> dict:
        outcome, trace_id, amount, card = session.run(partial(_answer_and_store, request, record, locale,
                                                              generate=generate))
        response = asdict(outcome)
        # the missing facts as statements: the page names the fact, it never asks back (5.10)
        missing = [locale[f"fact.{c['code']}"] for c in outcome.clarify]
        response.update(trace_id=trace_id, amount=amount, as_of=request.as_of.isoformat(),
                        jurisdiction_name=display_name(outcome.jurisdiction),  # the reader's word (5.34)
                        generator=answered_by(outcome),
                        label=record.label if record else None, missing=missing, card=card,
                        location_hint=None if record else location_hint(location or "", locale))
        return response

    @app.post("/api/validator-check")
    def validator_check() -> dict:
        """DESIGN 5.31: no input; one fixed record and question, a prepared draft, the real validator."""
        check = load_check()
        record = records[check["record_id"]]
        role, step = role_for_record(record.role, None)
        request = Request(check["question"], record.person_id, record.employer_id, None,
                          record.as_of, role=role, stated_roles=False, role_step=step)
        return respond(request, record, None, recorded_generator(check["question"], check["draft"]))

    @app.get("/api/trace/{trace_id}")
    def get_trace(trace_id: str) -> dict:
        if not is_trace_id(trace_id):
            raise HTTPException(422, "not a trace id")
        try:
            request, outcome = session.run(lambda ports, store: store.get(trace_id))
        except KeyError:
            raise HTTPException(404, "unknown trace") from None
        stored = asdict(request)
        stored["as_of"] = request.as_of.isoformat()
        stored["period_from"] = request.period_from.isoformat() if request.period_from else None
        return {"trace_id": trace_id, "request": stored, "outcome": asdict(outcome),
                "inspection": format_inspection(request, outcome)}  # the CLI trace view (5.11)

    return app


def create_app(adapter: str, fixtures: Path, seed: Path, records: Path, lang: str = "en") -> FastAPI:
    """The memory-adapter app (tests, local runs). The deployed Postgres app is
    `jurisengine.web.deployed` (DESIGN 5.12)."""
    if adapter != "memory":
        raise ValueError("create_app builds the memory adapter; the Postgres app is jurisengine.web.deployed")
    from ..service.memory_ports import MemoryPorts
    from ..service.trace_store import MemoryTraceStore
    ports = MemoryPorts.from_files(sorted(Path(fixtures).glob("*.txt")), Path(seed), lang)
    return app_with(ports, MemoryTraceStore(), load_records(Path(records)), lang)
