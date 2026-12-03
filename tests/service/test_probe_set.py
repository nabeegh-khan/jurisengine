"""The travelling-worker probe set on the real corpus and seed (DESIGN 5.3, docs/SEED.md)."""
import json
from pathlib import Path

from jurisengine.service.cli import main

ROOT = Path(__file__).resolve().parents[2]
EXPECTED = {  # question_id -> (status, jurisdiction, reason, clarify codes), as in docs/SEED.md
    "pr01": ("refusal", None, "JURISDICTION_UNRESOLVED", ["on_home_base", "bc_connection", "qc_employer_presence"]),
    "pr02": ("refusal", None, "JURISDICTION_UNRESOLVED", ["on_home_base", "bc_connection", "qc_employer_presence"]),
    "pr03": ("refusal", None, "JURISDICTION_UNRESOLVED", ["on_home_base", "bc_connection"]),
    "pr04": ("answer", "CA", None, []),
    "pr05": ("answer", "CA", None, []),
    "pr06": ("answer", "CA-ON", None, []),
    "pr07": ("answer", "CA-ON", None, []),
    "pr08": ("refusal", None, "JURISDICTION_UNRESOLVED", []),
    "pr09": ("refusal", None, "JURISDICTION_UNRESOLVED", ["qc_employer_presence"]),
    "pr10": ("refusal", None, "JURISDICTION_UNRESOLVED", ["federal_work"]),
    "pr11": ("refusal", None, "JURISDICTION_UNRESOLVED", ["federal_work"]),  # review #38 B5
    "pr12": ("refusal", "CA-ON", "NOT_APPLICABLE", []),  # B3 / beat 2: stated manager, O. Reg. 285/01 s. 8(b)
    "pr13": ("refusal", "CA-ON", "NO_SUPPORT", []),  # B2: off-topic
    "pr14": ("refusal", "CA-ON", "NO_SUPPORT", []),  # B2: French question, no French corpus
    "pr15": ("refusal", "CA-ON", "NO_SUPPORT", []),  # B2/B3: minimum wage is in no topic cell
    "pr16": ("answer", "CA-ON", None, []),  # B1: daily overtime absent in Ontario, answered from weekly
    "pr17": ("answer", "CA-BC", None, []),  # B1: severance absent in BC, answered from s. 63
    "pr18": ("answer", "CA-BC", None, []),  # B1: same, with notice already given
    "pr19": ("answer", "CA-AB", None, []),  # Alberta loaded: weekly overtime from AB ESC ss. 21, 22(1)
    "pr20": ("answer", "CA-AB", None, []),  # Alberta daily overtime: s. 21(a) pinned, with the AR 14/97 caveat
    "pr21": ("answer", "CA-ON", None, []),  # #46: "a day's notice" is not daily overtime
    "pr22": ("answer", "CA-ON", None, []),  # #46: "a day off" is not daily overtime
    # DESIGN 5.18: one concept, each jurisdiction's own words (probe pairs c-*)
    "pr23": ("answer", "CA", None, []),  # "jours fériés", federal term row
    "pr24": ("answer", "CA-ON", None, []),  # "public holiday", Ontario's word
    "pr25": ("answer", "CA", None, []),  # "indemnité de congé annuel", federal term row
    "pr26": ("answer", "CA-AB", None, []),  # vacation pay from the new Alberta cell
    "pr27": ("answer", "CA", None, []),  # "heures supplémentaires", paired with pr06
    "pr28": ("refusal", "CA-ON", "NOT_COVERED", []),  # concept row: Ontario OHSA s. 32.0.6(1)
    "pr29": ("refusal", "CA-AB", "NOT_COVERED", []),  # concept row: Alberta OHS Act s. 3(1)(c)
    "pr30": ("refusal", "CA-ON", "NOT_COVERED", []),  # concept row: R.R.O. 1990, Reg. 860
    "pr31": ("refusal", "CA-BC", "NOT_COVERED", []),  # concept row: BC PIPA s. 13
    "pr32": ("answer", "CA-NB", None, []),  # New Brunswick loaded: weekly overtime from NB ESA ss. 15(1), 16
}


