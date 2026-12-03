"""Command line for the answer service (DESIGN section 5). No UI.

  python -m jurisengine.service.cli ask [--adapter memory|postgres] [--fixtures DIR] --seed DIR (--jurisdiction J | --person P --employer E)
         [--as-of DATE] [--period-from DATE] [--generator NAME] QUESTION   (as-of defaults to today; DESIGN 5.8)
      prints the answer and its trace (the inspection command); --generator picks a named
      generator (DESIGN 5.2), default extractive; llm_phrased calls the pinned --model (5.23)
  python -m jurisengine.service.cli demo [--adapter memory|postgres] [--fixtures DIR] --seed DIR [--scenes FILE]
      runs the demo scenes (default data/demo/scenes.json); PASS/FAIL per scene, exit 1 on any FAIL
      (each scene carries its own as_of, so the demo gives the same result on any day)
  python -m jurisengine.service.cli run [--adapter memory|postgres] [--fixtures DIR] --seed DIR [--questions DIR] [--as-of DATE] [--generator NAME [--model M]] --out FILE
      answers every seed question (or every question in --questions, DESIGN 5.3); writes one JSON line {question_id, as_of, response} for the harness
  python -m jurisengine.service.cli score [--adapter memory|postgres] [--fixtures DIR] --seed DIR --questions DIR [--as-of DATE]
      scores a question set (the dev split, DESIGN D9): one PASS/FAIL line per question and a total

Storage: --adapter memory (default; needs --fixtures, D9) or --adapter postgres (DESIGN 5.4;
the database comes only from the environment variable JRAG_DATABASE_URL, D11).
"""
import argparse
import csv
import hashlib
import json
import sys
from dataclasses import asdict
from datetime import date
from pathlib import Path

from .adapters import ADAPTERS, open_ports
from .demo import check_scene, load_scenes
from .generators import ALL_NAMES, REAL_GENERATORS, generator_for, generator_named
from .llm_client import PINS
from .locale import load_locale
from .pipeline import Outcome, Request, answer
from .score import outcome_matches
from .inspect import format_inspection
from .trace_store import is_trace_id
from .trace_print import format_outcome

DEFAULT_SCENES = Path(__file__).resolve().parents[3] / "data" / "demo" / "scenes.json"


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return _dispatch(args)
    except (FileNotFoundError, ValueError) as error:  # bad paths or an unknown jurisdiction
        print(f"error: {error}", file=sys.stderr)
        return 2
    except Exception as error:  # a database error mid-run: class name only (D11)
        if type(error).__module__.startswith("psycopg"):
            print(f"error: database error ({type(error).__name__})", file=sys.stderr)
            return 2
        raise


def _dispatch(args) -> int:
    with open_ports(args.adapter, args.fixtures, args.seed, args.lang, getattr(args, "retrieval", "keyword"),
                    getattr(args, "embeddings", None)) as ports:
        return _command(ports, args)


def _command(ports, args) -> int:
    locale = load_locale(args.lang)
    if args.command == "trace":  # DESIGN 5.11: inspect one stored answer; nothing is re-run
        if not is_trace_id(args.trace_id):  # the form answer_trace stores (5.9)
            print(f"error: not a trace id: {args.trace_id}", file=sys.stderr)
            return 2
        try:
            request, outcome = ports.trace_store().get(args.trace_id)
        except KeyError:
            hint = ("; the memory adapter keeps no stored traces; use --adapter postgres"
                    if args.adapter == "memory" else "")
            print(f"error: no stored trace {args.trace_id}{hint}", file=sys.stderr)
            return 2
        print(format_inspection(request, outcome))
        return 0
    if args.command == "ask":
        request = Request(args.question, args.person, args.employer, args.jurisdiction, args.as_of,
                          args.period_from)
        print(format_outcome(answer(request, ports, locale,
                                    generator_for(args.generator, args.question, args.model))))
        return 0
    if args.command == "demo":
        return _demo(ports, locale, args)
    if args.command == "score":
        return _score(ports, locale, args)
    return _run(ports, locale, args)


def _run(ports, locale, args) -> int:
    source = args.questions or args.seed  # --questions: a set apart from the seed's (DESIGN 5.3)
    questions = list(csv.DictReader((source / "question.csv").open(encoding="utf-8")))
    with args.out.open("w", encoding="utf-8", newline="\n") as out:
        for q in questions:
            request = _request(q, args.as_of)
            generate = None if args.generator == "extractive" else generator_for(
                args.generator, request.question, args.model)  # DESIGN 5.23: manual, never in CI
            line = {"question_id": q["id"], "as_of": args.as_of.isoformat(),
                    "response": response_dict(answer(request, ports, locale, generate), q["id"], args.as_of)}
            out.write(json.dumps(line, ensure_ascii=False) + "\n")
    return 0


