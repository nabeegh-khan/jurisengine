"""Header lines (`@key value`) to an Instrument."""
import re
from datetime import date

from .model import Instrument, ParseError

REQUIRED = ("instrument", "jurisdiction", "title", "short_cite", "kind",
            "consolidation_date", "in_force_from",
            "source_url", "licence", "read_date", "read_method",
            "scope_rule", "scope_citation", "scope_url")
KINDS = ("statute", "regulation")
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
JURISDICTION = re.compile(r"CA(?:-[A-Z]{2})?")
CODE = re.compile(r"[a-z0-9]+(?:_[a-z0-9]+)*")


def read_header_line(line: str, lineno: int, fields: dict[str, str]) -> None:
    if len(line) < 2 or line[1].isspace():
        raise ParseError(f"line {lineno}: '@' must be followed directly by a field name (DESIGN 3.4)")
    parts = line[1:].split(None, 1)
    key = parts[0] if parts else ""
    value = parts[1].strip() if len(parts) > 1 else ""
    if key not in REQUIRED:
        raise ParseError(f"line {lineno}: unknown header field @{key}")
    if key in fields:
        raise ParseError(f"line {lineno}: duplicate header field @{key}")
    if not value:
        raise ParseError(f"line {lineno}: empty header field @{key}")
    fields[key] = value


def build_instrument(fields: dict[str, str]) -> Instrument:
    missing = [k for k in REQUIRED if k not in fields]
    if missing:
        raise ParseError(f"missing header field(s): {', '.join(missing)}")
    _require(SLUG.fullmatch(fields["instrument"]), "instrument", fields)
    _require(JURISDICTION.fullmatch(fields["jurisdiction"]), "jurisdiction", fields)
    _require(fields["kind"] in KINDS, "kind", fields)
    _require(CODE.fullmatch(fields["scope_rule"]), "scope_rule", fields)
    return Instrument(
        id=fields["instrument"],
        jurisdiction=fields["jurisdiction"],
        title=fields["title"],
        short_cite=fields["short_cite"],
        kind=fields["kind"],
        consolidation_date=_date(fields, "consolidation_date"),
        in_force_from=_date(fields, "in_force_from"),
        source_url=fields["source_url"],
        licence=fields["licence"],
        read_date=_date(fields, "read_date"),
        read_method=fields["read_method"],
        scope_rule=fields["scope_rule"],
        scope_citation=fields["scope_citation"],
        scope_url=fields["scope_url"],
    )


def _require(ok: object, key: str, fields: dict[str, str]) -> None:
    if not ok:
        raise ParseError(f"invalid header field @{key}: {fields[key]!r}")


def _date(fields: dict[str, str], key: str) -> date:
    try:
        return date.fromisoformat(fields[key])
    except ValueError:
        raise ParseError(f"invalid header field @{key}: {fields[key]!r}") from None