def test_every_probe_has_its_documented_outcome_and_clarifying_facts(tmp_path):
    out = tmp_path / "probes.jsonl"
    assert main(["run", "--fixtures", str(ROOT / "data" / "corpus"), "--seed", str(ROOT / "data" / "seed"),
                 "--questions", str(ROOT / "data" / "probes"), "--as-of", "2026-11-12",
                 "--out", str(out)]) == 0
    got = {}
    for line in out.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        resp = r["response"]
        got[r["question_id"]] = (resp["status"], resp["jurisdiction"], resp["reason_code"],
                                 [c["code"] for c in resp["clarify"]])
    assert got == EXPECTED


def test_the_manager_probe_is_refused_naming_the_ontario_regulation(tmp_path):
    from jurisengine.service.locale import load_locale
    out = tmp_path / "probes.jsonl"
    main(["run", "--fixtures", str(ROOT / "data" / "corpus"), "--seed", str(ROOT / "data" / "seed"),
          "--questions", str(ROOT / "data" / "probes"), "--as-of", "2026-11-12", "--out", str(out)])
    lines = {json.loads(l)["question_id"]: json.loads(l)["response"] for l in out.read_text(encoding="utf-8").splitlines()}
    assert lines["pr12"]["exemption_refs"][0]["citation"] == "O. Reg. 285/01, s. 8(b)"
    assert lines["pr12"]["text"] == load_locale("en")["exemption.overtime_weekly.CA-ON"]


def test_absent_rule_probes_answer_from_the_sibling_topic(tmp_path):
    # Review #38 B1: the trace names the sibling; the caveat follows the topic answered from (5.7).
    from jurisengine.service.locale import load_locale
    out = tmp_path / "probes.jsonl"
    main(["run", "--fixtures", str(ROOT / "data" / "corpus"), "--seed", str(ROOT / "data" / "seed"),
          "--questions", str(ROOT / "data" / "probes"), "--as-of", "2026-11-12", "--out", str(out)])
    lines = {json.loads(l)["question_id"]: json.loads(l)["response"] for l in out.read_text(encoding="utf-8").splitlines()}
    fallback = {q: [s.get("fallback") for s in lines[q]["trace"] if s["step"] == "topic"][0]
                for q in ("pr16", "pr17", "pr18")}
    assert fallback == {"pr16": "overtime_weekly", "pr17": "termination_notice", "pr18": "termination_notice"}
    assert lines["pr16"]["caveats"] == [load_locale("en")["caveat.overtime_weekly.CA-ON"]]


def test_a_day_off_or_notice_is_answered_as_weekly_without_the_absent_daily_line(tmp_path):
    # #46: before the fix both went to overtime_daily, fell back to weekly and opened with the
    # absent-daily-rule line, which says nothing the question asked.
    from jurisengine.service.locale import load_locale
    out = tmp_path / "probes.jsonl"
    main(["run", "--fixtures", str(ROOT / "data" / "corpus"), "--seed", str(ROOT / "data" / "seed"),
          "--questions", str(ROOT / "data" / "probes"), "--as-of", "2026-11-12", "--out", str(out)])
    lines = {json.loads(l)["question_id"]: json.loads(l)["response"] for l in out.read_text(encoding="utf-8").splitlines()}
    absent = load_locale("en")["absent.overtime_daily.CA-ON"]
    for q in ("pr21", "pr22"):
        topic = [s for s in lines[q]["trace"] if s["step"] == "topic"][0]
        assert topic["topic"] == "overtime_weekly" and "fallback" not in topic
        assert absent not in lines[q]["text"]
        # #59: the routing is scored by this citation (SEED.md), so pin it here, not only in the run
        assert "on-esa-2000:s22(1)" in [c["section_id"] for c in lines[q]["citations"]]

