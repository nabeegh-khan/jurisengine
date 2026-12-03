"""New Brunswick laws.gnb.ca HTML to provision lines (docs/CORPUS.md section 6). The fragment
copies the markup of the official page read on 17 Nov 2026: element ids carry the structure."""
from corpus.fixture import render
from corpus.instruments import NB
from corpus.nb_html import parse

HTML = """<html><body><div class="card-body history current conso" id="mainContent-document">
<div class="statute-id"><div class="id-document">CHAPTER E-7.2</div></div>
<div class="Border" id="id-pr"><div class="body definitions enact" id="id-pr-en">Her Majesty enacts as follows:</div></div>
<div class="Border" id="ga:l_i-h1"><a class="partitions"/><span class="label disp-block"><div class="head-5 bold">
                    I</div></span><div class="head-5" id="ga:l_i-h1-t1-nb:1">DEFINITIONS</div></div>
<div class="Border" id="se:1"><a class="partitions"/><div class="body Section"><div class="body section">
<div class="Border head-3 sectionheading" id="se:1-sh">Definitions</div><span class="label "><span class="label bold mr-20pt"><a class="linkOtherLang" href="#" data-code="se:1">
1</a></span>In this Act</span><div class="Border definitions" id="se:1-df:boardcommission"><div><span class="text-current">“Board”  </span> means the Labour and Employment Board;<span class="body italic">(Commission)</span></div></div>
<div class="Border definitions" id="se:1-df:collectiveagreement"><div><span class="text-current">“collective agreement”  </span> means an agreement in writing between<span class="body italic">(convention collective)</span>
<div class="Border" id="se:1-df:collectiveagreement-p1:a"><div class="body Paragraph"><div class="Border"><div class="indent-1-1 paragraph"><span class="label"><span class=""><span class="text-normal">
\t\t\t\t(</span>a<span class="text-normal">)
\t\t\t\t</span></span></span>an employer, and</div></div></div></div>
<div class="Border" id="se:1-df:collectiveagreement-pv-nb:1"><div class="body provision"><div class="provision">containing provisions respecting terms;</div></div></div></div></div>
<div class="Border definitions" id="se:1-df:domesticservices"><div><span class="text-current">“domestic services” </span><span class="repealed-parent-text">Repealed: 1984, c.42, s.1</span></div></div>
<div class="body historicalnote">1984, c.42, s.1; 2022, c.33, s.1</div></div></div></div>
<div class="Border" id="ga:l_iii-gb:s_14-h1"><div class="head-5" id="ga:l_iii-gb:s_14-h1-t1-nb:1">HOURS OF<br/>WORK</div></div>
<div class="Border" id="se:16"><a class="partitions"/><div class="body Section"><div class="body section">
<div class="Border head-3 sectionheading" id="se:16-sh">Overtime rate of pay</div><span class="label "><span class="label bold mr-20pt"><a class="linkOtherLang" href="#" data-code="se:16">
16</a></span>Where a regulation is in effect under subsection 15(1), an employee shall be paid one and one-half times the minimum wage rate.</span></div></div></div>
<div class="Border" id="se:24"><a class="partitions"/><div class="body Section"><div class="body section">
<div class="Border head-3 sectionheading" id="se:24-sh">Annual vacation</div><div class="Border" id="se:24-ss:1"><a class="partitions"/>
<div class="body Subsection"><div class="body section"><div class="body subsection"><span class="label"><a class="linkOtherLang" href="#" data-code="se:24-ss:1">
<span class="bold">24</span>(1)</a></span>An employer shall give a vacation.</div></div></div></div>
<div class="Border" id="se:24-ss:1_1"><div class="body Subsection"><div class="body section"><div class="body subsection"><span class="label"><a class="linkOtherLang" href="#" data-code="se:24-ss:1_1">
<span class="bold">24</span>(1.1)</a></span>An employer shall give three regular work weeks.</div></div></div></div>
<div class="Border" id="se:24-ss:3"><div class="body Subsection"><div class="body section"><div class="body subsection"><span class="label"><a class="linkOtherLang" href="#" data-code="se:24-ss:3">
<span class="bold">24</span>(3)</a></span><span class="repealed-parent-text">Repealed: 1988, c.59, s.6</span></div></div></div></div>
<div class="body historicalnote">1988, c.59, s.6; 2000, c.55, s.1</div></div></div></div>
<div class="Border" id="se:25"><div class="body Section"><div class="body section">
<div class="Border head-3 sectionheading" id="se:25-sh">Qualifying employees</div><div class="Border" id="se:25-ss:1">
<div class="body Subsection"><div class="body section"><div class="body subsection"><span class="label"><a class="linkOtherLang" href="#" data-code="se:25-ss:1">
<span class="bold">25</span>(1)</a></span>If an employee qualifies, the employer shall</div>
<div class="Border" id="se:25-ss:1-p1:a"><div class="body Paragraph"><div class="Border"><div class="indent-1-1 paragraph"><span class="label"><span class=""><span class="text-normal">
\t\t\t\t(</span>a<span class="text-normal">)
\t\t\t\t</span></span></span>notify the employee, and</div></div></div></div>
<div class="Border" id="se:25-ss:1-p1:b"><div class="body Paragraph"><div class="Border"><div class="indent-1-1 paragraph"><span class="label"><span class=""><span class="text-normal">
\t\t\t\t(</span>b<span class="text-normal">)
\t\t\t\t</span></span></span>pay the employee,</div>
<div class="Border" id="se:25-ss:1-p1:b-p2:i"><div class="body Subparagraph"><div class="indent-1-1 paragraph"><div class="indent-1-1 paragraph"><span class="label"><span class="label">(i<span class="text-normal">)
\t\t\t\t</span></span></span>four per cent, or</div></div></div></div></div></div></div></div></div></div></div></div></div>
<div class="Border" id="ga:l_iii-gb:se:quot44_01quot-h1"><div class="head-5" id="ga:l_iii-gb:se:quot44_01quot-h1-t1-nb:1">ADOPTION</div><div>Repealed: 1991, c.52, s.2</div><div class="body historicalnote">1991, c.52, s.2</div></div>
<div class="Border" id="se:44_01"><div class="body Section"><div class="body section">
<div class="Border head-3 sectionheading" id="se:44_01-sh">Repealed</div><span class="label "><span class="label bold mr-20pt"><a class="linkOtherLang" href="#" data-code="se:44_01">
44.01</a></span><span class="repealed-parent-text">Repealed: 1991, c.52, s.3</span></span><div class="body historicalnote">1988, c.59, s.18; 1991, c.52, s.3</div></div></div></div>
<div class="Border" id="sc-nb:1"><div class="body">SCHEDULE A</div><div class="body">Minimum Wage Act</div></div>
<div class="Border" id="na-nb:4"><div class="body notabene">N.B. This Act is consolidated to June 12, 2026.</div></div>
</div><div id="aboutModal">Cyberlex Version 2.2.6.0</div></body></html>"""


