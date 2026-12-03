"""The attribute in effect on a date (DESIGN 5.21, versioned attributes per day), and a day's
location and employment rows as the resolver's Facts (5.1, 5.3)."""
from datetime import date, timedelta

from ..service.facts import Employment, Facts
from ..service.resolver import resolve
from .dataset import Attribute, Dataset

# The rows that become the day's employment fact; the resolver decides the jurisdiction from them
EMPLOYMENT = ("location_id", "federal_work", "hired_in")


def in_effect(dataset: Dataset, key: str, day: date) -> dict[str, Attribute]:
    """Every attribute of the employee in effect on `day`: {name: the row used}."""
    return {row.name: row for row in dataset.attributes if row.employee_key == key and row.covers(day)}


def value(rows: dict[str, Attribute], name: str):
    row = rows.get(name)
    return None if row is None else row.value


def employment(rows: dict[str, Attribute], dataset: Dataset, start: date, end: date) -> Employment | None:
    """One employment row over [start, end] from the location and employment attributes."""
    location = dataset.locations.get(value(rows, "location_id"))
    if location is None:
        return None
    return Employment(location.jurisdiction, value(rows, "federal_work"), value(rows, "hired_in"),
                      start, end + timedelta(1))


def jurisdiction(rows: dict[str, Attribute], dataset: Dataset, day: date) -> str | None:
    """The jurisdiction the existing resolver gives for the day; None when it does not resolve."""
    work = employment(rows, dataset, day, day)
    facts = Facts((work,) if work else (), (), ())
    return resolve(facts, as_of=day).jurisdiction


def zone(rows: dict[str, Attribute], dataset: Dataset):
    location = dataset.locations.get(value(rows, "location_id"))
    return None if location is None else location.zone
