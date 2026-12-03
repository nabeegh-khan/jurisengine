"""Reciprocal rank fusion (DESIGN 5.33): untuned, k = 60, ties by section ID in byte order."""
import pytest

from jurisengine.service.fusion import K, rrf


def test_k_is_the_papers_constant():
    assert K == 60


def test_a_provision_in_both_lists_beats_one_in_a_single_list():
    fused = rrf([["a", "b"], ["b", "c"]])
    assert [d for d, _ in fused] == ["b", "a", "c"]
    assert fused[0][1] == pytest.approx(1 / 62 + 1 / 61)
    assert fused[1][1] == pytest.approx(1 / 61)


def test_equal_scores_are_ordered_by_section_id_in_byte_order():
    # 'a' and 'B' are both first in one list; byte order puts 'B' (0x42) before 'a' (0x61)
    assert [d for d, _ in rrf([["a"], ["B"]])] == ["B", "a"]


def test_an_empty_list_adds_nothing():
    assert rrf([["x", "y"], []]) == rrf([["x", "y"]])


def test_a_repeated_id_within_one_list_counts_once_and_later_ids_move_up():
    assert rrf([["a", "a", "b"]]) == rrf([["a", "b"]])
