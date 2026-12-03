"""Demo scenes (DESIGN 5.2): loading, expectation checks, and the real demo run."""
import json
from pathlib import Path

import pytest

from jurisengine.service.cli import main
from jurisengine.service.demo import check_scene, load_scenes, parse_scene
from jurisengine.service.pipeline import Outcome
from jurisengine.service.validator import SectionRef
from test_cli import setup

ROOT = Path(__file__).resolve().parents[2]
SECTIONS = {"bc-esa-1996:s35(1)": SectionRef("bc-esa-1996:s35(1)", "CA-BC", None, None),
            "on-esa-2000:s22(1)": SectionRef("on-esa-2000:s22(1)", "CA-ON", None, None)}
SCENE = {"id": "bc", "title": "BC worker", "question": "Overtime?", "person": "p-ben", "employer": "e-bc",
         "generator": "extractive", "expect": {"status": "answer", "jurisdiction": "CA-BC", "reason_code": None},
         "as_of": "2026-11-12"}


def write(tmp_path: Path, scenes: list) -> Path:
    path = tmp_path / "scenes.json"
    path.write_text(json.dumps(scenes), encoding="utf-8")
    return path


def outcome(status="answer", jurisdiction="CA-BC", reason=None, cited=("bc-esa-1996:s35(1)",)) -> Outcome:
    return Outcome(status, jurisdiction, "text", [{"section_id": c, "citation": c} for c in cited], [], reason, [])


def test_matching_outcome_has_no_problems():
    assert check_scene(parse_scene(SCENE), outcome(), SECTIONS.get) == []


def test_each_differing_expectation_is_reported():
    got = outcome(status="refusal", jurisdiction="CA-ON", reason="NO_SUPPORT", cited=())
    assert check_scene(parse_scene(SCENE), got, SECTIONS.get) == [
        "status refusal, expected answer", "jurisdiction CA-ON, expected CA-BC",
        "reason_code NO_SUPPORT, expected None"]


def test_a_citation_from_another_jurisdiction_is_reported():
    got = outcome(cited=("bc-esa-1996:s35(1)", "on-esa-2000:s22(1)"))
    assert check_scene(parse_scene(SCENE), got, SECTIONS.get) == ["cites on-esa-2000:s22(1) from CA-ON"]


def test_an_unknown_citation_is_reported():
    got = outcome(cited=("bc-esa-1996:s99",))
    assert check_scene(parse_scene(SCENE), got, SECTIONS.get) == ["cites bc-esa-1996:s99 from unknown"]


@pytest.mark.parametrize("change, message", [
    ({"generator": "model"}, "unknown generator: model"),
    ({"jurisdiction": "CA-BC"}, "scene bc: give person and employer, or jurisdiction"),
    ({"person": None, "employer": None}, "scene bc: give person and employer, or jurisdiction"),
    ({"employer": None}, "scene bc: give person and employer, or jurisdiction"),
    ({"expect": {"status": "answer"}}, "scene bc: expect needs status, jurisdiction and reason_code"),
])
def test_bad_scenes_are_input_errors(tmp_path, change, message):
    with pytest.raises(ValueError, match=message):
        load_scenes(write(tmp_path, [{**SCENE, **change}]))


def test_a_scene_missing_a_key_is_an_input_error_not_a_traceback(tmp_path, capsys):
    fixtures, seed = setup(tmp_path)
    scenes = write(tmp_path, [{k: v for k, v in SCENE.items() if k != "title"}])
    code = main(["demo", "--fixtures", str(fixtures), "--seed", str(seed), "--scenes", str(scenes)])
    assert code == 2
    assert capsys.readouterr().err.strip() == "error: scene bc: missing title"


def test_demo_cli_prints_pass_per_scene_and_exits_zero(tmp_path, capsys):
    fixtures, seed = setup(tmp_path)
    scenes = write(tmp_path, [{**SCENE, "id": "on", "title": "Ontario worker", "person": "p1", "employer": "e1", "question":
                               "How many hours of overtime pay am I owed?",
                               "expect": {"status": "answer", "jurisdiction": "CA-ON", "reason_code": None}}])
    code = main(["demo", "--fixtures", str(fixtures), "--seed", str(seed), "--scenes", str(scenes)])
    out = capsys.readouterr().out
    assert code == 0
    assert out.splitlines()[0] == "=== on: Ontario worker"
    assert "  generate: generator=extractive_answer cited=['on-test:s22(1)']" in out
    assert out.splitlines()[-1] == "PASS scene on"


def test_demo_cli_exits_one_when_a_scene_differs(tmp_path, capsys):
    fixtures, seed = setup(tmp_path)
    scenes = write(tmp_path, [{**SCENE, "person": "p1", "employer": "e1"}])
    code = main(["demo", "--fixtures", str(fixtures), "--seed", str(seed), "--scenes", str(scenes)])
    assert code == 1
    last = capsys.readouterr().out.splitlines()[-1]
    assert last.startswith("FAIL scene bc: ") and "jurisdiction CA-ON, expected CA-BC" in last


def test_ask_with_the_double_is_blocked_and_the_trace_names_it(tmp_path, capsys):
    fixtures, seed = setup(tmp_path)
    code = main(["ask", "--fixtures", str(fixtures), "--seed", str(seed), "--jurisdiction", "CA-ON",
                 "--generator", "cross_jurisdiction_double", "How many hours of overtime pay am I owed?"])
    out = capsys.readouterr().out
    assert code == 0
    assert out.splitlines()[0] == "status: refusal  jurisdiction: CA-ON  reason: CITATION_INVALID"
    assert "  generate: generator=cross_jurisdiction_double cited=['bc-esa-1996:s35(1)']" in out


