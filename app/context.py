import re
from contextvars import ContextVar

from app.models import Principal

principal_var: ContextVar[Principal | None] = ContextVar("principal", default=None)
request_id_var: ContextVar[str] = ContextVar("request_id", default="")
channel_var: ContextVar[str] = ContextVar("channel", default="rest")


def current_principal() -> Principal | None:
    return principal_var.get()


_KEY_PATTERN = re.compile(r"ska_[A-Za-z0-9_\-]{8,}")


def scrub(text: str) -> str:
    return _KEY_PATTERN.sub("[redacted-key]", text or "")
