"""S1 budget lock, DESIGN 6.3: a lock file this process owns, released only by its owner."""
import time

import pytest

from jurisengine.sim import lockfile


def test_the_lock_is_removed_after_the_block(tmp_path):
    lock = tmp_path / "x.lock"
    with lockfile.held(lock, 1.0, 0.01):
        assert lock.exists()
    assert not lock.exists()


def test_a_lock_now_held_by_another_owner_is_left_in_place(tmp_path):
    lock = tmp_path / "x.lock"
    with lockfile.held(lock, 1.0, 0.01):
        lock.write_text("another process", encoding="utf-8")
    assert lock.read_text(encoding="utf-8") == "another process"


def test_a_lock_that_vanished_during_the_block_raises_nothing(tmp_path):
    lock = tmp_path / "x.lock"
    with lockfile.held(lock, 1.0, 0.01):
        lock.unlink()
    assert not lock.exists()


def test_two_holders_write_different_tokens(tmp_path):
    tokens = []
    for _ in range(2):
        with lockfile.held(tmp_path / "x.lock", 1.0, 0.01):
            tokens.append((tmp_path / "x.lock").read_text(encoding="utf-8"))
    assert tokens[0] != tokens[1]


def _denied(*args, **kwargs):
    raise PermissionError(13, "Permission denied")


def test_permission_denied_outside_windows_raises_at_once(tmp_path, monkeypatch):
    monkeypatch.setattr(lockfile, "OS_NAME", "posix")
    monkeypatch.setattr(lockfile.os, "open", _denied)
    started = time.monotonic()
    with pytest.raises(PermissionError, match="cannot create the lock file"):
        with lockfile.held(tmp_path / "x.lock", 5.0, 0.01):
            pass
    assert time.monotonic() - started < 2.0  # the wait is 5 s; failing at once leaves a wide margin


def test_permission_denied_on_windows_is_treated_as_busy(tmp_path, monkeypatch):
    monkeypatch.setattr(lockfile, "OS_NAME", "nt")
    monkeypatch.setattr(lockfile.os, "open", _denied)
    with pytest.raises(lockfile.Busy):
        with lockfile.held(tmp_path / "x.lock", 0.1, 0.01):
            pass


def test_a_lock_holding_non_utf8_bytes_is_left_without_an_error(tmp_path):
    lock = tmp_path / "x.lock"
    with lockfile.held(lock, 1.0, 0.01):
        lock.write_bytes(b"\xff\xfe not a token")
    assert lock.read_bytes() == b"\xff\xfe not a token"


def test_a_lock_that_cannot_be_removed_raises_naming_the_lock(tmp_path, monkeypatch):
    lock = tmp_path / "x.lock"
    real_unlink = type(lock).unlink

    def refuse(self, *args, **kwargs):
        if self == lock:
            raise PermissionError(13, "Access is denied", str(self))
        return real_unlink(self, *args, **kwargs)

    monkeypatch.setattr(type(lock), "unlink", refuse)
    with pytest.raises(lockfile.NotReleased) as error:
        with lockfile.held(lock, 1.0, 0.01):
            pass
    assert str(lock) in str(error.value)
