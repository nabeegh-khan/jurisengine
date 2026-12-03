"""Beat 1's computed line (DESIGN 5.9). The weekly threshold is read from the cited text,
never from a table in code, and the line is printed outside the validated answer (review #38 B6)."""
import re

_WEEKLY = re.compile(r"\b(\d+) hours (?:a|per|in each work|in a) week\b")


def weekly_threshold(text: str) -> int | None:
    match = _WEEKLY.search(text)
    return int(match.group(1)) if match else None


def computed_line(hours: int, cited: list[tuple[str, str]]) -> str:
    """cited: (citation, text) in the answer's citation order; the first stating a threshold wins."""
    for citation, text in cited:
        threshold = weekly_threshold(text)
        if threshold is None:
            continue
        owed = max(0, hours - threshold)
        sum_text = (f"{hours} - {threshold} = {owed}" if hours > threshold
                    else f"{hours} hours, threshold {threshold}: {owed}")
        prescribed = " and no other threshold is prescribed for this worker" if "prescribed" in text else ""
        return (f"  computed (not part of the validated answer): {sum_text} hours owed at the overtime "
                f"rate, if every hour worked counts toward the weekly total (the statute may limit which "
                f"hours count){prescribed}; threshold read from {citation}")
    return "  computed: NONE (no weekly threshold stated in the cited text)"
