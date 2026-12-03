"""The committed corpus files carry the provisions quoted in docs/CORPUS.md."""
from pathlib import Path

import pytest

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"

QUOTED = {
    "on-esa-2000": [
        "22 (1) Subject to subsection (1.1), an employer shall pay an employee overtime pay of at "
        "least one and one-half times his or her regular rate for each hour of work in excess of 44 "
        "hours in each work week or, if another threshold is prescribed, that prescribed threshold.",
        "(a) the employee’s work is to be performed in Ontario; or",
    ],
    "bc-esa-1996": [
        "35 (1) An employer must pay an employee overtime wages in accordance with section 40 if the "
        "employer requires, or directly or indirectly allows, the employee to work more than 8 hours "
        "a day or 40 hours a week.",
        "(2) An employer must pay an employee who works over 40 hours a week, and is not working under "
        "an averaging agreement under section 37, 1 1/2 times the employee's regular wage for the time "
        "over 40 hours.",
        "(3) For the purpose of calculating weekly overtime under subsection (2), only the first 8 hours "
        "worked by an employee in each day are counted, no matter how long the employee works on any "
        "day of the week.",
    ],
    "ca-clc-1985": [
        "(a) the standard hours of work of an employee shall not exceed eight hours in a day and forty "
        "hours in a week; and",
        "(a) be paid for the overtime at a rate of wages not less than one and one-half times their "
        "regular rate of wages; or",
    ],
    "ab-esc-2000": [
        "2 (1) This Act applies to all employers and employees, including the Crown in right of Alberta "
        "and its employees, except as otherwise provided in this Part.",
        "21 Overtime hours in respect of a work week are",
        "(b) an employee’s hours of work in excess of 44 hours in the work week,",
        "22 (1) An employer must pay an employee overtime pay for overtime hours at an overtime rate "
        "that is at least 1.5 times the employee’s wage rate.",
    ],
    "nb-esa-1982": [
        "2 Except where exempted under this Act or the regulations, all employers and employees whose "
        "relations are subject to the legislative authority of the Legislature are bound by this Act, "
        "notwithstanding that the work or services may be performed in whole or in part outside New Brunswick.",
        "16 Where a regulation is in effect under subsection 15(1), an employee who works for an employer "
        "in excess of the prescribed maximum hours of work shall be paid by the employer at a rate of not "
        "less than one and one-half times the minimum wage rate.",
        "15 (1) The Lieutenant-Governor in Council may by regulation prescribe the maximum number of hours",
        "(c) fix a maximum number of hours of work for which the minimum wage shall be paid;",
        "18 (1) This section does not apply to an employee who",
        "(2) Subject to subsections (3), (4) and (5), an employer shall give to an employee a holiday on "
        "each public holiday and pay to the employee their regular wages for each public holiday.",
        "24 (1) An employer, not later than four months after the vacation pay year ends, shall give to an "
        "employee who has less than eight years of continuous employment",
        "(1.1) An employer, not later than four months after the vacation pay year ends,",
        "(a) two weeks notice in writing, where the employee has been employed by the employer for a "
        "continuous period of employment of six months or more but less than five years; and",
        "34 (1) Notwithstanding sections 30 and 32 an employer may terminate or layoff an employee without "
        "notice upon payment in lieu of notice",
        "44.029 (1) In this section,",
    ],
}


@pytest.mark.parametrize("instrument", sorted(QUOTED))
def test_quoted_provisions_open_lines_of_the_corpus_file(instrument):
    lines = (CORPUS / f"{instrument}.txt").read_text(encoding="utf-8").splitlines()
    for quote in QUOTED[instrument]:
        assert any(line.startswith(quote) for line in lines), quote[:60]


def test_not_in_force_ontario_text_is_absent():
    text = (CORPUS / "on-esa-2000.txt").read_text(encoding="utf-8")
    assert "Note: On a day to be named" not in text
    assert "62 weeks after it began if the employee also took placement of a child leave" not in text


def test_ontario_section_47_1_not_in_force_is_absent():
    lines = (CORPUS / "on-esa-2000.txt").read_text(encoding="utf-8").splitlines()
    assert not any(line.startswith("47.1 ") for line in lines)


def test_ontario_repealed_stub_after_amendments_block_is_kept():
    lines = (CORPUS / "on-esa-2000.txt").read_text(encoding="utf-8").splitlines()
    assert "143 Repealed: 2019, c. 12, s. 42 (2)." in lines


def test_bc_holiday_pay_formula_is_kept_under_s45():
    text = (CORPUS / "bc-esa-1996.txt").read_text(encoding="utf-8")
    s45 = text.index("\n45 (1) ")
    assert "    amount paid ÷ days worked" in text[s45:s45 + 600]


def test_notice_file_carries_the_bc_licence_statement_word_for_word():
    notice = (CORPUS / "NOTICE.md").read_text(encoding="utf-8")
    assert ("They have not, however, been produced in affiliation with, or with the endorsement of, "
            "the Province of British Columbia and THESE MATERIALS ARE NOT AN OFFICIAL VERSION.") in notice
    assert "© King's Printer for Ontario, 2000." in notice
    assert "SI/97-5" in notice
    assert "© Alberta King's Printer, 2000." in notice
    assert ("The Crown in right of the Province of New Brunswick retains title to all rights, including "
            "copyright, in New Brunswick Acts and regulations and assumes no responsibility for the accuracy, "
            "reliability or currency of this unofficial reproduction or any materials derived therefrom.") in notice


@pytest.mark.parametrize("instrument, sections", [("on-esa-2000", 259), ("bc-esa-1996", 154), ("ca-clc-1985", 217),
                                                   ("ab-esc-2000", 191)])
def test_section_counts_match_corpus_md(instrument, sections):
    import re
    lines = (CORPUS / f"{instrument}.txt").read_text(encoding="utf-8").splitlines()
    assert sum(1 for line in lines if re.match(r"\d+(\.\d+)* ", line)) == sections


def test_notice_keeps_the_bc_copyright_line():
    assert "Copyright © King's Printer, Victoria, British Columbia, Canada" in (CORPUS / "NOTICE.md").read_text(encoding="utf-8")


def test_alberta_repealed_range_is_not_attached_to_s_8_1():
    text = (CORPUS / "ab-esc-2000.txt").read_text(encoding="utf-8")
    assert "c28 s1(4)" not in text
    lines = text[text.index("\n8.1 ") + 1:].split("\n")
    assert lines[0].endswith("established by regulation.")
    assert not lines[1].startswith("    ")


def test_new_brunswick_history_notes_are_not_in_the_corpus_file():
    text = (CORPUS / "nb-esa-1982.txt").read_text(encoding="utf-8")
    assert "1984, c.42, s.2" not in text  # s. 4's history note
    assert "�" not in text
