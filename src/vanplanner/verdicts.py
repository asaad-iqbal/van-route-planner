"""What the planner can say about one van."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class VanReason:
    van: str
    rule: str
    text: str
    start: int | None = None
    end: int | None = None
    riders: tuple[str, ...] = ()
    """Booked riders who would be let down."""