def test_run_and_score_never_take_the_demo_double(tmp_path):
    # DESIGN 5.2 as amended by 5.23: `run` takes a real generator (extractive, llm_phrased) but
    # never the double; `score` takes none.
    fixtures, seed = setup(tmp_path)
    for command in (["run", "--out", str(tmp_path / "r.jsonl")], ["score", "--questions", str(seed)]):
        with pytest.raises(SystemExit) as stop:
            main([command[0], "--fixtures", str(fixtures), "--seed", str(seed), *command[1:],
                  "--generator", "cross_jurisdiction_double"])
        assert stop.value.code == 2


def test_the_recorded_demo_passes_on_the_real_corpus(capsys):
    code = main(["demo", "--fixtures", str(ROOT / "data" / "corpus"), "--seed", str(ROOT / "data" / "seed")])
    lines = capsys.readouterr().out.splitlines()
    assert code == 0
    assert [line for line in lines if line.startswith(("PASS scene", "FAIL scene"))] == [
        "PASS scene on-worker", "PASS scene bc-worker", "PASS scene alberta-worker", "PASS scene quebec-worker",
        "PASS scene on-supervisor", "PASS scene remote-worker", "PASS scene blocked-citation",
        "PASS scene fr-federal-worker", "PASS scene no-support", "PASS scene non-compete-on",
        "PASS scene non-compete-bc"]


def recorded_scene_block(capsys, scene_id: str) -> str:
    assert main(["demo", "--fixtures", str(ROOT / "data" / "corpus"), "--seed", str(ROOT / "data" / "seed")]) == 0
    out = capsys.readouterr().out
    return out.split(f"=== {scene_id}:")[1].split(f"PASS scene {scene_id}")[0]


def test_the_alberta_scene_answers_from_the_alberta_code_only(capsys):
    scene = {s.id: s for s in load_scenes(ROOT / "data" / "demo" / "scenes.json")}["alberta-worker"]
    assert (scene.person, scene.employer, scene.question) == (
        "p-abw", "e-abw", "I work 46 hours a week. After how many hours in the week is overtime pay owed?")
    block = recorded_scene_block(capsys, "alberta-worker")
    assert "resolve: jurisdiction=CA-AB considered=['place_of_work_ab']" in block
    cites = [line for line in block.splitlines() if line.startswith("  cite: ")]
    assert cites and all("[ab-esc-2000:" in line for line in cites)
    assert cites == ["  cite: AB ESC, s. 21(a) [ab-esc-2000:s21(a)]", "  cite: AB ESC, s. 21(b) [ab-esc-2000:s21(b)]",
                     "  cite: AB ESC, s. 22(1) [ab-esc-2000:s22(1)]"]


def test_the_no_support_scene_refuses_a_question_no_topic_rule_places(capsys):
    scene = {s.id: s for s in load_scenes(ROOT / "data" / "demo" / "scenes.json")}["no-support"]
    assert (scene.person, scene.employer) == ("p-ana", "e-on")
    assert "Instagram" in scene.question
    block = recorded_scene_block(capsys, "no-support")
    assert "status: refusal  jurisdiction: CA-ON  reason: NO_SUPPORT" in block
    assert "  cite: " not in block



def test_a_jurisdiction_only_scene_is_accepted():
    scene = parse_scene({**SCENE, "person": None, "employer": None, "jurisdiction": "CA-BC"})
    assert (scene.person, scene.employer, scene.jurisdiction) == (None, None, "CA-BC")


def test_the_run_file_records_the_default_generator(tmp_path):
    fixtures, seed = setup(tmp_path)
    out_file = tmp_path / "run.jsonl"
    assert main(["run", "--fixtures", str(fixtures), "--seed", str(seed), "--out", str(out_file)]) == 0
    first = json.loads(out_file.read_text(encoding="utf-8").splitlines()[0])
    generate = [step for step in first["response"]["trace"] if step["step"] == "generate"]
    assert [step["generator"] for step in generate] == ["extractive_answer"]


def test_the_recorded_demo_uses_each_scenes_date_not_the_run_date(monkeypatch, capsys):
    """Guard (DESIGN 5.8): recorded after the read date, the demo still gives the recorded
    outcomes. The old fixed default date also passed it; it guards the scene dates."""
    from datetime import date

    import jurisengine.service.cli as cli

    class Later(date):
        @classmethod
        def today(cls):
            return date(2026, 12, 1)
    monkeypatch.setattr(cli, "date", Later)
    code = main(["demo", "--fixtures", str(ROOT / "data" / "corpus"), "--seed", str(ROOT / "data" / "seed")])
    assert code == 0
    assert capsys.readouterr().out.count("PASS scene") == 11


def test_the_non_compete_scenes_contrast_ontario_and_bc(capsys):
    scenes = {s.id: s for s in load_scenes(ROOT / "data" / "demo" / "scenes.json")}
    assert scenes["non-compete-on"].question == scenes["non-compete-bc"].question
    assert "non-compete" in scenes["non-compete-on"].question
    on = recorded_scene_block(capsys, "non-compete-on")
    assert "status: answer  jurisdiction: CA-ON  reason: -" in on
    assert "[on-esa-2000:s67.2(1)]" in on and "[on-esa-2000:s67.2(4)]" in on
    bc = recorded_scene_block(capsys, "non-compete-bc")
    assert "status: refusal  jurisdiction: CA-BC  reason: NOT_APPLICABLE" in bc
    assert "on-esa-2000" not in bc and "  cite: " not in bc
