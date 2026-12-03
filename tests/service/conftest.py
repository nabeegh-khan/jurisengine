"""Service tests give the same result on any day (DESIGN 5.8): the CLI's default as-of is
the run date, so it is fixed here to the date the corpus was read. A test that needs another
"today" patches jurisengine.service.cli.date itself."""
from datetime import date

import pytest

import jurisengine.service.cli as cli

READ_DATE = date(2026, 11, 12)


class _FixedDate(date):
    @classmethod
    def today(cls):
        return READ_DATE


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(cli, "date", _FixedDate)
