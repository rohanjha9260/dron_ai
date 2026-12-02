"""Shared Pydantic v2 response envelopes and validation types."""

import re
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel

_EMAIL_REGEX = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$")


def _validate_and_normalize_email(value: str) -> str:
    cleaned = value.strip().lower()
    if len(cleaned) > 255 or not _EMAIL_REGEX.match(cleaned):
        raise ValueError("Invalid email address format")
    return cleaned


NormalizedEmail = Annotated[str, AfterValidator(_validate_and_normalize_email)]


class MessageResponse(BaseModel):
    """Standard status/confirmation message envelope."""

    success: bool = True
    message: str
    data: dict[str, Any] | None = None
