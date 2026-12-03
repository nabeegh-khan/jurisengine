"""An exclusive lock between processes: a lock file created with O_CREAT | O_EXCL (DESIGN 6.3)."""
import os
import secrets
import time
from contextlib import contextmanager
from pathlib import Path

OS_NAME = os.name  # read at call time, so a test can stand in for another platform


class Busy(RuntimeError):
    """The lock file still existed when the wait ran out."""


class NotReleased(RuntimeError):
    """This holder's lock file could not be removed (the message names it)."""


@contextmanager
def held(lock: Path, wait_s: float, step_s: float):
    """Hold `lock` for the block; retry every `step_s` for at most `wait_s`, then raise Busy.
    On leaving, the lock file is removed only if it still holds this holder's token."""
    lock = Path(lock)
    token = f"{os.getpid()}-{secrets.token_hex(8)}"
    _acquire(lock, token, wait_s, step_s)
    try:
        yield
    finally:
        _release(lock, token)


def _acquire(lock: Path, token: str, wait_s: float, step_s: float) -> None:
    deadline = time.monotonic() + wait_s
    while True:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            pass
        except PermissionError as error:
            if OS_NAME != "nt":  # only Windows reports a file being deleted as PermissionError
                raise PermissionError(f"cannot create the lock file {lock}: {error.strerror or error}") from None
        else:
            os.write(fd, token.encode())
            os.close(fd)  # closed before use: Windows cannot unlink an open file
            return
        if time.monotonic() >= deadline:
            raise Busy(str(lock))
        time.sleep(step_s)


def _release(lock: Path, token: str) -> None:
    """Remove the lock if its bytes are still our token; a lock already gone or holding other
    bytes (any bytes, not only text) raises nothing. A lock we cannot remove raises NotReleased."""
    try:
        if lock.read_bytes() == token.encode("ascii"):
            lock.unlink()
    except FileNotFoundError:
        pass
    except OSError as error:
        raise NotReleased(f"{lock}: {error.strerror or error}") from None
