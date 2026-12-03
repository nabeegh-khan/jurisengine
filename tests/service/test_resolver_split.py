"""Split periods and travelling workers, DESIGN section 5.3."""
from datetime import date

from jurisengine.service.facts import Employment, Facts, Presence, Residence
from jurisengine.service.resolver import resolve

AS_OF = date(2026, 11, 13)          # a Friday
WEEK_START = date(2026, 11, 9)      # the Monday of that week
START = date(2025, 1, 1)
UNRESOLVED = "JURISDICTION_UNRESOLVED"


def job(where, federal=False, hired_in=None, start=START, end=None):
    return Employment(where, federal, hired_in, start, end)


def lives(where, kind="residence"):
    return Residence(where, kind, START, None)


def office(where, kind="head_office"):
    return Presence(where, kind, START, None)


def facts(jobs, residences=(), presences=()):
    return Facts(tuple(jobs), tuple(residences), tuple(presences))


def three_province_week(presences):
    """Ontario-based employer; the week's work in Montreal, Ontario and BC."""
    return facts([job("CA-QC"), job("CA-ON", hired_in="CA-ON"), job("CA-BC")],
                 [lives("CA-ON"), lives("CA-ON", "domicile")], presences)


# Rule 1: hours never pick the statute; rule 3: say what would settle it.

def test_three_province_week_for_ontario_employer_asks_for_each_candidate_fact():
    r = resolve(three_province_week([office("CA-ON")]), AS_OF)
    assert (r.jurisdiction, r.reason) == (None, UNRESOLVED)
    assert set(r.considered) == {"work_location", "sufficient_connection", "qc_als_s2"}
    assert set(r.clarify) == {"on_home_base", "bc_connection", "qc_employer_presence"}


def test_quebec_office_makes_quebec_apply_and_asks_only_about_the_candidates():
    r = resolve(three_province_week([office("CA-ON"), office("CA-QC", "office")]), AS_OF)
    assert r.reason == UNRESOLVED
    assert set(r.clarify) == {"on_home_base", "bc_connection"}


def test_two_statutes_applying_is_dual_jurisdiction_with_nothing_to_ask():
    # Works only in Ontario, domiciled and resident in Quebec, employer present in
    # Quebec: ESA s. 3(1)(a) and ALS s. 2 both apply.
    f = facts([job("CA-ON", hired_in="CA-ON")], [lives("CA-QC"), lives("CA-QC", "domicile")],
              [office("CA-ON"), office("CA-QC", "office")])
    r = resolve(f, AS_OF)
    assert r.reason == UNRESOLVED
    assert set(r.considered) == {"work_location", "qc_als_s2"}
    assert r.clarify == ()


def test_resolved_answer_has_nothing_to_ask():
    r = resolve(facts([job("CA-ON", hired_in="CA-ON")], [lives("CA-ON")]), AS_OF)
    assert (r.jurisdiction, r.clarify) == ("CA-ON", ())


def test_mixed_federal_status_asks_about_federal_status():
    r = resolve(facts([job("CA-ON", federal=True), job("CA-ON", federal=False)]), AS_OF)
    assert r.reason == UNRESOLVED
    assert "federal_work" in r.clarify


def test_interprovincial_undertaking_resolves_federal_whatever_the_provinces():
    f = facts([job("CA-QC", federal=True), job("CA-ON", federal=True, hired_in="CA-ON"),
               job("CA-BC", federal=True)], [lives("CA-ON")], [office("CA-ON")])
    r = resolve(f, AS_OF)
    assert (r.jurisdiction, r.clarify) == ("CA", ())


def test_no_work_in_force_asks_where_the_work_is_performed():
    r = resolve(facts([job("CA-ON", end=date(2026, 1, 1))]), AS_OF)
    assert (r.reason, r.considered, r.clarify) == (UNRESOLVED, (), ("work_location",))


# Rule 2: the work set covers the period.

def travelling_week():
    """Mon-Wed in Montreal, Thursday in Ontario, Friday in BC, as dated events."""
    return facts([job("CA-QC", start=date(2026, 11, 9), end=date(2026, 11, 12)),
                  job("CA-ON", hired_in="CA-ON", start=date(2026, 11, 12), end=date(2026, 11, 13)),
                  job("CA-BC", start=date(2026, 11, 13), end=date(2026, 11, 14))],
                 [lives("CA-ON")], [office("CA-ON")])


def test_a_week_that_ends_in_bc_is_not_resolved_to_bc():
    r = resolve(travelling_week(), AS_OF, period_from=WEEK_START)
    assert r.reason == UNRESOLVED
    assert set(r.considered) == {"work_location", "sufficient_connection", "qc_als_s2"}


def test_without_a_period_the_single_day_rule_of_5_1_still_holds():
    r = resolve(travelling_week(), AS_OF)
    assert (r.jurisdiction, r.reason) == ("CA-BC", None)


def test_period_ending_before_a_job_starts_does_not_include_it():
    f = facts([job("CA-ON", hired_in="CA-ON"), job("CA-BC", start=date(2026, 11, 14))],
              [lives("CA-ON")])
    r = resolve(f, AS_OF, period_from=WEEK_START)
    assert r.jurisdiction == "CA-ON"


def test_period_must_not_start_after_as_of():
    try:
        resolve(travelling_week(), AS_OF, period_from=date(2026, 11, 14))
    except ValueError as error:
        assert "period_from" in str(error)
    else:
        raise AssertionError("period_from after as_of was accepted")


# Rule 4: a Quebec home office for an employer with no presence in Quebec.

def test_quebec_home_office_for_employer_outside_quebec_is_a_candidate():
    f = facts([job("CA-QC", hired_in="CA-QC")], [lives("CA-QC"), lives("CA-QC", "domicile")],
              [office("CA-ON")])
    r = resolve(f, AS_OF)
    assert (r.jurisdiction, r.reason) == (None, UNRESOLVED)
    assert r.considered == ("qc_als_s2",)
    assert r.clarify == ("qc_employer_presence",)


def test_quebec_work_for_employer_present_in_quebec_still_resolves_to_quebec():
    r = resolve(facts([job("CA-QC")], presences=[office("CA-QC")]), AS_OF)
    assert (r.jurisdiction, r.reason) == ("CA-QC", None)


# Verifier pass 1 findings.

def test_dual_jurisdiction_still_asks_about_federal_status_when_it_is_open():
    # Ontario work only, Quebec domicile, employer in Quebec (ON and QC apply), one job federal:
    # if every job were federal the answer would be CA, so federal status still settles it.
    f = facts([job("CA-ON", federal=True, hired_in="CA-ON"), job("CA-ON", federal=False)],
              [lives("CA-QC"), lives("CA-QC", "domicile")], [office("CA-QC", "office")])
    r = resolve(f, AS_OF)
    assert r.reason == UNRESOLVED
    assert r.clarify == ("federal_work",)


def test_a_job_ending_on_the_first_day_of_the_period_is_outside_it():
    f = facts([job("CA-BC", end=WEEK_START), job("CA-ON", hired_in="CA-ON", start=WEEK_START)],
              [lives("CA-ON")])
    r = resolve(f, AS_OF, period_from=WEEK_START)
    assert r.jurisdiction == "CA-ON"
