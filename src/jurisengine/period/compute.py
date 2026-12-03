"""One period's overtime hours (DESIGN 5.20, per-week arithmetic). Every threshold, cap and rate
comes from a Rule read from the cited text; the arithmetic is on the record's hours."""
from dataclasses import dataclass

from .rules import Rule, rate_key

NO_RATE = "none"  # key for overtime hours with no rate line (Alberta overtime agreement, s. 22(2))


@dataclass(frozen=True)
class Overtime:
    by_rate: dict[str, float]
    figures: dict
    rules: tuple[Rule, ...]  # the rules this period's figures used, cited on its line

    @property
    def total(self) -> float:
        return sum(self.by_rate.values())


def ontario(total: float, rules: dict[str, Rule]) -> Overtime:
    """ESA 2000 s. 22(1): hours over the weekly threshold."""
    weekly = rules["weekly"].value
    return Overtime({rate_key(rules["rate"]): max(0.0, total - weekly)},
                    {"threshold": weekly}, (rules["weekly"], rules["rate"]))


def ontario_averaged(total: float, weeks: int, rules: dict[str, Rule], limit: tuple[Rule, ...]) -> Overtime:
    """ESA 2000 s. 22(2): the period's hours over the weekly threshold times the weeks."""
    threshold = rules["weekly"].value * weeks
    return Overtime({rate_key(rules["rate"]): max(0.0, total - threshold)},
                    {"threshold": threshold, "weekly_threshold": rules["weekly"].value, "weeks": weeks},
                    (rules["weekly"], rules["rate"], *limit))


def british_columbia(days: list[float], rules: dict[str, Rule]) -> Overtime:
    """BC ESA s. 40: daily hours over D at the first rate and over E at double; weekly, the first
    C hours of each day over W (s. 40(3)), so no hour is counted twice."""
    low, high, cap, weekly = (rules[k].value for k in ("daily", "double", "cap", "weekly"))
    daily_low = sum(max(0.0, min(d, high) - low) for d in days)
    daily_high = sum(max(0.0, d - high) for d in days)
    counted = sum(min(d, cap) for d in days)
    weekly_hours = max(0.0, counted - weekly)
    by_rate: dict[str, float] = {}
    for rule, hours in ((rules["daily_rate"], daily_low), (rules["weekly_rate"], weekly_hours),
                        (rules["double_rate"], daily_high)):
        by_rate[rate_key(rule)] = by_rate.get(rate_key(rule), 0.0) + hours
    figures = {"daily": {rate_key(rules["daily_rate"]): daily_low, rate_key(rules["double_rate"]): daily_high},
               "weekly_counted": counted, "weekly": weekly_hours}
    return Overtime(by_rate, figures, tuple(rules.values()))


def canada(days: list[float], rules: dict[str, Rule]) -> Overtime:
    """CLC ss. 166 and 169(1)(a), a reading: standard hours are the smaller of W and each day's
    hours up to D, summed; overtime is the rest of the week's hours."""
    standard = min(rules["weekly"].value, sum(min(d, rules["daily"].value) for d in days))
    return Overtime({rate_key(rules["rate"]): sum(days) - standard}, {"standard": standard},
                    (rules["daily"], rules["weekly"], rules["rate"]))


def alberta(days: list[float], rules: dict[str, Rule]) -> Overtime:
    """AB ESC s. 21: the greater of the daily excess and the weekly excess."""
    daily = sum(max(0.0, d - rules["daily"].value) for d in days)
    weekly = max(0.0, sum(days) - rules["weekly"].value)
    rate = rules.get("rate")  # absent under an overtime agreement (s. 22(2))
    used = (rules["daily"], rules["weekly"]) + ((rate,) if rate else ())
    return Overtime({rate_key(rate) if rate else NO_RATE: max(daily, weekly)}, {"daily": daily, "weekly": weekly},
                    used)


DAILY = {"CA-BC": british_columbia, "CA": canada, "CA-AB": alberta}
