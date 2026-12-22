"""Shared schema types."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated

from pydantic import AfterValidator


def _as_utc(v: datetime) -> datetime:
    """Attach UTC to naive datetimes read back from SQLite.

    SQLAlchemy's SQLite DATETIME stores no offset, so values come back naive even
    though we always write UTC. Serialising them naive is a real bug: JavaScript
    parses an ISO string without an offset as LOCAL time, which silently shifts
    every timestamp in the UI by the viewer's timezone offset.
    """
    return v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v.astimezone(timezone.utc)


UtcDatetime = Annotated[datetime, AfterValidator(_as_utc)]
