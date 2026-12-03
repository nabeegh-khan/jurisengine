"""Claims in an extractive answer (DESIGN 6.4, D3, D9).

A claim is the lead line ("Under the law of J in force on D") or one template quote
line (`<citation>: "<span>"`). The disclaimer and other lines are not claims; a
refusal has none."""
import re
from dataclasses import dataclass

from ..grounding import template_quotes

# J is a code in runs before 17 Nov 2026 and a name after (DESIGN 5.34)
LEAD = re.compile(r"^Under the law of (.+?) in force on (\d{4}-\d{2}-\d{2})\b")


@dataclass(frozen=True)
class Claim:
    index: int
    kind: str  # "lead" or "quote"
    line: str
    section_id: str | None = None
    label: str = ""
    span: str = ""
    jurisdiction: str | None = None
    as_of: str | None = None


def split_claims(response: dict) -> list[Claim]:
    if response.get("status") != "answer":
        return []
    labels = [(c["section_id"], c.get("citation") or "") for c in response.get("citations") or []]
    claims: list[Claim] = []
    for line in (response.get("text") or "").splitlines():
        lead = LEAD.match(line)
        quote = template_quotes(line, labels)
        if lead:
            claims.append(Claim(len(claims), "lead", line,
                                jurisdiction=lead.group(1), as_of=lead.group(2)))
        elif quote:
            section_id, label, span = quote[0]
            claims.append(Claim(len(claims), "quote", line, section_id, label, span))
    return claims
