"""S1 budget hard stop, DESIGN 6.3: bad estimates, a bad stored total, the boundary, the path."""
import json
import math
import os
import subprocess
import threading
import time
from pathlib import Path

import pytest

from jurisengine.sim import budget as budget_module
from jurisengine.sim.budget import (CAP_USD, Budget, BudgetExceeded, BudgetLocked, BudgetLockLeft,
                                    default_path)

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("estimate", [math.nan, math.inf, -math.inf, -50.0, -0.01])
def test_a_non_finite_or_negative_estimate_is_rejected_before_the_file_is_touched(tmp_path, estimate):
    path = tmp_path / "costs.json"
    with pytest.raises(ValueError):
        Budget(path).charge(estimate, "bad")
    assert not path.exists()


def test_a_rejected_estimate_leaves_an_existing_file_unchanged(tmp_path):
    path = tmp_path / "costs.json"
    Budget(path).charge(4.00, "a")
    before = path.read_bytes()
    with pytest.raises(ValueError):
        Budget(path).charge(math.nan, "b")
    assert path.read_bytes() == before


def test_nan_then_a_large_charge_is_still_stopped(tmp_path):
    budget = Budget(tmp_path / "costs.json")
    with pytest.raises(ValueError):
        budget.charge(math.nan, "nan")
    with pytest.raises(BudgetExceeded):
        budget.charge(1000.00, "large")


@pytest.mark.parametrize("stored", [math.nan, math.inf, -5.0, "3.00", None])
def test_a_bad_stored_total_counts_as_exceeded(tmp_path, stored):
    path = tmp_path / "costs.json"
    path.write_text(json.dumps({"total_usd": stored, "calls": []}), encoding="utf-8")
    before = path.read_bytes()
    with pytest.raises(BudgetExceeded) as error:
        Budget(path).charge(0.01, "next")
    assert str(path) in str(error.value)
    assert path.read_bytes() == before


def test_a_charge_that_reaches_the_cap_exactly_is_allowed(tmp_path):
    budget = Budget(tmp_path / "costs.json")
    budget.charge(4.00, "a")
    assert budget.charge(6.00, "b") == pytest.approx(10.00)


def test_one_cent_over_the_cap_is_stopped(tmp_path):
    with pytest.raises(BudgetExceeded):
        Budget(tmp_path / "costs.json").charge(10.01, "a")
    budget = Budget(tmp_path / "other.json")
    budget.charge(10.00, "full")
    with pytest.raises(BudgetExceeded):
        budget.charge(0.01, "one cent more")


def test_tenths_that_sum_to_the_cap_are_allowed(tmp_path):
    # 0.1 has no exact binary form; ten of them must still reach, not cross, 1.00
    budget = Budget(tmp_path / "costs.json", cap=1.00)
    for i in range(10):
        budget.charge(0.10, f"c{i}")
    assert budget.total() == pytest.approx(1.00)


def test_a_float_sum_just_over_the_cap_by_rounding_error_is_allowed(tmp_path):
    # 0.10 + 0.20 is 0.30000000000000004 in binary floating point
    budget = Budget(tmp_path / "costs.json", cap=0.30)
    budget.charge(0.10, "a")
    assert budget.charge(0.20, "b") == pytest.approx(0.30)


# Where the costs file lives: the main repository, shared by every worktree.

WORKTREE_ROOT = Path(budget_module.__file__).resolve().parents[3]


def _git_answer(stdout, returncode=0):
    def run(*args, **kwargs):
        return subprocess.CompletedProcess(args, returncode, stdout=stdout, stderr="")
    return run


def test_the_costs_file_sits_in_the_main_repository_named_by_git(tmp_path):
    main_git = tmp_path / "main" / ".git"
    assert default_path(_git_answer(f"{main_git}\n")) == tmp_path / "main" / ".claude" / "sim_costs.json"


