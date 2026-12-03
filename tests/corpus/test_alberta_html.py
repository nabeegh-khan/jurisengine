from corpus.alberta_html import parse

HTML = """<html><body>
<p class=TOCContents>21 Overtime hours ........ 20</p>
<p class=Title>EMPLOYMENT STANDARDS CODE</p>
<p class=Preamble>WHEREAS it is fitting;</p>
<p class=PartTitle><span>Part 2<br>Standards</span></p>
<p class=DivisionTitle><span>Division 4<br>
Overtime and Overtime Pay</span></p>
<p class=Sidenote><span>Overtime hours</span></p>
<p class=Section><span class=SectionNumber><span>21</span></span><span>&nbsp;&nbsp;&nbsp;Overtime hours in respect of a work week
are</span></p>
<p class=Clause><span>                             (a)    the total of hours in excess of 8 on each work&#8209;day, or</span></p>
<p class=Subclause><span>                    (i)    a subclause</span></p>
<p class=Clause><span>                             (b)    hours in excess of 44 hours in the work week,</span></p>
<p class=Subsection><span>whichever is greater.</span></p>
<p class=Citation><span>1996 cE-10.3 s21</span></p>
<p class=Sidenote2><span>Overtime pay</span></p>
<p class=Section><span class=SectionNumber><span>22</span></span><b><span>(1)</span></b><span>&nbsp;&nbsp;An employer must pay 1.5 times.</span></p>
<p class=Subsection><b><span>(1.1)</span></b><span>&nbsp;&nbsp;Inserted text.</span></p>
<p class=Paragraph><span>(A) an uppercase paragraph</span></p>
<p class=andoror><span>or</span></p>
<p class=Clause><span>   (a.1)    an inserted clause</span></p>
<p class=Section><span class=SectionNumbernew0><span>9 </span></span><span>and </span><span class=SectionNumbernew0><span>10</span></span><span>&nbsp;&nbsp;&nbsp;Repealed 2020 c28 s1(4).</span></p>
<p class=Section><span class=SectionNumbernew><span>20</span></span><span>&nbsp;&nbsp;&nbsp;Repealed 2017 c9 s13.</span></p>
<p class=Heading><span>Layoff and Recall</span></p>
<p class=Sidenote><span>Payment of money received</span></p>
<p class=MsoNormal><span class=SectionNumber><span>121</span></span><b><span>(1)</span></b><span>&nbsp;When money is received.</span></p>
<p class=MsoNormal><b><span>(2)</span></b><span>&nbsp;In the case of a joint debt,</span></p>
<p class=MsoNormal><span>     (a)    if no application is made,</span></p>
<p class=MsoNormal><span>RSA 2000 cE&#8209;9 s121;2017 c9 s79</span></p>
<p class=Subsection><span>139 Repealed RSA 2000 cE&#8209;9 s139.</span></p>
<p class=Subsection><span class=SectionNumber><span>140</span></span><span>&nbsp;Repealed RSA 2000 cE&#8209;9 s140.</span></p>
<p class=Subsection><span> </span></p>
</body></html>"""


def test_parse_alberta_structure():
    got = [(line.kind, line.number, line.text) for line in parse(HTML)]
    assert got == [
        ("heading", "", "Part 2 Standards"),
        ("heading", "", "Division 4 Overtime and Overtime Pay"),
        ("heading", "", "Overtime hours"),
        ("section", "21", "Overtime hours in respect of a work week are"),
        ("clause", "a", "the total of hours in excess of 8 on each work-day, or"),
        ("text", "", "(i) a subclause"),
        ("clause", "b", "hours in excess of 44 hours in the work week,"),
        ("text", "", "whichever is greater."),
        ("heading", "", "Overtime pay"),
        ("section", "22", "(1) An employer must pay 1.5 times."),
        ("subsection", "1.1", "Inserted text."),
        ("text", "", "(A) an uppercase paragraph"),
        ("text", "", "or"),
        ("clause", "a.1", "an inserted clause"),
        ("section", "20", "Repealed 2017 c9 s13."),
        ("heading", "", "Layoff and Recall"),
        ("heading", "", "Payment of money received"),
        ("section", "121", "(1) When money is received."),
        ("subsection", "2", "In the case of a joint debt,"),
        ("clause", "a", "if no application is made,"),
        ("section", "139", "Repealed RSA 2000 cE-9 s139."),
        ("section", "140", "Repealed RSA 2000 cE-9 s140."),
    ]


