from dataclasses import dataclass, field


@dataclass(frozen=True)
class RequestDraft:
    url: str = field(repr=False)
    method: str
    headers: tuple[tuple[str, str], ...] = field(repr=False)
    body: str | None = field(repr=False)
    basic_auth: tuple[str, str] | None = field(repr=False)
    follow_redirects: bool = False


class InspectionError(ValueError):
    """Safe, user-facing validation message."""