def test_a_relative_git_common_dir_is_read_from_the_checkout():
    assert default_path(_git_answer(".git\n")) == WORKTREE_ROOT / ".claude" / "sim_costs.json"


def test_without_git_the_costs_file_falls_back_to_the_checkout():
    def missing(*args, **kwargs):
        raise FileNotFoundError("git")
    fallback = WORKTREE_ROOT / ".claude" / "sim_costs.json"
    assert default_path(missing) == fallback
    assert default_path(_git_answer("", returncode=128)) == fallback


def test_the_default_budget_uses_the_main_repository_of_this_checkout():
    common = subprocess.run(["git", "rev-parse", "--git-common-dir"], cwd=WORKTREE_ROOT,
                            capture_output=True, text=True, check=True).stdout.strip()
    main_root = (WORKTREE_ROOT / common).resolve().parent
    assert default_path() == main_root / ".claude" / "sim_costs.json"
    assert Budget()._path == default_path()


# The cap itself.

@pytest.mark.parametrize("cap", [math.nan, math.inf, 0.0, -1.0, CAP_USD + 0.01, "5", None, True])
def test_a_cap_that_is_not_finite_positive_and_within_the_constant_is_rejected(tmp_path, cap):
    with pytest.raises(ValueError):
        Budget(tmp_path / "costs.json", cap=cap)


def test_the_constant_cap_itself_is_accepted(tmp_path):
    assert Budget(tmp_path / "costs.json", cap=CAP_USD).charge(CAP_USD, "all") == pytest.approx(CAP_USD)


# Tiny charges are counted; the tolerance is a float tolerance, not a cent.

def test_a_thousand_tiny_charges_are_all_counted(tmp_path):
    budget = Budget(tmp_path / "costs.json")
    for i in range(1000):
        budget.charge(4e-7, f"t{i}")
    assert budget.total() == pytest.approx(4e-4, rel=1e-6)


def test_a_tenth_of_a_micro_dollar_over_the_cap_is_stopped(tmp_path):
    with pytest.raises(BudgetExceeded):
        Budget(tmp_path / "costs.json").charge(CAP_USD + 1e-7, "just over")


# A corrupted costs file stops the call and names the file.

@pytest.mark.parametrize("content", ["", "{bad", "[]", '{"calls": []}', '{"total_usd": 1.0}',
                                     '{"total_usd": 1.0, "calls": "x"}', "\xff"])
def test_a_corrupted_costs_file_stops_with_its_name(tmp_path, content):
    path = tmp_path / "costs.json"
    path.write_bytes(content.encode("latin-1"))
    with pytest.raises(BudgetExceeded) as error:
        Budget(path).charge(0.01, "next")
    assert str(path) in str(error.value)
    assert path.read_bytes() == content.encode("latin-1")


def test_the_message_for_a_huge_estimate_stays_short(tmp_path):
    with pytest.raises(BudgetExceeded) as error:
        Budget(tmp_path / "costs.json").charge(1e300, "huge")
    assert len(str(error.value)) < 200


# Two processes (here two threads) cannot both pass the cap.

