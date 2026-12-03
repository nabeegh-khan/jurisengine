"""The sections DESIGN 5.20 cites, with the parser's citation labels, and verbatim quotes of them.

Section IDs and labels are data (DESIGN 3.2: the parser builds both; a test compares every label
here with the parser's). Text is always read through the ports at run time."""
from datetime import date

from .refusal import Refusal

CITATION = {
    "on-esa-2000:s1(1)": "ESA 2000, s. 1(1)",
    "on-esa-2000:s1(3)": "ESA 2000, s. 1(3)",
    "on-esa-2000:s5(1)": "ESA 2000, s. 5(1)",
    "on-esa-2000:s5(2)": "ESA 2000, s. 5(2)",
    "on-esa-2000:s22(1)": "ESA 2000, s. 22(1)",
    "on-esa-2000:s22(2)": "ESA 2000, s. 22(2)",
    "on-esa-2000:s22(2)(b)": "ESA 2000, s. 22(2)(b)",
    "on-esa-2000:s22(3)": "ESA 2000, s. 22(3)",
    "on-esa-2000:s22(3.1)": "ESA 2000, s. 22(3.1)",
    "on-esa-2000:s22(3.2)": "ESA 2000, s. 22(3.2)",
    "on-esa-2000:s22(7)": "ESA 2000, s. 22(7)",
    "on-esa-2000:s31": "ESA 2000, s. 31",
    "bc-esa-1996:s1(1)": "BC ESA, s. 1(1)",
    "bc-esa-1996:s1(2)": "BC ESA, s. 1(2)",
    "bc-esa-1996:s3(2)": "BC ESA, s. 3(2)",
    "bc-esa-1996:s4": "BC ESA, s. 4",
    "bc-esa-1996:s32(2)": "BC ESA, s. 32(2)",
    "bc-esa-1996:s35(1)": "BC ESA, s. 35(1)",
    "bc-esa-1996:s36(1)": "BC ESA, s. 36(1)",
    "bc-esa-1996:s37(6)": "BC ESA, s. 37(6)",
    "bc-esa-1996:s40(1)": "BC ESA, s. 40(1)",
    "bc-esa-1996:s40(1)(a)": "BC ESA, s. 40(1)(a)",
    "bc-esa-1996:s40(1)(b)": "BC ESA, s. 40(1)(b)",
    "bc-esa-1996:s40(2)": "BC ESA, s. 40(2)",
    "bc-esa-1996:s40(3)": "BC ESA, s. 40(3)",
    "bc-esa-1996:s42(1)": "BC ESA, s. 42(1)",
    "bc-esa-1996:s42(2)": "BC ESA, s. 42(2)",
    "bc-esa-1996:s46": "BC ESA, s. 46",
    "ca-clc-1985:s166": "CLC, s. 166",
    "ca-clc-1985:s168(1)": "CLC, s. 168(1)",
    "ca-clc-1985:s169(1)(a)": "CLC, s. 169(1)(a)",
    "ca-clc-1985:s169(2)": "CLC, s. 169(2)",
    "ca-clc-1985:s169(3)": "CLC, s. 169(3)",
    "ca-clc-1985:s169.1(1)": "CLC, s. 169.1(1)",
    "ca-clc-1985:s170": "CLC, s. 170",
    "ca-clc-1985:s170(2)": "CLC, s. 170(2)",
    "ca-clc-1985:s174(1)": "CLC, s. 174(1)",
    "ca-clc-1985:s174(1)(a)": "CLC, s. 174(1)(a)",
    "ca-clc-1985:s174(1)(b)": "CLC, s. 174(1)(b)",
    "ca-clc-1985:s174(2)": "CLC, s. 174(2)",
    "ca-clc-1985:s174(3)": "CLC, s. 174(3)",
    "ab-esc-2000:s1(1)": "AB ESC, s. 1(1)",
    "ab-esc-2000:s2.1(1)(b)": "AB ESC, s. 2.1(1)(b)",
    "ab-esc-2000:s3": "AB ESC, s. 3",
    "ab-esc-2000:s4": "AB ESC, s. 4",
    "ab-esc-2000:s21": "AB ESC, s. 21",
    "ab-esc-2000:s21(a)": "AB ESC, s. 21(a)",
    "ab-esc-2000:s21(b)": "AB ESC, s. 21(b)",
    "ab-esc-2000:s22(1)": "AB ESC, s. 22(1)",
    "ab-esc-2000:s22(2)": "AB ESC, s. 22(2)",
    "ab-esc-2000:s23(1)": "AB ESC, s. 23(1)",
    "ab-esc-2000:s23(2)": "AB ESC, s. 23(2)",
    "ab-esc-2000:s23(2)(a)": "AB ESC, s. 23(2)(a)",
    "ab-esc-2000:s23(2)(b)": "AB ESC, s. 23(2)(b)",
    "ab-esc-2000:s23.1(1)": "AB ESC, s. 23.1(1)",
    "ab-esc-2000:s33": "AB ESC, s. 33",
}


def text(ports, section_id: str, as_of: date) -> str:
    """The section's in-force text with its descendants; a missing text refuses."""
    found = ports.provision_text(section_id, as_of)
    if not found:
        raise Refusal(f"RULE_NOT_READ:{section_id}", {"section_id": section_id, "as_of": as_of.isoformat()})
    return found


def quote(ports, section_id: str, as_of: date, term: str | None = None) -> dict:
    """{section_id, citation, quote}. Without `term`, the whole text; with it, the verbatim span
    from `term` (a definition's opening words) to the next semicolon, or to the end."""
    found = text(ports, section_id, as_of)
    if term is not None:
        start = found.find(term)
        if start < 0:
            raise Refusal(f"RULE_NOT_READ:{section_id}", {"section_id": section_id, "term": term})
        end = found.find(";", start)
        found = found[start:] if end < 0 else found[start:end + 1]
    return {"section_id": section_id, "citation": CITATION[section_id], "quote": found.strip()}
