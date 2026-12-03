"""Header values for each ingested instrument. Every value is copied from
docs/CORPUS.md sections 1, 4 and 6; change that file first.
Scope rule codes are the DESIGN 3.1 `scope_rule` set."""
from .fixture import Header

READ_DATE = "2026-11-12"

ON = Header(
    instrument="on-esa-2000", jurisdiction="CA-ON",
    title="Employment Standards Act, 2000, S.O. 2000, c. 41", short_cite="ESA 2000",
    kind="statute", consolidation_date="2026-11-09", in_force_from="2026-01-01",
    source_url="https://www.ontario.ca/laws/statute/00e41",
    licence="King's Printer for Ontario policy on legal materials; © King's Printer for Ontario, 2000; not an official version",
    read_date=READ_DATE, read_method="e-Laws Word download (00e41_e.doc), cp1252 text extraction",
    scope_rule="work_location", scope_citation="ESA 2000, s. 3(1)",
    scope_url="https://www.ontario.ca/laws/statute/00e41",
)

BC = Header(
    instrument="bc-esa-1996", jurisdiction="CA-BC",
    title="Employment Standards Act, R.S.B.C. 1996, c. 113", short_cite="BC ESA",
    kind="statute", consolidation_date="2026-11-10", in_force_from="2026-11-03",
    source_url="https://www.bclaws.gov.bc.ca/civix/document/id/complete/statreg/96113_01",
    licence="King's Printer Licence - British Columbia v1.1; not an official version",
    read_date=READ_DATE, read_method="BC Laws complete HTML download, HTML element classes",
    scope_rule="sufficient_connection", scope_citation="BC ESA, s. 3(1)",
    scope_url="https://www.bclaws.gov.bc.ca/civix/document/id/complete/statreg/96113_01#section3",
)

CA = Header(
    instrument="ca-clc-1985", jurisdiction="CA",
    title="Canada Labour Code, R.S.C. 1985, c. L-2, Part III", short_cite="CLC",
    kind="statute", consolidation_date="2026-10-19", in_force_from="2025-12-12",
    source_url="https://laws-lois.justice.gc.ca/eng/acts/L-2/FullText.html",
    licence="Reproduction of Federal Law Order SI/97-5; not an official version",
    read_date=READ_DATE, read_method="Justice Laws XML download (L-2.xml), Part III elements",
    scope_rule="federal_work", scope_citation="CLC, s. 167(1)",
    scope_url="https://laws-lois.justice.gc.ca/eng/acts/L-2/section-167.html",
)

AB = Header(
    instrument="ab-esc-2000", jurisdiction="CA-AB",
    title="Employment Standards Code, R.S.A. 2000, c. E-9", short_cite="AB ESC",
    kind="statute", consolidation_date="2025-11-26", in_force_from="2025-11-26",
    source_url="https://kings-printer.alberta.ca/570.cfm?frm_isbn=9780779858644&search_by=link",
    licence="Alberta King's Printer permission statement; © Alberta King's Printer, 2000; not an official version",
    read_date=READ_DATE, read_method="Alberta King's Printer HTML download (View HTML), paragraph classes",
    scope_rule="place_of_work_ab", scope_citation="AB ESC, s. 2(1)",
    scope_url="https://kings-printer.alberta.ca/1266.cfm?page=e09.cfm&leg_type=Acts&isbncln=9780779858644&display=html",
)

NB = Header(
    instrument="nb-esa-1982", jurisdiction="CA-NB",
    title="Employment Standards Act, S.N.B. 1982, c. E-7.2", short_cite="NB ESA",
    kind="statute", consolidation_date="2026-06-12", in_force_from="2026-06-12",
    source_url="https://laws.gnb.ca/en/document/cs/E-7.2",
    licence="King's Printer for New Brunswick commercial-use licence; Crown statement in NOTICE.md; not an official version",
    read_date="2026-11-17", read_method="laws.gnb.ca HTML download (full text), element ids",
    scope_rule="place_of_work_nb", scope_citation="NB ESA, s. 2",
    scope_url="https://laws.gnb.ca/en/document/cs/E-7.2",
)