def test_two_concurrent_charges_cannot_both_pass_the_cap(tmp_path, monkeypatch):
    path = tmp_path / "costs.json"
    real_read = Budget._read

    def slow_read(self):
        state = real_read(self)
        time.sleep(0.3)
        return state

    monkeypatch.setattr(Budget, "_read", slow_read)
    results = []

    def charge(label):
        try:
            Budget(path).charge(6.00, label)
            results.append("ok")
        except BudgetLocked:  # a lock timeout is not a cap stop
            results.append("locked")
        except BudgetExceeded:
            results.append("stopped")

    threads = [threading.Thread(target=charge, args=(f"t{i}",)) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == ["ok", "stopped"]
    assert json.loads(path.read_text(encoding="utf-8"))["total_usd"] == pytest.approx(6.00)


def test_a_lock_that_stays_held_stops_the_call_with_a_clear_error(tmp_path, monkeypatch):
    monkeypatch.setattr(budget_module, "LOCK_WAIT_S", 0.2)
    path = tmp_path / "costs.json"
    lock = tmp_path / "costs.json.lock"
    lock.write_text("held", encoding="utf-8")
    with pytest.raises(BudgetLocked) as error:
        Budget(path).charge(0.01, "blocked")
    assert str(lock) in str(error.value)
    assert not path.exists()


def test_the_lock_is_released_after_a_charge_and_after_a_stop(tmp_path):
    path = tmp_path / "costs.json"
    Budget(path).charge(9.00, "a")
    with pytest.raises(BudgetExceeded):
        Budget(path).charge(5.00, "b")
    assert not (tmp_path / "costs.json.lock").exists()


def test_the_costs_file_is_replaced_whole_never_written_in_place(tmp_path, monkeypatch):
    calls = []
    real_replace = os.replace

    def spy(src, dst):
        calls.append((Path(src).name, Path(dst).name))
        real_replace(src, dst)

    monkeypatch.setattr(budget_module.os, "replace", spy)
    Budget(tmp_path / "costs.json").charge(1.00, "a")
    assert calls == [("costs.json.tmp", "costs.json")]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["costs.json"]


# The call log, a lock released during the wait, and failures that must stop cleanly.

def test_each_charge_is_logged_with_its_label_and_estimate(tmp_path):
    path = tmp_path / "costs.json"
    Budget(path).charge(1.25, "first")
    Budget(path).charge(2.50, "second")
    calls = json.loads(path.read_text(encoding="utf-8"))["calls"]
    assert [(c["label"], c["usd"]) for c in calls] == [("first", 1.25), ("second", 2.50)]


def test_a_lock_released_during_the_wait_lets_the_charge_through(tmp_path):
    # held 0.2 s against the default 2.0 s wait: a tenfold margin for a slow CI runner
    path = tmp_path / "costs.json"
    lock = tmp_path / "costs.json.lock"
    lock.write_text("another process", encoding="utf-8")
    releaser = threading.Timer(0.2, lock.unlink)
    releaser.start()
    try:
        assert Budget(path).charge(1.00, "after the wait") == pytest.approx(1.00)
    finally:
        releaser.join()
    assert not lock.exists()


def test_a_lock_that_vanishes_during_a_charge_does_not_undo_the_recorded_charge(tmp_path, monkeypatch):
    path = tmp_path / "costs.json"
    real_read = Budget._read

    def read_and_lose_the_lock(self):
        (tmp_path / "costs.json.lock").unlink()
        return real_read(self)

    monkeypatch.setattr(Budget, "_read", read_and_lose_the_lock)
    assert Budget(path).charge(1.00, "a") == pytest.approx(1.00)
    assert json.loads(path.read_text(encoding="utf-8"))["total_usd"] == pytest.approx(1.00)


def _assert_stopped_cleanly(path, before, error, tmp_path):
    assert str(path) in str(error.value)
    assert (path.read_bytes() if path.is_file() else None) == before
    assert not (tmp_path / "costs.json.lock").exists()
    assert not (tmp_path / "costs.json.tmp").exists()


def test_a_huge_integer_estimate_stops_naming_the_file(tmp_path):
    path = tmp_path / "costs.json"
    with pytest.raises(BudgetExceeded) as error:
        Budget(path).charge(10 ** 400, "huge")
    _assert_stopped_cleanly(path, None, error, tmp_path)
    assert len(str(error.value)) < 300


def test_a_huge_integer_stored_total_stops_naming_the_file(tmp_path):
    path = tmp_path / "costs.json"
    path.write_text('{"total_usd": ' + "9" * 400 + ', "calls": []}', encoding="utf-8")
    before = path.read_bytes()
    with pytest.raises(BudgetExceeded) as error:
        Budget(path).charge(0.01, "next")
    _assert_stopped_cleanly(path, before, error, tmp_path)
    assert len(str(error.value)) < 300


def test_a_costs_path_that_is_a_directory_stops_naming_it(tmp_path):
    path = tmp_path / "costs.json"
    path.mkdir()
    with pytest.raises(BudgetExceeded) as error:
        Budget(path).charge(0.01, "a")
    assert str(path) in str(error.value)
    assert not (tmp_path / "costs.json.lock").exists()


def test_an_unreadable_costs_file_stops_naming_it(tmp_path, monkeypatch):
    path = tmp_path / "costs.json"
    Budget(path).charge(1.00, "a")
    before = path.read_bytes()
    real_read_text = Path.read_text

    def denied(self, *args, **kwargs):
        if self == path:
            raise PermissionError(13, "Permission denied", str(self))
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", denied)
    with pytest.raises(BudgetExceeded) as error:
        Budget(path).charge(0.01, "b")
    monkeypatch.undo()
    _assert_stopped_cleanly(path, before, error, tmp_path)


def test_a_replace_refused_briefly_is_retried(tmp_path, monkeypatch):
    refusals, real_replace = [], os.replace

    def flaky(src, dst):
        if len(refusals) < 2:
            refusals.append(1)
            raise PermissionError(13, "Access is denied", str(dst))
        real_replace(src, dst)

    monkeypatch.setattr(budget_module.os, "replace", flaky)
    assert Budget(tmp_path / "costs.json").charge(1.00, "a") == pytest.approx(1.00)


def test_a_replace_refused_for_good_stops_naming_the_file(tmp_path, monkeypatch):
    path = tmp_path / "costs.json"
    Budget(path).charge(1.00, "a")
    before = path.read_bytes()

    def refused(src, dst):
        raise PermissionError(13, "Access is denied", str(dst))

    monkeypatch.setattr(budget_module.os, "replace", refused)
    with pytest.raises(BudgetExceeded) as error:
        Budget(path).charge(0.01, "b")
    _assert_stopped_cleanly(path, before, error, tmp_path)


@pytest.mark.parametrize("stored", [math.nan, "3.00", -1.0])
def test_total_never_returns_an_invalid_stored_total(tmp_path, stored):
    path = tmp_path / "costs.json"
    path.write_text(json.dumps({"total_usd": stored, "calls": []}), encoding="utf-8")
    with pytest.raises(BudgetExceeded) as error:
        Budget(path).total()
    assert str(path) in str(error.value)


# A lock that cannot be removed after the charge is written.

def _refuse_unlink(monkeypatch, lock):
    real_unlink = type(lock).unlink

    def refuse(self, *args, **kwargs):
        if self == lock:
            raise PermissionError(13, "Access is denied", str(self))
        return real_unlink(self, *args, **kwargs)

    monkeypatch.setattr(type(lock), "unlink", refuse)


def test_a_lock_left_after_a_recorded_charge_names_the_lock_and_says_recorded(tmp_path, monkeypatch):
    path, lock = tmp_path / "costs.json", tmp_path / "costs.json.lock"
    _refuse_unlink(monkeypatch, lock)
    with pytest.raises(BudgetLockLeft) as error:
        Budget(path).charge(1.00, "a")
    message = str(error.value)
    assert str(lock) in message and "recorded" in message
    assert "cannot read or write the costs file" not in message
    state = json.loads(path.read_text(encoding="utf-8"))
    assert state["total_usd"] == pytest.approx(1.00) and len(state["calls"]) == 1


def test_a_lock_left_after_a_cap_stop_names_the_lock_and_records_nothing(tmp_path, monkeypatch):
    path, lock = tmp_path / "costs.json", tmp_path / "costs.json.lock"
    Budget(path).charge(9.00, "a")
    before = path.read_bytes()
    _refuse_unlink(monkeypatch, lock)
    with pytest.raises(BudgetExceeded) as error:
        Budget(path).charge(5.00, "b")
    assert str(lock) in str(error.value) and "nothing recorded" in str(error.value)
    assert path.read_bytes() == before
