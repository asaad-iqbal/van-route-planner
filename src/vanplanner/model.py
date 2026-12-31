"""Riders, vans, problems and plans. All times are whole seconds after midnight."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

from .town import Town

MINUTE = 60
DAY = 24 * 60 * MINUTE


def clock(seconds: int) -> str:
    """``27600`` as ``7:40``. Seconds are shown only when there are some."""
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, MINUTE)
    text = f"{hours}:{minutes:02d}"
    return f"{text}:{secs:02d}" if secs else text


def parse_clock(text: str) -> int:
    """``07:40`` or ``07:40:30`` as seconds after midnight."""
    match = re.fullmatch(r"(\d{1,2}):(\d{2})(?::(\d{2}))?", text.strip())
    if match:
        hours, minutes, secs = (int(part or 0) for part in match.groups())
        if hours < 24 and minutes < 60 and secs < 60:
            return hours * 3600 + minutes * MINUTE + secs
    raise ValueError(f"not a time of day: {text!r}")


@dataclass(frozen=True)
class Rider:
    """One request: a group travelling together from a pickup to a drop-off corner.

    The van may start boarding between ``earliest`` and ``latest``, must reach the
    drop-off by ``arrive_by``, and the group stays on board at most ``max_ride``.
    A wheelchair user takes a wheelchair place; the rest of the group takes seats.
    """

    id: str
    name: str
    pickup: int
    dropoff: int
    earliest: int
    latest: int
    arrive_by: int
    party: int = 1
    wheelchair: bool = False
    max_ride: int = 30 * MINUTE

    @property
    def seats(self) -> int:
        return self.party - int(self.wheelchair)

    @property
    def wheelchairs(self) -> int:
        return int(self.wheelchair)


@dataclass(frozen=True)
class Van:
    """A van leaves ``start`` after ``shift_start`` and is back there by ``shift_end``."""

    id: str
    name: str
    start: int
    seats: int
    wheelchairs: int
    shift_start: int
    shift_end: int


@dataclass(frozen=True)
class Boarding:
    """How long getting in, or getting out, takes."""

    base: int = 60
    extra_person: int = 30
    wheelchair: int = 120

    def seconds(self, rider: Rider) -> int:
        chair = self.wheelchair if rider.wheelchair else 0
        return self.base + self.extra_person * (rider.party - 1) + chair


@dataclass(frozen=True)
class Problem:
    """A town, the riders in the order they asked, and the vans."""

    town: Town
    riders: tuple[Rider, ...]
    vans: tuple[Van, ...]
    boarding: Boarding = field(default_factory=Boarding)

    def __post_init__(self) -> None:
        corners = len(self.town.coords)
        _unique("rider", [r.id for r in self.riders])
        _unique("van", [v.id for v in self.vans])
        for r in self.riders:
            if not (0 <= r.pickup < corners and 0 <= r.dropoff < corners):
                raise ValueError(f"rider {r.id}: no such corner")
            if r.pickup == r.dropoff:
                raise ValueError(f"rider {r.id}: pickup and drop-off are the same corner")
            if r.party < 1:
                raise ValueError(f"rider {r.id}: a party has at least one person")
            if not 0 <= r.earliest <= r.latest:
                raise ValueError(f"rider {r.id}: the latest pickup is before the earliest")
            if r.max_ride <= 0:
                raise ValueError(f"rider {r.id}: the longest ride must be more than nothing")
        for v in self.vans:
            if not 0 <= v.start < corners:
                raise ValueError(f"van {v.id}: no such corner")
            if v.seats < 0 or v.wheelchairs < 0:
                raise ValueError(f"van {v.id}: places cannot be negative")
            if not 0 <= v.shift_start <= v.shift_end:
                raise ValueError(f"van {v.id}: the shift ends before it starts")

    def rider(self, rider_id: str) -> Rider:
        for r in self.riders:
            if r.id == rider_id:
                return r
        raise KeyError(f"no rider {rider_id!r}")

    def van(self, van_id: str) -> Van:
        for v in self.vans:
            if v.id == van_id:
                return v
        raise KeyError(f"no van {van_id!r}")


def _unique(what: str, ids: Sequence[str]) -> None:
    if len(set(ids)) != len(ids):
        raise ValueError(f"two {what}s share an id")


@dataclass(frozen=True)
class Stop:
    rider: str
    kind: Literal["pickup", "dropoff"]
    node: int
    time: int
    """When boarding, or getting out, starts."""


@dataclass(frozen=True)
class Route:
    van: str
    leave: int
    back: int
    stops: tuple[Stop, ...]


@dataclass(frozen=True)
class Plan:
    routes: tuple[Route, ...]
    unserved: tuple[str, ...]

    @property
    def served(self) -> tuple[str, ...]:
        return tuple(s.rider for r in self.routes for s in r.stops if s.kind == "pickup")
