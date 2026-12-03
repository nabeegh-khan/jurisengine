"""A refusal raised anywhere in the period calculation (DESIGN 5.20)."""


class Refusal(Exception):
    """`code` is the reason code (e.g. MISSING_PARAMETER:role); `detail` names what is missing or
    which provision decides; `context` carries output fields known at the refusal (jurisdiction,
    gaps, exemption)."""

    def __init__(self, code: str, detail: dict | None = None, **context):
        super().__init__(code)
        self.code = code
        self.detail = detail or {}
        self.context = context