def lines():
    return [(line.kind, line.number, line.text) for line in parse(HTML)]


def test_parse_new_brunswick_structure():
    assert lines() == [
        ("heading", "", "I DEFINITIONS"),
        ("heading", "", "Definitions"),
        ("section", "1", "In this Act"),
        ("text", "", "“Board” means the Labour and Employment Board;(Commission)"),
        ("text", "", "“collective agreement” means an agreement in writing between(convention collective)"),
        ("text", "", "(a) an employer, and"),
        ("text", "", "containing provisions respecting terms;"),
        ("text", "", "“domestic services” Repealed: 1984, c.42, s.1"),
        ("heading", "", "HOURS OF WORK"),
        ("heading", "", "Overtime rate of pay"),
        ("section", "16", "Where a regulation is in effect under subsection 15(1), an employee shall be paid "
                          "one and one-half times the minimum wage rate."),
        ("heading", "", "Annual vacation"),
        ("section", "24", "(1) An employer shall give a vacation."),
        ("subsection", "1.1", "An employer shall give three regular work weeks."),
        ("subsection", "3", "Repealed: 1988, c.59, s.6"),
        ("heading", "", "Qualifying employees"),
        ("section", "25", "(1) If an employee qualifies, the employer shall"),
        ("clause", "a", "notify the employee, and"),
        ("clause", "b", "pay the employee,"),
        ("text", "", "(i) four per cent, or"),
        ("heading", "", "ADOPTION"),
        ("heading", "", "Repealed"),
        ("section", "44.01", "Repealed: 1991, c.52, s.3"),
    ]


def test_history_notes_schedule_and_editorial_notes_are_dropped():
    text = " ".join(t for _, _, t in lines())
    assert "2022, c.33" not in text and "2000, c.55" not in text and "1988, c.59, s.18" not in text
    assert "SCHEDULE A" not in text and "Minimum Wage Act" not in text
    assert "N.B. This Act" not in text and "Her Majesty" not in text and "Cyberlex" not in text


def test_renders_in_the_fixture_format_with_the_new_brunswick_header():
    out = render(NB, parse(HTML)).splitlines()
    assert out[0] == "@instrument nb-esa-1982" and out[1] == "@jurisdiction CA-NB"
    assert "@scope_rule place_of_work_nb" in out and "@in_force_from 2026-06-12" in out
    assert "24 (1) An employer shall give a vacation." in out
    assert "(1.1) An employer shall give three regular work weeks." in out
    assert "    (a) an employer, and" in out  # a definition's paragraph is continuation text
    assert "    (i) four per cent, or" in out


def test_a_stray_end_tag_does_not_end_the_statute():
    """Verifier pass 1 on #204: an end tag with no open element of its name emptied the stack, and the
    rest of the statute was dropped without an error."""
    stray = HTML.replace("In this Act</span>", "In this Act</span></b>", 1)
    assert [(l.kind, l.number, l.text) for l in parse(stray)] == lines()
