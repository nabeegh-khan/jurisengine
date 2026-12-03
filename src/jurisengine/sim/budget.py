"""Hard stop on estimated model spend (DESIGN 6.3). Checked before every live call; the
model-phrased answer generator (service/llm_phrased.py, DESIGN 5.23) is its first caller. It stops on
estimated cost only: actual cost is not reconciled. Only the project owner raises the cap,
by commit."""
import json
import math
import os
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from . import lockfile

CAP_USD = 10.00
TOLERANCE_USD = 1e-9  # float tolerance only: 0.10 + 0.20 reaches a 0.30 cap and does not cross it
CHECKOUT = Path(__file__).resolve().parents[3]  # src/jurisengine/sim/budget.py -> this checkout's root
LOCK_WAIT_S, LOCK_STEP_S = 2.0, 0.05
REPLACE_TRIES, REPLACE_STEP_S = 5, 0.05  # Windows can refuse os.replace briefly (a reader holds the file)


class BudgetExceeded(RuntimeError):
    pass


class BudgetLocked(BudgetExceeded):
    """Another process held the costs file's lock for longer than the wait."""


class BudgetLockLeft(RuntimeError):
    """The charge was recorded, but this process could not remove its lock file."""


def default_path(run=subprocess.run) -> Path:
    """The git-ignored costs file in the main repository, shared by all its worktrees
    (the parent of `git rev-parse --git-common-dir`); this checkout's root if git cannot say."""
    return _main_root(run) / ".claude" / "sim_costs.json"


def _main_root(run) -> Path:
    try:
        out = run(["git", "rev-parse", "--git-common-dir"], cwd=CHECKOUT,
                  capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return CHECKOUT
    common = (out.stdout or "").strip()
    if out.returncode != 0 or not common:
        return CHECKOUT
    return (CHECKOUT / common).resolve().parent


def _amount(value) -> float | None:
    """A non-negative number as a float (inf for an integer too large for a float); None for
    anything else, NaN and bool included."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except OverflowError:
        return math.inf if value > 0 else None
    return number if number >= 0 else None


def _lock_left(label: str, error, recorded: list) -> Exception:
    """The error for a lock this process could not remove: the charge is recorded or it is not."""
    if recorded:
        return BudgetLockLeft(f"{label}: charge recorded (total {_usd(recorded[0])} USD), but this process "
                              f"could not remove its lock ({error}); delete it before the next charge")
    return BudgetExceeded(f"{label}: nothing recorded, and this process could not remove its lock ({error}); "
                          "delete it before the next charge")


def _valid_amount(value) -> bool:
    """A finite, non-negative number (bool is not a number here)."""
    number = _amount(value)
    return number is not None and math.isfinite(number)


def _shown(value) -> str:
    text = repr(value)
    return text if len(text) <= 40 else text[:37] + "..."


def _usd(value: float) -> str:
    return f"{value:.2f}" if value < 1e6 else f"{value:.3e}"


class Budget:
    def __init__(self, path: Path | None = None, cap: float = CAP_USD):
        if not (_valid_amount(cap) and 0 < cap <= CAP_USD):
            raise ValueError(f"cap must be a finite number above 0 and at most {CAP_USD:.2f}, got {cap!r}")
        self._path = Path(path) if path is not None else default_path()
        self._cap = cap

    def total(self) -> float:
        return self._stored_total(self._read()["total_usd"], "total")

    def charge(self, estimate_usd: float, label: str) -> float:
        """Record a call's estimated cost. A total reaching the cap is allowed; one crossing it
        by more than TOLERANCE_USD raises BudgetExceeded, recording nothing. A non-finite or
        negative estimate raises ValueError before the file is touched. Read, check and write
        happen under an exclusive lock, so two processes cannot both pass the cap."""
        if _amount(estimate_usd) is None or (isinstance(estimate_usd, float) and not math.isfinite(estimate_usd)):
            raise ValueError(f"{label}: estimate must be a finite, non-negative number, got {estimate_usd!r}")
        lock = self._path.with_name(self._path.name + ".lock")
        recorded = []
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with lockfile.held(lock, LOCK_WAIT_S, LOCK_STEP_S):
                recorded.append(self._charge_locked(estimate_usd, label))
            return recorded[0]
        except lockfile.NotReleased as error:
            raise _lock_left(label, error, recorded) from None
        except OSError as error:
            raise BudgetExceeded(f"{label}: {self._path}: cannot read or write the costs file "
                                 f"({error.strerror or error}); treated as over the cap") from None
        except lockfile.Busy:
            raise BudgetLocked(f"{label}: {lock} is still held after {LOCK_WAIT_S} s; if no other "
                               "process is charging, delete that file") from None

    def _charge_locked(self, estimate_usd: float, label: str) -> float:
        state = self._read()
        total = self._stored_total(state["total_usd"], label)
        self._check(total, estimate_usd, label)
        state["total_usd"] = total + estimate_usd
        state["calls"].append({"label": label, "usd": estimate_usd,
                               "at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
        self._write(state)
        return state["total_usd"]

    def _stored_total(self, total, label: str) -> float:
        """The stored total as a float; BudgetExceeded naming the file unless finite and non-negative."""
        if not _valid_amount(total):
            raise BudgetExceeded(f"{label}: {self._path}: stored total {_shown(total)} is not a valid amount; "
                                 "treated as over the cap")
        return float(total)

    def _check(self, total: float, estimate_usd, label: str) -> None:
        """Raise unless adding the estimate to the total stays within the cap."""
        if math.isinf(_amount(estimate_usd)):
            raise BudgetExceeded(f"{label}: {self._path}: estimate {_shown(estimate_usd)} is too large "
                                 "for a float; treated as over the cap")
        if total + estimate_usd > self._cap + TOLERANCE_USD:
            raise BudgetExceeded(f"{label}: {_usd(total)} + {_usd(estimate_usd)} USD "
                                 f"would cross the {_usd(self._cap)} USD cap")

    def _read(self) -> dict:
        """The stored state; a file that cannot be read as one stops the call (BudgetExceeded)."""
        if not self._path.exists():
            return {"total_usd": 0.0, "calls": []}
        try:
            state = json.loads(self._path.read_text(encoding="utf-8"))
        except ValueError:  # bad JSON or bad UTF-8
            raise BudgetExceeded(f"{self._path}: costs file is not valid JSON; treated as over the cap") from None
        if not (isinstance(state, dict) and "total_usd" in state and isinstance(state.get("calls"), list)):
            raise BudgetExceeded(f"{self._path}: costs file lacks total_usd or a calls list; "
                                 "treated as over the cap")
        return state

    def _write(self, state: dict) -> None:
        """Write a temporary file beside the costs file, then replace it whole."""
        temporary = self._path.with_name(self._path.name + ".tmp")
        temporary.write_text(json.dumps(state, indent=1), encoding="utf-8")
        try:
            self._replace(temporary)
        except OSError:
            temporary.unlink(missing_ok=True)
            raise

    def _replace(self, temporary: Path) -> None:
        """os.replace, retried briefly on PermissionError (Windows), then the error is raised."""
        for attempt in range(REPLACE_TRIES):
            try:
                os.replace(temporary, self._path)
                return
            except PermissionError:
                if attempt == REPLACE_TRIES - 1:
                    raise
                time.sleep(REPLACE_STEP_S)
