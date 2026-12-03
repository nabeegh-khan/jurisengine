"""S4 ablation, DESIGN 6.2: the filter-off configuration is a harness measurement only."""
import dataclasses
import re
from datetime import date
from pathlib import Path

from jurisengine.harness.ablation import CONFIGS, FilterOffPorts, main, run_config
from jurisengine.service import cli
from jurisengine.service.memory_ports import MemoryPorts
from jurisengine.service.pipeline import Request

ROOT = Path(__file__).resolve().parents[1]
CORPUS = sorted((ROOT / "data" / "corpus").glob("*.txt"))
SEED = ROOT / "data" / "seed"
AS_OF = date(2026, 11, 12)


# The flag cannot be set from a request (red first).

def test_request_fields_are_exactly_the_known_set():
    # an exact set, not a name heuristic: any added field fails here (verifier pass 2)
    assert [f.name for f in dataclasses.fields(Request)] == [
        "question", "person_id", "employer_id", "jurisdiction", "as_of", "period_from", "role",  # role: DESIGN 5.10, from the record
        # DESIGN 5.26: set by the page's own code (roles.py), never from the request body (extra fields forbidden)
        "stated_roles", "role_step",
        "answered"]  # DESIGN 5.30: from the server-side record, never from the page


CLI_OPTIONS = {
    "ask": {"--adapter", "--as-of", "--employer", "--fixtures", "--generator", "--help", "--jurisdiction",
            "--lang", "--model", "--period-from", "--person", "--seed", "-h",
            "--retrieval", "--embeddings"},  # DESIGN 5.33
    "run": {"--adapter", "--as-of", "--fixtures", "--generator", "--help", "--lang", "--model", "--out",
            "--questions", "--seed", "-h", "--retrieval", "--embeddings"},  # --generator, --model: DESIGN 5.23; 5.33
    "score": {"--adapter", "--as-of", "--fixtures", "--help", "--lang", "--questions", "--seed", "-h"},
    "demo": {"--adapter", "--fixtures", "--help", "--lang", "--scenes", "--seed", "-h", "--retrieval", "--embeddings"},
    "trace": {"--adapter", "--fixtures", "--help", "--lang", "--seed", "-h"},  # DESIGN 5.11, agreed with builder-2
}


def test_cli_commands_offer_exactly_the_known_options():
    parser = cli._parser()
    sub = next(a for a in parser._actions if a.dest == "command")
    assert {name: {o for a in command._actions for o in a.option_strings}
            for name, command in sub.choices.items()} == CLI_OPTIONS


def test_service_package_never_imports_the_harness():
    importing = re.compile(r"^\s*(?:from|import)\s+(?:\.\.harness|jurisengine\.harness)|FilterOffPorts", re.M)
    src = ROOT / "src" / "jurisengine"
    outside = [p for p in src.rglob("*.py") if "harness" not in p.relative_to(src).parts]
    assert not [p.name for p in outside if importing.search(p.read_text(encoding="utf-8"))]


def test_adapter_and_generator_choices_are_the_known_sets():
    # the likeliest route to expose config B: a new adapter or generator name (verifier pass 1, S3)
    from jurisengine.service.adapters import ADAPTERS
    from jurisengine.service.generators import GENERATORS
    assert set(ADAPTERS) == {"memory", "postgres"}
    assert set(GENERATORS) == {"extractive", "cross_jurisdiction_double"}


# Config B retrieves across jurisdictions; config D does not.

def ports():
    return MemoryPorts.from_files(CORPUS, SEED, "en")


def test_filter_off_ranks_sections_of_other_jurisdictions():
    hits = FilterOffPorts.wrap(ports()).retrieve("overtime pay after hours worked in a week", "CA-ON", AS_OF)
    base = ports()
    assert {base.lookup(h.section_id).jurisdiction for h in hits} - {"CA-ON"}


def test_filter_on_keeps_retrieval_in_the_jurisdiction():
    base = ports()
    hits = base.retrieve("overtime pay after hours worked in a week", "CA-ON", AS_OF)
    assert hits and {base.lookup(h.section_id).jurisdiction for h in hits} == {"CA-ON"}


def test_configs_b_and_d_are_runnable_and_a_c_need_a_model():
    assert CONFIGS["B"].runnable and CONFIGS["D"].runnable
    assert not CONFIGS["A"].runnable and not CONFIGS["C"].runnable


def test_run_config_reports_counts_with_n_and_stability():
    counts = run_config("D", ports(), SEED, AS_OF)
    assert counts["questions"] == 40
    for key in ("retrieved", "retrieved_foreign", "questions_with_foreign", "draft_cited_foreign", "served_cited_foreign",
                "citations", "citations_resolving", "outcome_matches", "answered", "refused_correctly",
                "refused_wrongly", "answered_wrongly", "stable"):
        assert key in counts
    assert counts["retrieved_foreign"] == 0 and counts["served_cited_foreign"] == 0
    assert counts["stable"] == counts["questions"]
    assert (counts["answered"] + counts["refused_correctly"] + counts["refused_wrongly"]
            + counts["answered_wrongly"]) == counts["questions"]


def test_filter_off_finding_holds_foreign_sections_retrieved_and_drafted_but_never_served():
    counts = run_config("B", ports(), SEED, AS_OF)
    assert counts["retrieved_foreign"] > 0 and counts["draft_cited_foreign"] > 0
    assert counts["served_cited_foreign"] == 0
    assert counts["retrieved"] >= counts["retrieved_foreign"]


def test_filter_off_keeps_pins_and_the_out_of_force_check_filtered():
    base = ports()
    off = FilterOffPorts.wrap(ports())
    assert base.cell_sections("overtime_weekly", "CA-ON", AS_OF)  # not vacuously equal
    for topic, jur in (("overtime_weekly", "CA-ON"), ("overtime_weekly", "CA-BC"), ("vacation", "CA")):
        assert off.cell_sections(topic, jur, AS_OF) == base.cell_sections(topic, jur, AS_OF)
    # before the consolidations every loaded section is out of force; Quebec has none loaded, so a
    # filtered check finds nothing and an unfiltered one would find the other provinces' sections
    before = date(2019, 1, 1)
    question = "overtime pay after hours worked in a week"
    assert base.exists_out_of_force(question, "CA-ON", before)
    assert off.exists_out_of_force(question, "CA-QC", before) is False


def test_a_question_set_missing_a_column_is_an_input_error(tmp_path, capsys):
    import shutil
    for name in ("question.csv", "question_section.csv"):
        shutil.copy(SEED / name, tmp_path / name)
    rows = (tmp_path / "question_section.csv").read_text(encoding="utf-8").splitlines()
    (tmp_path / "question_section.csv").write_text(
        "\n".join(line.split(",")[0] for line in rows) + "\n", encoding="utf-8")  # section_id dropped
    code = main(["--fixtures", *map(str, CORPUS), "--seed", str(SEED), "--questions", str(tmp_path),
                 "--config", "D"])
    assert code == 2
    assert "missing column(s) section_id" in capsys.readouterr().err
