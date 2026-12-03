"""Side-by-side report of an extractive run and an llm_phrased run (DESIGN 5.23), from the run
files only: how often the model answered, why it fell back, bleed, citation validity, cost.

  python -m jurisengine.harness.generator_compare --extractive FILE --llm FILE --fixtures DIR --model NAME
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from .served_sentences import fails_final_check, sentence_bleeds

NO_REPLY = {"no_key", "budget", "timeout", "api_error"}  # the model gave nothing to check


def _generate_step(line: dict) -> dict | None:
    return next((s for s in line["response"].get("trace", []) if s.get("step") == "generate"), None)


def _validate_step(line: dict) -> dict | None:
    return next((s for s in line["response"].get("trace", []) if s.get("step") == "validate"), None)


def _validate_ok(line: dict) -> bool:
    step = _validate_step(line)
    return step is not None and not step["problems"]


def _bleeds(line: dict, jurisdiction_of: dict[str, str]) -> bool:
    """An answer citing a section of another jurisdiction than the one it was served in; a
    section whose instrument is unknown counts as bleed (DESIGN 6.4)."""
    response = line["response"]
    if response["status"] != "answer":
        return False
    return any(jurisdiction_of.get(c["section_id"].split(":")[0]) != response["jurisdiction"]
               for c in response["citations"])


def compare(extractive: list[dict], llm: list[dict], jurisdiction_of: dict[str, str]) -> dict:
    if [x["question_id"] for x in extractive] != [x["question_id"] for x in llm]:
        raise ValueError("the two runs do not answer the same questions in the same order")
    steps = [_generate_step(x) for x in llm]
    generated = [s for s in steps if s is not None]
    fallbacks = Counter(s["fallback"] for s in generated if s.get("fallback"))
    asked = [s for s in generated if "model" in s]
    replies = [s for s in asked if s.get("fallback") not in NO_REPLY]
    pairs = list(zip(extractive, llm))
    return {
        "n": len(llm),
        "generated": len(generated),
        "by_model": sum(s.get("answered_by") == "llm_phrased" for s in generated),
        "fallbacks": dict(sorted(fallbacks.items())),
        "replies": len(replies),
        "rejected": sum(1 for s in replies if s.get("fallback")),
        "bleed": {"extractive": sum(_bleeds(x, jurisdiction_of) for x in extractive),
                  "llm_phrased": sum(_bleeds(x, jurisdiction_of) for x in llm)},
        "answered": {"extractive": sum(x["response"]["status"] == "answer" for x in extractive),
                     "llm_phrased": sum(x["response"]["status"] == "answer" for x in llm)},
        "validated": {"extractive": sum(_validate_step(x) is not None for x in extractive),
                      "llm_phrased": sum(_validate_step(x) is not None for x in llm)},
        "citation_valid": {"extractive": sum(_validate_ok(x) for x in extractive),
                           "llm_phrased": sum(_validate_ok(x) for x in llm)},
        "sentence_bleed": sum(sentence_bleeds(x) for x in llm),
        "fails_final_check": sum(fails_final_check(x) for x in llm),
        "same_outcome": sum(_outcome(a) == _outcome(b) for a, b in pairs),
        "cost_usd": sum(s.get("cost_usd", 0.0) for s in generated),
    }


def _outcome(line: dict) -> tuple:
    r = line["response"]
    return r["status"], r.get("reason_code"), r["jurisdiction"], tuple(c["section_id"] for c in r["citations"])


def format_report(r: dict, model: str) -> str:
    g, ans, val = r["generated"], r["answered"], r["validated"]
    lines = [
        f"model {model}: {r['n']} questions, {g} reached generation",
        f"answered by the model: {r['by_model']}/{g}",
        f"rejection rate: {r['rejected']}/{r['replies']} model replies",
        f"fallback rate: {sum(r['fallbacks'].values())}/{g}"
        + (" (" + ", ".join(f"{k} {v}" for k, v in r["fallbacks"].items()) + ")" if r["fallbacks"] else ""),
        f"bleed: extractive {r['bleed']['extractive']}/{ans['extractive']}, "
        f"llm_phrased {r['bleed']['llm_phrased']}/{ans['llm_phrased']}",
        f"citation validity (D3 validate step clean, over answers that reached it): "
        f"extractive {r['citation_valid']['extractive']}/{val['extractive']}, "
        f"llm_phrased {r['citation_valid']['llm_phrased']}/{val['llm_phrased']}",
        f"sentence bleed: {r['sentence_bleed']}/{r['by_model']} served model sentences name another "
        "jurisdiction or a law outside Canada",
        f"served sentences failing the final check: {r['fails_final_check']}/{r['by_model']} "
        "(the generator's sentence rules re-applied offline)",
        f"same outcome as extractive (status, code, jurisdiction, citations): {r['same_outcome']}/{r['n']}",
        f"cost (usage.cost, USD): {r['cost_usd']:.5f}",
    ]
    return "\n".join(lines)


def jurisdictions(fixtures: Path) -> dict[str, str]:
    """instrument id -> jurisdiction, from each fixture's @instrument and @jurisdiction headers."""
    found = {}
    for path in sorted(fixtures.glob("*.txt")):
        head = dict(line[1:].split(" ", 1) for line in path.read_text(encoding="utf-8").splitlines()[:20]
                    if line.startswith("@") and " " in line)
        found[head["instrument"].strip()] = head["jurisdiction"].strip()
    return found


def _read(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m jurisengine.harness.generator_compare")
    parser.add_argument("--extractive", type=Path, required=True)
    parser.add_argument("--llm", type=Path, required=True)
    parser.add_argument("--fixtures", type=Path, required=True)
    parser.add_argument("--model", required=True)
    args = parser.parse_args(argv)
    print(format_report(compare(_read(args.extractive), _read(args.llm), jurisdictions(args.fixtures)), args.model))
    return 0


if __name__ == "__main__":
    sys.exit(main())
