from corpus.bc_html import parse

HTML = """<html><body>
<p class="part">Part 4 — Hours of Work and Overtime</p>
<div class="section"><h4>Overtime wages</h4>
<p class="sec "><span class="secnum"><span class="secnumholder"><b>40</b>
  <a name="x"></a>(1) </span></span>An employer must pay,</p>
<p class="para"><span class="num"><span class="holder">(a)</span></span> 1 1/2 times, and</p>
<p class="subpara"><span class="num"><span class="holder">(i)</span></span> a subpara</p>
<p class="para sandwich">closing words.</p>
<p class="sub"><span class="num"><span class="holder">(2) </span></span>Weekly overtime.</p>
</div>
<div class="section"><h4>Repealed</h4>
<p class="sec nosubsecnum"><span class="secnum"><span class="secnumholder"><b>41</b>
  </span></span>[Repealed 2002-42-20.]</p></div>
<p class="copyright">Copyright (c) King's Printer</p>
</body></html>"""


def test_parse_bc_structure():
    got = [(line.kind, line.number, line.text) for line in parse(HTML)]
    assert got == [
        ("heading", "", "Part 4 — Hours of Work and Overtime"),
        ("heading", "", "Overtime wages"),
        ("section", "40", "(1) An employer must pay,"),
        ("clause", "a", "1 1/2 times, and"),
        ("text", "", "(i) a subpara"),
        ("text", "", "closing words."),
        ("subsection", "2", "Weekly overtime."),
        ("heading", "", "Repealed"),
        ("section", "41", "[Repealed 2002-42-20.]"),
    ]


FORMULA = """<html><body><div class="section"><h4>Statutory holiday pay</h4>
<p class="sec "><span class="secnum"><span class="secnumholder"><b>45</b> (1) </span></span>Paid an average day's pay determined by the formula</p>
<table class="tablestyle1"><tbody><tr><td colname="c1">amount paid ÷ days worked</td></tr></tbody></table>
<table class="tablestyle4"><tbody><tr><td>where</td><td> </td></tr>
<tr><td>amount paid</td><td> is the amount paid, and</td></tr></tbody></table>
<p class="sub"><span class="num"><span class="holder">(2) </span></span>Applies anyway.</p>
<p class="def">"day" means a 24 hour period;</p></div></body></html>"""


def test_table_rows_and_definitions_continue_the_open_provision():
    got = [(line.kind, line.number, line.text) for line in parse(FORMULA)]
    assert got == [
        ("heading", "", "Statutory holiday pay"),
        ("section", "45", "(1) Paid an average day's pay determined by the formula"),
        ("text", "", "amount paid ÷ days worked"),
        ("text", "", "where"),
        ("text", "", "amount paid is the amount paid, and"),
        ("subsection", "2", "Applies anyway."),
        ("text", "", "\"day\" means a 24 hour period;"),
    ]


STACKED = """<html><body><div class="section"><h4>Minimum wage adjustment</h4>
<p class="sub"><span class="num"><span class="holder">(4) </span></span>The following formula applies:</p>
<table class="tablestyle1"><tbody><tr><td rowspan="3">adjusted minimum wage = previous minimum wage ×</td><td>Index A</td></tr>
<tr><td><hr /></td></tr><tr><td>Index B</td></tr></tbody></table></div></body></html>"""


def test_stacked_fraction_keeps_its_division():
    texts = [line.text for line in parse(STACKED) if line.kind == "text"]
    assert texts == ["adjusted minimum wage = previous minimum wage × (Index A/Index B)"]
