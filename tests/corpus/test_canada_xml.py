from corpus.canada_xml import parse

XML = """<Statute xmlns:lims="http://justice.gc.ca/lims"><Body>
<Heading level="1"><TitleText>PART II</TitleText></Heading>
<Section><Label>100</Label><Text>Not Part III.</Text></Section>
<Heading level="1"><Label>PART III</Label><TitleText>Standard Hours, Wages</TitleText></Heading>
<Section><MarginalNote>Definitions</MarginalNote><Label>166</Label><Text>In this Part,</Text>
<Definition><Text><DefinedTermEn>overtime</DefinedTermEn> means hours in excess;</Text></Definition></Section>
<Section><MarginalNote>Overtime pay</MarginalNote><Label>174</Label>
<Subsection><Label>(1)</Label><Text>They are entitled to</Text>
<Paragraph><Label>(a)</Label><Text>be paid; or</Text>
<Subparagraph><Label>(i)</Label><Text>a subparagraph</Text></Subparagraph></Paragraph></Subsection>
<Subsection><MarginalNote>Conditions</MarginalNote><Label>(2)</Label><Text>Only if,</Text></Subsection>
<HistoricalNote><HistoricalNoteSubItem>2017, c. 20</HistoricalNoteSubItem></HistoricalNote></Section>
<Section><Label>174.1</Label><Text>Inserted.</Text></Section>
<RelatedOrNotInForce><Section><Label>176</Label><Text>Not in force.</Text></Section></RelatedOrNotInForce>
<Heading level="1"><Label>PART IV</Label><TitleText>Penalties</TitleText></Heading>
<Section><Label>264</Label><Text>Part IV.</Text></Section>
</Body></Statute>"""


def test_parse_part_iii_only():
    got = [(line.kind, line.number, line.text) for line in parse(XML.encode(), part="PART III")]
    assert got == [
        ("heading", "", "PART III Standard Hours, Wages"),
        ("heading", "", "Definitions"),
        ("section", "166", "In this Part,"),
        ("text", "", "overtime means hours in excess;"),
        ("heading", "", "Overtime pay"),
        ("section", "174", "(1) They are entitled to"),
        ("clause", "a", "be paid; or"),
        ("text", "", "(i) a subparagraph"),
        ("heading", "", "Conditions"),
        ("subsection", "2", "Only if,"),
        ("section", "174.1", "Inserted."),
    ]


def test_missing_part_is_an_error():
    import pytest
    with pytest.raises(ValueError, match="PART IX"):
        parse(XML.encode(), part="PART IX")


DEFS = """<Statute><Body><Heading level="1"><Label>PART III</Label><TitleText>Hours</TitleText></Heading>
<Section><Label>166</Label><Text>In this Part,</Text>
<Definition><Text><DefinedTermEn>agreement</DefinedTermEn> means an agreement between</Text>
<Paragraph><Label>(a)</Label><Text>an employer, and</Text></Paragraph>
<Paragraph><Label>(b)</Label><Text>a trade union;</Text></Paragraph></Definition>
<Definition><Text><DefinedTermEn>inspector</DefinedTermEn><Repealed>[Repealed, 2018, c. 27, s. 569]</Repealed></Text></Definition>
<Definition><Text><DefinedTermEn>wages</DefinedTermEn> includes the <XRefExternal>Bank Act</XRefExternal>, and pay;</Text></Definition>
</Section></Body></Statute>"""


def test_inline_labels_and_repeal_notes_keep_a_space_but_inline_terms_do_not_gain_one():
    texts = [line.text for line in parse(DEFS.encode(), part="PART III") if line.kind == "text"]
    assert texts == ["agreement means an agreement between (a) an employer, and (b) a trade union;",
                     "inspector [Repealed, 2018, c. 27, s. 569]",
                     "wages includes the Bank Act, and pay;"]