DEFINITIONS = """<html><body><p class=Sidenote><span>Definitions</span></p>
<p class=Section><span class=SectionNumber><span>1</span></span><b><span>(1)</span></b><span>&nbsp;In this Act,</span></p>
<p class=Clause><span>   (z)    &#8220;wages&#8221; means salary;</span></p>
<p class=Clause><span>   (aa)    &#8220;week&#8221; means 7 days;</span></p>
<p class=Subsection><b><span>(2)</span></b><span>&nbsp;A reference.</span></p>
<p class=Clause><span>   (a)    applies here,</span></p></body></html>"""


def test_lettered_definitions_are_continuation_text():
    got = [(line.kind, line.number, line.text) for line in parse(DEFINITIONS)]
    assert got == [
        ("heading", "", "Definitions"),
        ("section", "1", "(1) In this Act,"),
        ("text", "", "(z) “wages” means salary;"),
        ("text", "", "(aa) “week” means 7 days;"),
        ("subsection", "2", "A reference."),
        ("clause", "a", "applies here,"),
    ]


def test_nothing_but_headings_before_the_first_section_is_kept():
    kinds = [line.kind for line in parse(HTML)]
    assert kinds[0] == "heading"
    texts = " ".join(line.text for line in parse(HTML))
    assert "WHEREAS" not in texts and "EMPLOYMENT STANDARDS CODE" not in texts and "......" not in texts


PREAMBLE = """<html><body><p class=Heading><span>Preamble</span></p>
<p class=Paragraph><span>RECOGNIZING that it is fitting;</span></p>
<p class=Section><span>ACKNOWLEDGING that a Section paragraph may have no number;</span></p>
<p class=Heading><span>Interpretation</span></p>
<p class=Section><span class=SectionNumber><span>1</span></span><span>&nbsp;In this Act,</span></p></body></html>"""


def test_text_before_the_first_section_is_dropped():
    got = [(line.kind, line.text) for line in parse(PREAMBLE)]
    assert got == [("heading", "Preamble"), ("heading", "Interpretation"), ("section", "In this Act,")]


NOTES = """<html><body><p class=Sidenote><span>Termination</span></p>
<p class=Section><span class=SectionNumber><span>66</span></span><span>&nbsp;An employer must pay.</span></p>
<p class=Citation><span>RSA 2000 cE-9 s66</span></p>
<p class=Subsection><i><span>(NOTE:&nbsp;&nbsp;&nbsp;Please see section 54.3(a) of the Employment Standards Regulation (AR 14/97).)</span></i></p>
<p class=Subsection><b><span>(3)</span></b><span>, </span><b><span>(4)</span></b><span>&nbsp;Repealed 2017 c9 s3.</span></p>
<p class=Subsection><b><span>Division 10</span></b><span>&nbsp;&nbsp;&nbsp;Repealed 2017 c9 s45.</span></p>
<p class=PartTitle><span>Part 3<br>Administration</span></p></body></html>"""


def test_editorial_notes_and_division_repeal_lines_are_dropped():
    got = [(line.kind, line.number, line.text) for line in parse(NOTES)]
    assert got == [
        ("heading", "", "Termination"),
        ("section", "66", "An employer must pay."),
        ("heading", "", "Part 3 Administration"),
    ]


def test_history_citations_are_dropped():
    texts = [line.text for line in parse(HTML)]
    assert "1996 cE-10.3 s21" not in texts
    assert not any(t.startswith("RSA 2000 cE-9 s121") for t in texts)