def _demo(ports, locale, args) -> int:
    failed = 0
    for scene in load_scenes(args.scenes):
        request = Request(scene.question, scene.person, scene.employer, scene.jurisdiction, scene.as_of)
        outcome = answer(request, ports, locale, generator_named(scene.generator))
        print(f"=== {scene.id}: {scene.title}")
        print(format_outcome(outcome))
        problems = check_scene(scene, outcome, ports.lookup)
        failed += bool(problems)
        print(f"FAIL scene {scene.id}: {'; '.join(problems)}" if problems else f"PASS scene {scene.id}")
    return 1 if failed else 0


def _score(ports, locale, args) -> int:
    questions = list(csv.DictReader((args.questions / "question.csv").open(encoding="utf-8")))
    expected: dict[str, list[str]] = {}
    for row in csv.DictReader((args.questions / "question_section.csv").open(encoding="utf-8")):
        expected.setdefault(row["question_id"], []).append(row["section_id"])
    passed = 0
    for q in questions:
        response = asdict(answer(_request(q, args.as_of), ports, locale))
        ok = outcome_matches(q, response, expected.get(q["id"], []))
        passed += ok
        cited = [c["section_id"] for c in response["citations"]]
        print(f"{'PASS' if ok else 'FAIL'} {q['id']} {response['reason_code'] or 'answer'} {cited}")
    print(f"score {passed}/{len(questions)}")
    return 0


def _request(q: dict, as_of: date) -> Request:
    facts_given = bool(q["person_id"] and q["employer_id"])
    return Request(q["text"], q["person_id"] or None, q["employer_id"] or None,
                   None if facts_given else (q["jurisdiction"] or None), as_of)


def response_dict(outcome: Outcome, key: str, as_of: date) -> dict:
    """The section 5 response shape, plus the trace so the harness can report it. Timings are
    left out: they describe one run, and the run file must be the same on every run (5.9)."""
    body = asdict(outcome)
    body.pop("timings", None)
    body["trace_id"] = hashlib.sha256(f"{key}|{as_of.isoformat()}".encode()).hexdigest()[:16]
    return body


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m jurisengine.service.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("ask", "run", "score", "demo", "trace"):
        p = sub.add_parser(name)
        p.add_argument("--fixtures", type=Path, help="statute fixtures (needed with --adapter memory)")
        p.add_argument("--adapter", choices=ADAPTERS, default="memory")
        p.add_argument("--seed", type=Path, required=True)
        p.add_argument("--lang", default="en")
        if name not in ("demo", "trace"):  # demo scenes and stored traces carry their own as_of (5.2, 5.8, 5.11)
            p.add_argument("--as-of", type=date.fromisoformat, default=date.today(),
                           help="the date the law is asked about (default: today; DESIGN 5.8)")
    for name in ("ask", "run", "demo"):  # DESIGN 5.33: keyword-only unless switched
        sub.choices[name].add_argument("--retrieval", choices=("keyword", "hybrid"), default="keyword")
        sub.choices[name].add_argument("--embeddings", type=Path, help="corpus vectors for the memory adapter")
    ask = sub.choices["ask"]
    ask.add_argument("--jurisdiction")
    ask.add_argument("--person")
    ask.add_argument("--employer")
    ask.add_argument("--period-from", type=date.fromisoformat,
                     help="first day of the period the question covers (DESIGN 5.3)")
    for name, names in (("ask", ALL_NAMES), ("run", REAL_GENERATORS)):  # DESIGN 5.2, 5.23
        sub.choices[name].add_argument("--generator", choices=names, default="extractive")
        sub.choices[name].add_argument("--model", choices=sorted(PINS), default="flash-lite",
                                       help="pinned model for llm_phrased (DESIGN 5.23)")
    ask.add_argument("question")
    sub.choices["demo"].add_argument("--scenes", type=Path, default=DEFAULT_SCENES)
    sub.choices["trace"].add_argument("trace_id")
    sub.choices["run"].add_argument("--out", type=Path, required=True)
    sub.choices["run"].add_argument("--questions", type=Path,
                                    help="question set replacing the seed's questions (DESIGN 5.3)")
    sub.choices["score"].add_argument("--questions", type=Path, required=True)
    return parser


if __name__ == "__main__":
    sys.exit(main())
