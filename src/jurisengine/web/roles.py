"""The caller's role on the page path (DESIGN 5.26): from the employee record (the HR system's fact)
or the X-User-Role header, never from the question text. The header mocks the auth layer: in
production a gateway sets it from a verified token and strips any value a client sends."""
from fastapi import HTTPException

from ..service.exemptions import RECORD_ROLES

NO_EXCLUDED_ROLE = "employee"
HEADER_VALUES = frozenset({NO_EXCLUDED_ROLE, *RECORD_ROLES})


def header_role(values: list[str]) -> str | None:
    """The header's role, exactly one of HEADER_VALUES; two headers or any other value is a 422
    (pass 1 on #171: with two headers the first silently won)."""
    if not values:
        return None
    if len(values) > 1:
        raise HTTPException(422, "send X-User-Role at most once")
    if values[0] not in HEADER_VALUES:
        raise HTTPException(422, f"X-User-Role must be one of {sorted(HEADER_VALUES)}")
    return values[0]


def _excluded(role: str | None) -> str | None:
    return None if role in (None, NO_EXCLUDED_ROLE) else role


def role_for_header(header: str | None) -> tuple[str | None, dict | None]:
    """No record: the header is the role (absent: no role, no trace step)."""
    if header is None:
        return None, None
    return _excluded(header), {"step": "role", "role": header, "source": "header"}


def role_for_record(record_role: str | None, header: str | None) -> tuple[str | None, dict | None]:
    """A record: its role decides, as the record states it (None when it has none); a header that
    differs from the record is kept in the trace, never applied."""
    if record_role is None and header is None:
        return None, None
    step = {"step": "role", "role": record_role, "source": "record"}
    if header is not None and _excluded(header) != record_role:
        step["header"] = header
    return _excluded(record_role), step
