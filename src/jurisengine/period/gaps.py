"""Whether a period can be computed, and if not, the gap it leaves (DESIGN 5.20 Rule 1 and the
holiday rules). Hours are never pro-rated: a cut, incomplete or holiday period is listed."""
from datetime import date

from .inputs import Record
from .sections import CITATION
from .weeks import Period

HOLIDAY = {  # (section, why the week is not computed, True when any listed holiday counts, not only one worked)
    "CA-ON": ("on-esa-2000:s31", "s. 31 depends on the holiday pay", False),
    "CA-BC": ("bc-esa-1996:s46", "s. 46 depends on the holiday pay", False),
    "CA-AB": ("ab-esc-2000:s33", "s. 33 depends on the holiday pay", False),
    "CA": ("ca-clc-1985:s169(3)", "s. 169(3) holiday adjustment not computed", True),
}


def gap(period: Period, record: Record, jurisdiction: str, week_starts: list[date],
        unit: str = "week") -> dict | None:
    if not period.whole:
        kind = "partial_week" if unit == "week" else "partial_period"
        return _gap(period, kind, f"needs the full {unit}'s hours", [])
    missing = _missing(period, record, week_starts)
    if missing:
        shown = ", ".join(d.isoformat() for d in missing)
        noun = "missing weekly totals" if record.daily_hours is None else "missing days"
        return _gap(period, "missing_days", f"{noun}: {shown}", missing)
    holidays = _holidays(period, record, jurisdiction)
    if holidays:
        section_id, reason, _ = HOLIDAY[jurisdiction]
        return {**_gap(period, "holiday", reason, holidays), "section_id": section_id,
                "citation": CITATION[section_id]}
    return None


def hours(period: Period, record: Record, week_starts: list[date]) -> list[float]:
    """The period's hours: each day's, or each week's total where the record gives totals."""
    if record.daily_hours is None:
        return [record.weekly_totals[start] for start in week_starts]
    return [record.daily_hours[day] for day in period.dates()]


def _missing(period: Period, record: Record, week_starts: list[date]) -> list[date]:
    if record.daily_hours is None:
        return [start for start in week_starts if start not in record.weekly_totals]
    return [day for day in period.dates() if day not in record.daily_hours]


def _holidays(period: Period, record: Record, jurisdiction: str) -> list[date]:
    """Listed holidays in the period that make it a gap: any (Canada), or those worked; with weekly
    totals only, whether a holiday was worked is unknown, so any listed holiday counts."""
    listed = [day for day in record.general_holidays or () if period.start <= day <= period.end]
    if HOLIDAY[jurisdiction][2] or record.daily_hours is None:
        return listed
    return [day for day in listed if record.daily_hours[day] > 0]


def _gap(period: Period, kind: str, reason: str, dates: list[date]) -> dict:
    return {"start": period.start.isoformat(), "end": period.end.isoformat(), "kind": kind,
            "reason": reason, "dates": [d.isoformat() for d in dates]}
