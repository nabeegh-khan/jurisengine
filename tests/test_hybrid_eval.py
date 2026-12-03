"""EVAL's hybrid section (DESIGN 5.33) is the committed runs' figures: each count is recomputed
here from data/eval_runs/2026-11-17-hybrid and must appear in docs/EVAL.md as written."""
import json
from pathlib import Path

import pytest

from jurisengine.harness.ranking_recall import expected_sections, recall

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "eval_runs" / "2026-11-17-hybrid"
SETS = {"dev": ROOT / "data" / "dev", "probes": ROOT / "data" / "probes", "seed": ROOT / "data" / "seed"}


def _rows(name):
    with (RUNS / f"{name}.jsonl").open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle]


def _section():
    text = (ROOT / "docs" / "EVAL.md").read_text(encoding="utf-8")
    start = text.index("## Hybrid retrieval, keyword against hybrid (DESIGN 5.33), 17 Nov 2026")
    end = text.find("\n## ", start + 1)
    return text[start:end if end > 0 else len(text)]


def _answer(row):
    r = row["response"]
    return r["status"], r.get("reason_code"), r["text"], [c["section_id"] for c in r["citations"]]


@pytest.mark.parametrize("name", sorted(SETS))
def test_the_harness_lines_are_the_same_for_both_modes(name):
    def overall(mode):
        return [l for l in (RUNS / f"{name}-{mode}.score").read_text(encoding="utf-8").splitlines() if " overall" in l]
    assert overall("keyword") == overall("hybrid")


@pytest.mark.parametrize("name", sorted(SETS))
def test_eval_states_each_sets_counts(name):
    keyword, hybrid = _rows(f"{name}-keyword"), _rows(f"{name}-hybrid")
    changed = sum(_answer(k) != _answer(h) for k, h in zip(keyword, hybrid))
    expected = expected_sections(SETS[name])
    k, h = recall(keyword, expected), recall(hybrid, expected)
    row = (f"| {name} | {len(keyword)} | {changed} of {len(keyword)} | {k['any']} of {k['n']} | {h['any']} of {h['n']}"
           f" | {k['every']} of {k['n']} | {h['every']} of {h['n']} |")
    assert row in _section()


def _dense(row):
    step = next((s for s in row["response"]["trace"] if s.get("step") == "retrieve"), None)
    note = (step or {}).get("retrieval") or {}
    return note.get("dense") if note.get("mode") == "hybrid" else None


def test_eval_states_the_three_run_stability_over_the_questions_actually_embedded():
    # only questions that reached the dense step were embedded (verifier pass 1 on #203)
    embedded = answers_same = dense_same = 0
    per_set = {}
    for name in SETS:
        runs = [_rows(f"{name}-hybrid"), _rows(f"{name}-hybrid-2"), _rows(f"{name}-hybrid-3")]
        for rows in zip(*runs):
            if not any(_dense(r) for r in rows):  # embedded in any of the three runs
                continue
            embedded += 1
            per_set[name] = per_set.get(name, 0) + 1
            answers_same += len({json.dumps(_answer(r)) for r in rows}) == 1
            dense_same += len({json.dumps(_dense(r)) for r in rows}) == 1
    assert f"{answers_same} of {embedded} embedded questions" in _section()
    assert f"{dense_same} of {embedded} dense lists" in _section()
    assert (f"{embedded} of the 81 (dev {per_set['dev']}, probes {per_set['probes']}, "
            f"evaluation {per_set['seed']})") in _section()
