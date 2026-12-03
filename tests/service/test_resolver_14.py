"""All 14 Canadian jurisdictions resolve (DESIGN 3.1, 5.1; BUILD.md 17:38)."""
from datetime import date

import pytest

from jurisengine.reference import JURISDICTIONS
from jurisengine.service.facts import Employment, Facts, Presence, Residence
from jurisengine.service.resolver import resolve
from test_pipeline import FakePorts, ask

AS_OF = date(2026, 11, 12)
START = date(2025, 1, 1)
SUBDIVISIONS = ["CA-NL", "CA-PE", "CA-NS", "CA-NB", "CA-QC", "CA-ON", "CA-MB",
                "CA-SK", "CA-AB", "CA-BC", "CA-YT", "CA-NT", "CA-NU"]


def worker_in(jurisdiction, federal=False):
    """A synthetic worker hired, living and working in one jurisdiction, for a local employer."""
    return Facts((Employment(jurisdiction, federal, jurisdiction, START, None),),
                 (Residence(jurisdiction, "residence", START, None), Residence(jurisdiction, "domicile", START, None)),
                 (Presence(jurisdiction, "head_office", START, None),))


def test_the_reference_rows_are_the_14_jurisdictions():
    assert sorted(j["code"] for j in JURISDICTIONS) == sorted(SUBDIVISIONS + ["CA"])
    levels = {j["code"]: j["level"] for j in JURISDICTIONS}
    assert levels["CA"] == "federal"
    assert {levels[c] for c in ("CA-YT", "CA-NT", "CA-NU")} == {"territorial"}


@pytest.mark.parametrize("jurisdiction", SUBDIVISIONS)
def test_a_worker_in_each_province_and_territory_resolves_there(jurisdiction):
    r = resolve(worker_in(jurisdiction), AS_OF)
    assert (r.jurisdiction, r.reason) == (jurisdiction, None)


@pytest.mark.parametrize("jurisdiction", SUBDIVISIONS)
def test_federal_work_resolves_federal_wherever_it_is(jurisdiction):
    assert resolve(worker_in(jurisdiction, federal=True), AS_OF).jurisdiction == "CA"


def test_work_split_between_two_unread_provinces_is_unresolved():
    f = Facts((Employment("CA-AB", False, "CA-AB", START, None), Employment("CA-SK", False, None, START, None)),
              (), ())
    r = resolve(f, AS_OF)
    assert (r.jurisdiction, r.reason) == (None, "JURISDICTION_UNRESOLVED")
    assert r.clarify == ()  # no modelled fact settles two unread statutes (5.3)


def test_a_worker_in_a_jurisdiction_with_no_loaded_statute_is_not_covered():
    out = ask(FakePorts(facts_by_person={("p1", "e1"): worker_in("CA-AB")}), person="p1", employer="e1")
    assert (out.status, out.jurisdiction, out.reason_code) == ("refusal", "CA-AB", "NOT_COVERED")


def test_an_override_naming_a_known_jurisdiction_without_text_is_not_covered():
    out = ask(FakePorts(), jurisdiction="CA-NU")
    assert (out.status, out.jurisdiction, out.reason_code) == ("refusal", "CA-NU", "NOT_COVERED")


def test_an_unknown_code_is_still_an_input_error():
    with pytest.raises(ValueError, match="CA-ZZ"):
        ask(FakePorts(), jurisdiction="CA-ZZ")


def facts_for(jobs, residences=(), presences=()):
    return Facts(tuple(Employment(j, False, None, START, None) for j in jobs),
                 tuple(Residence(j, k, START, None) for j in residences for k in ("residence", "domicile")),
                 tuple(Presence(j, "head_office", START, None) for j in presences))


def test_ontario_and_alberta_asks_only_the_ontario_fact():
    r = resolve(facts_for(["CA-ON", "CA-AB"]), AS_OF)
    assert (r.reason, r.clarify) == ("JURISDICTION_UNRESOLVED", ("on_home_base",))


def test_bc_and_alberta_asks_only_the_bc_fact():
    r = resolve(facts_for(["CA-BC", "CA-AB"]), AS_OF)
    assert (r.reason, r.clarify) == ("JURISDICTION_UNRESOLVED", ("bc_connection",))


def test_quebec_domicile_with_alberta_work_is_dual_and_asks_nothing():
    # ALS s. 2 reaches the Quebec-domiciled worker of a Quebec employer; place_of_work reaches Alberta.
    r = resolve(facts_for(["CA-AB"], residences=["CA-QC"], presences=["CA-QC"]), AS_OF)
    assert r.reason == "JURISDICTION_UNRESOLVED"
    assert set(r.considered) == {"qc_als_s2", "place_of_work_ab"}
    assert r.clarify == ()
