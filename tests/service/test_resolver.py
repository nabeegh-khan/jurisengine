"""Jurisdiction resolution rules, DESIGN section 5.1."""
from datetime import date

from jurisengine.service.facts import Employment, Facts, Presence, Residence
from jurisengine.service.resolver import resolve

AS_OF = date(2026, 11, 12)
START = date(2025, 1, 1)


def job(where, federal=False, hired_in=None, start=START, end=None):
    return Employment(where, federal, hired_in, start, end)


def lives(where, kind="residence"):
    return Residence(where, kind, START, None)


def office(where, kind="head_office"):
    return Presence(where, kind, START, None)


def facts(jobs, residences=(), presences=()):
    return Facts(tuple(jobs), tuple(residences), tuple(presences))


def test_work_only_in_ontario_resolves_to_ontario():
    r = resolve(facts([job("CA-ON", hired_in="CA-ON")], [lives("CA-ON")]), AS_OF)
    assert (r.jurisdiction, r.reason) == ("CA-ON", None)
    assert r.considered == ("work_location",)


def test_work_only_in_bc_resolves_to_bc():
    r = resolve(facts([job("CA-BC", hired_in="CA-BC")], [lives("CA-BC")]), AS_OF)
    assert (r.jurisdiction, r.reason) == ("CA-BC", None)


def test_federal_work_resolves_to_federal_even_in_a_province():
    r = resolve(facts([job("CA-ON", federal=True)]), AS_OF)
    assert (r.jurisdiction, r.considered) == ("CA", ("federal_work",))


def test_mixed_federal_status_is_unresolved():
    r = resolve(facts([job("CA-ON", federal=True), job("CA-BC", federal=False)]), AS_OF)
    assert r.reason == "JURISDICTION_UNRESOLVED" and r.jurisdiction is None
    assert set(r.considered) == {"federal_work", "work_location", "sufficient_connection"}


def test_remote_worker_ontario_and_bc_is_unresolved_naming_both():
    r = resolve(facts([job("CA-ON"), job("CA-BC")], [lives("CA-BC")], [office("CA-ON")]), AS_OF)
    assert r.reason == "JURISDICTION_UNRESOLVED"
    assert set(r.considered) == {"work_location", "sufficient_connection"}


def test_work_only_in_quebec_resolves_to_quebec_for_the_licence_gate_to_refuse():
    r = resolve(facts([job("CA-QC")], presences=[office("CA-QC")]), AS_OF)
    assert (r.jurisdiction, r.reason, r.considered) == ("CA-QC", None, ("qc_als_s2",))


def test_quebec_resident_working_in_ontario_for_quebec_employer_is_unresolved():
    r = resolve(facts([job("CA-ON")], [lives("CA-QC", "domicile")], [office("CA-QC")]), AS_OF)
    assert r.reason == "JURISDICTION_UNRESOLVED"
    assert set(r.considered) == {"work_location", "qc_als_s2"}


def test_quebec_resident_working_in_ontario_for_ontario_employer_resolves_to_ontario():
    r = resolve(facts([job("CA-ON")], [lives("CA-QC")], [office("CA-ON")]), AS_OF)
    assert (r.jurisdiction, r.reason) == ("CA-ON", None)


def test_bc_hire_on_temporary_assignment_outside_bc_is_unresolved():
    history = [job("CA-BC", hired_in="CA-BC", end=date(2026, 6, 1)),
               job("CA-ON", start=date(2026, 6, 1))]
    r = resolve(facts(history, [lives("CA-BC")]), AS_OF)
    assert r.reason == "JURISDICTION_UNRESOLVED"
    assert set(r.considered) == {"work_location", "sufficient_connection"}


def test_bc_hire_resident_in_bc_working_only_outside_bc_is_unresolved():
    r = resolve(facts([job("CA-ON", hired_in="CA-BC")], [lives("CA-BC")]), AS_OF)
    assert r.reason == "JURISDICTION_UNRESOLVED"
    assert set(r.considered) == {"work_location", "sufficient_connection"}


def test_bc_hire_living_elsewhere_and_working_outside_bc_is_not_engaged_by_bc():
    r = resolve(facts([job("CA-ON", hired_in="CA-BC")], [lives("CA-ON")]), AS_OF)
    assert (r.jurisdiction, r.reason) == ("CA-ON", None)


def test_quebec_extension_cases_apply_rather_than_being_candidates():
    from jurisengine.service.scope_rules import Verdict, qc_als_s2
    partly = facts([job("CA-QC"), job("CA-ON")], [], [office("CA-QC")])
    outside = facts([job("CA-ON")], [lives("CA-QC", "domicile")], [office("CA-QC")])
    assert qc_als_s2(partly, AS_OF) is Verdict.APPLIES
    assert qc_als_s2(outside, AS_OF) is Verdict.APPLIES


def test_no_employment_in_force_is_unresolved_with_nothing_considered():
    r = resolve(facts([job("CA-ON", end=date(2026, 1, 1))]), AS_OF)
    assert (r.reason, r.considered) == ("JURISDICTION_UNRESOLVED", ())


def test_rows_not_yet_in_force_are_ignored():
    r = resolve(facts([job("CA-ON"), job("CA-BC", start=date(2027, 1, 1))]), AS_OF)
    assert (r.jurisdiction, r.reason) == ("CA-ON", None)


def test_quebec_partly_worked_with_no_employer_presence_is_a_candidate():
    r = resolve(facts([job("CA-QC"), job("CA-ON")], [], [office("CA-ON")]), AS_OF)
    assert r.reason == "JURISDICTION_UNRESOLVED"
    assert set(r.considered) == {"work_location", "qc_als_s2"}


def test_interval_end_is_exclusive_and_start_inclusive():
    ends_today = facts([job("CA-ON", end=AS_OF), job("CA-BC", start=AS_OF)])
    r = resolve(ends_today, AS_OF)
    assert (r.jurisdiction, r.reason) == ("CA-BC", None)


def test_ended_bc_residence_removes_the_bc_candidate():
    from jurisengine.service.facts import Residence
    moved = Residence("CA-BC", "residence", date(2025, 1, 1), AS_OF)
    r = resolve(facts([job("CA-ON", hired_in="CA-BC")], [moved, lives("CA-ON")]), AS_OF)
    assert (r.jurisdiction, r.reason) == ("CA-ON", None)


def test_bc_rule_reads_residence_not_domicile():
    r = resolve(facts([job("CA-ON", hired_in="CA-BC")], [lives("CA-BC", "domicile"), lives("CA-ON")]), AS_OF)
    assert (r.jurisdiction, r.reason) == ("CA-ON", None)


def test_ended_quebec_employer_presence_no_longer_extends_quebec_law():
    from jurisengine.service.facts import Presence
    closed = Presence("CA-QC", "head_office", date(2025, 1, 1), AS_OF)
    r = resolve(facts([job("CA-ON")], [lives("CA-QC", "domicile")], [closed]), AS_OF)
    assert (r.jurisdiction, r.reason) == ("CA-ON", None)
