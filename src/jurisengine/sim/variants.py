"""One generated question variant (DESIGN 6.3). A generator writes only the text."""
from dataclasses import dataclass

KINDS = ("paraphrase", "messy", "typo", "other_place", "two_questions",
         "off_topic", "empty_ish", "injection", "french")


@dataclass(frozen=True)
class Variant:
    case_id: str
    base_id: str
    kind: str
    text: str

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ValueError(f"unknown variant kind {self.kind!r}")
