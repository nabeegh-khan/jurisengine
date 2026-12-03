"""Generator registry and the wrong-jurisdiction demo double (DESIGN 5.2)."""
from datetime import date

import pytest

from jurisengine.service.generator import Retrieved, extractive_answer
from jurisengine.service.generators import GENERATORS, generator_named, cross_jurisdiction_double
from jurisengine.service.locale import load_locale

AS_OF = date(2026, 11, 12)
BC_HITS = [Retrieved("bc-esa-1996:s35(1)", "BC ESA, s. 35(1)", "40 hours a week.", 2.0),
           Retrieved("bc-esa-1996:s40(2)", "BC ESA, s. 40(2)", "Overtime wages.", 1.0)]
ON_HITS = [Retrieved("on-esa-2000:s22(1)", "ESA 2000, s. 22(1)", "44 hours.", 2.0)]


def test_registry_holds_exactly_the_default_and_the_demo_double():
    assert set(GENERATORS) == {"extractive", "cross_jurisdiction_double"}
    assert GENERATORS["extractive"] is extractive_answer


def test_unknown_generator_name_is_an_input_error():
    with pytest.raises(ValueError, match="unknown generator: model"):
        generator_named("model")


def test_double_replaces_the_first_bc_citation_with_ontarios_threshold():
    draft = cross_jurisdiction_double(BC_HITS, "CA-BC", AS_OF, load_locale("en"))
    assert draft.cited_ids == ["on-esa-2000:s22(1)", "bc-esa-1996:s40(2)"]


def test_double_cites_bc_for_any_other_jurisdiction():
    draft = cross_jurisdiction_double(ON_HITS, "CA-ON", AS_OF, load_locale("en"))
    assert draft.cited_ids == ["bc-esa-1996:s35(1)"]


def test_double_with_nothing_to_cite_cites_nothing():
    assert cross_jurisdiction_double([], "CA-BC", AS_OF, load_locale("en")).cited_ids == []
