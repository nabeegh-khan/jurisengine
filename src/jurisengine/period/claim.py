"""Claimed against owed (DESIGN 5.20 Rule 4): arithmetic on the records given, never a finding."""
FACT_LINE = ("Whether these hours were worked is a question of fact. "
             "This calculation takes the hours records as given.")


def compare(claimed: float | None, periods: list[dict], gaps: list[dict]) -> dict | None:
    if claimed is None:
        return None
    required = sum(p["overtime"]["total"] for p in periods)
    driving = sorted((p for p in periods if p["overtime"]["total"] > 0),
                     key=lambda p: (-p["overtime"]["total"], p["start"]))
    return {"claimed": claimed, "required": required, "difference": claimed - required,
            "on_computed_periods_only": bool(gaps),
            "drivers": [{"start": p["start"], "end": p["end"], "overtime": p["overtime"]["total"]} for p in driving],
            "fact_line": FACT_LINE}
