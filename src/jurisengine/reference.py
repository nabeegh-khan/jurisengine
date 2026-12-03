"""Reference rows seeded by the schema (DESIGN 3.1). One source of truth: a test
checks that db/schema.sql seeds exactly these rows."""

JURISDICTIONS = [  # all 14 (DESIGN 3.1); codes from the GC data reference standard
    {"code": "CA", "name": "Canada (federal)", "level": "federal"},
    {"code": "CA-NL", "name": "Newfoundland and Labrador", "level": "provincial"},
    {"code": "CA-PE", "name": "Prince Edward Island", "level": "provincial"},
    {"code": "CA-NS", "name": "Nova Scotia", "level": "provincial"},
    {"code": "CA-NB", "name": "New Brunswick", "level": "provincial"},
    {"code": "CA-QC", "name": "Quebec", "level": "provincial"},
    {"code": "CA-ON", "name": "Ontario", "level": "provincial"},
    {"code": "CA-MB", "name": "Manitoba", "level": "provincial"},
    {"code": "CA-SK", "name": "Saskatchewan", "level": "provincial"},
    {"code": "CA-AB", "name": "Alberta", "level": "provincial"},
    {"code": "CA-BC", "name": "British Columbia", "level": "provincial"},
    {"code": "CA-YT", "name": "Yukon", "level": "territorial"},
    {"code": "CA-NT", "name": "Northwest Territories", "level": "territorial"},
    {"code": "CA-NU", "name": "Nunavut", "level": "territorial"},
]

REASON_CODES = [
    "NO_SUPPORT", "NOT_APPLICABLE", "NOT_IN_FORCE",
    "CITATION_INVALID", "JURISDICTION_UNRESOLVED", "NOT_COVERED", "OUTSIDE_CONSOLIDATION",
]

CLARIFY_CODES = [  # clarifying facts a JURISDICTION_UNRESOLVED refusal can ask for (DESIGN 5.3)
    "on_home_base", "bc_connection", "qc_employer_presence", "federal_work", "work_location",
]

SCOPE_RULES = {
    "work_location": "the work is performed in the jurisdiction (ESA 2000, s. 3(1))",
    "federal_work": "employment on a federal work, undertaking or business (CLC, s. 167(1))",
    "qc_als_s2": "Quebec test adding employer presence and worker domicile or residence (ALS, s. 2)",
    "sufficient_connection": "sufficient connection between the employment and the province "
                             "(BC ESA, s. 3(1); Branch interpretive guide, s. 3)",
    "place_of_work_ab": "prototype: the work is performed in Alberta; the Code states no territorial "
                        "test (AB ESC, s. 2(1))",
    "place_of_work_nb": "prototype: the work is performed in New Brunswick; the Act names no "
                        "place-of-work test (NB ESA, s. 2)",
}


_NAME_BY_CODE = {j["code"]: j["name"] for j in JURISDICTIONS}


def display_name(code: str | None) -> str | None:
    """The jurisdiction's name for text a reader sees (DESIGN 5.34); an unknown code is returned unchanged."""
    return _NAME_BY_CODE.get(code, code) if code is not None else None
