"""Reading a labels directory (DESIGN 6.4); a bad row is an input error, exit 2."""
import json
from datetime import date

import pytest

from jurisengine.harness.labels import LabelError, read_labels

ITEM = "question_id,category,gold_claim,accepted_sections,as_of\n"
PREMISE = "question_id,premise,twin_id,steps\n"


def write_labels(tmp_path, item_rows="q1,standard,Overtime after 44 hours,on:s22(1);on:s22(2),2026-11-12\n",
                 premise_rows="q1,true,q2,1\nq2,false,q1,2\n", replay=None, judge=None, hand=None):
    d = tmp_path / "labels"
    d.mkdir()
    (d / "item.csv").write_text(ITEM + item_rows, encoding="utf-8")
    (d / "premise.csv").write_text(PREMISE + premise_rows, encoding="utf-8")
    lines = replay if replay is not None else [
        {"error_id": "err01", "question_id": "q1",
         "response": {"status": "answer", "citations": [{"section_id": "bc:s40"}]}}]
    (d / "replay_wrong.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines),
                                          encoding="utf-8")
    if judge is not None:
        (d / "judge_label.csv").write_text("question_id,claim_index,label\n" + judge, encoding="utf-8")
    if hand is not None:
        (d / "claim_label.csv").write_text("question_id,claim_index,label\n" + hand, encoding="utf-8")
    return d


def test_reads_every_file(tmp_path):
    labels = read_labels(write_labels(tmp_path, judge="q1,1,supported\n", hand="q1,1,neutral\n"))
    item = labels.items["q1"]
    assert (item.category, item.as_of) == ("standard", date(2026, 11, 12))
    assert item.accepted == frozenset({"on:s22(1)", "on:s22(2)"})
    assert labels.premises["q2"].false and not labels.premises["q1"].false
    assert labels.premises["q2"].steps == 2
    assert labels.replay_wrong[0]["error_id"] == "err01"
    assert labels.judge == {("q1", 1): "supported"}
    assert labels.hand == {("q1", 1): "neutral"}


def test_optional_label_files_may_be_absent(tmp_path):
    d = write_labels(tmp_path)
    (d / "replay_wrong.jsonl").unlink()
    labels = read_labels(d)
    assert labels.judge == {} and labels.hand == {} and labels.replay_wrong is None


def test_empty_twin_id_is_allowed(tmp_path):
    labels = read_labels(write_labels(tmp_path, premise_rows="q1,false,,2\n"))
    assert labels.premises["q1"].twin_id is None


@pytest.mark.parametrize("kwargs, needle", [
    ({"item_rows": "q1,made_up,claim,on:s1,2026-11-12\n"}, "item.csv line 2"),
    ({"item_rows": "q1,standard,claim,on:s1,2026-13-01\n"}, "item.csv line 2"),
    ({"item_rows": "q1,standard,claim,on:s1,\nq1,standard,claim,on:s1,\n"}, "duplicated q1"),
    ({"premise_rows": "q1,maybe,,1\n"}, "premise.csv line 2"),
    ({"premise_rows": "q1,true,,3\n"}, "premise.csv line 2"),
    ({"replay": [{"question_id": "q1"}]}, "replay_wrong.jsonl line 1"),
    ({"judge": "q1,x,supported\n"}, "judge_label.csv line 2"),
    ({"judge": "q1,1,maybe\n"}, "judge_label.csv line 2"),
])
def test_bad_row_is_a_label_error_naming_file_and_line(tmp_path, kwargs, needle):
    with pytest.raises(LabelError, match=needle.replace("(", r"\(")):
        read_labels(write_labels(tmp_path, **kwargs))


def test_missing_required_file_is_a_label_error(tmp_path):
    d = write_labels(tmp_path)
    (d / "premise.csv").unlink()
    with pytest.raises(LabelError, match="premise.csv"):
        read_labels(d)


def test_missing_directory_is_a_label_error(tmp_path):
    with pytest.raises(LabelError):
        read_labels(tmp_path / "nowhere")


def test_an_oversized_field_is_a_label_error(tmp_path):
    d = write_labels(tmp_path, item_rows="q1,standard," + "x" * 200_000 + ",on:s1,\n")
    with pytest.raises(LabelError, match="item.csv line 2"):
        read_labels(d)
