"""The small changes the planner may suggest, and how each one alters a problem."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Literal

from .model import MINUTE, Problem, Rider, Van

Kind = Literal[
    "arrive", "ride", "later", "earlier", "shift start", "shift end", "fewer", "extra van"
]


@dataclass(frozen=True)
class Change:
    """One change: ``amount`` is minutes, or people for "fewer", or vans for "extra van"."""

    kind: Kind
    amount: int
    rider: str
    van: str | None = None

    def apply(self, problem: Problem) -> Problem:
        """A copy of the problem with this change made. The original is not altered."""
        extra = self.amount * MINUTE
        rider = problem.rider(self.rider)
        if self.kind == "extra van":
            return replace(problem, vans=(*problem.vans, _spare_van(problem, rider)))
        if self.kind in ("shift start", "shift end"):
            assert self.van is not None
            van = problem.van(self.van)
            if self.kind == "shift start":
                van = replace(van, shift_start=max(0, van.shift_start - extra))
            else:
                van = replace(van, shift_end=van.shift_end + extra)
            return replace(problem, vans=tuple(van if v.id == van.id else v for v in problem.vans))

        if self.kind == "later":
            rider = replace(rider, latest=rider.latest + extra, arrive_by=rider.arrive_by + extra)
        elif self.kind == "earlier":
            rider = replace(rider, earliest=max(0, rider.earliest - extra))
        elif self.kind == "arrive":
            rider = replace(rider, arrive_by=rider.arrive_by + extra)
        elif self.kind == "ride":
            rider = replace(rider, max_ride=rider.max_ride + extra)
        else:
            rider = replace(rider, party=rider.party - self.amount)
        return replace(
            problem, riders=tuple(rider if r.id == rider.id else r for r in problem.riders)
        )

    def phrase(self, problem: Problem) -> str:
        """The change in words, to follow "Mina would fit"."""
        minutes = f"{self.amount} minute{'' if self.amount == 1 else 's'}"
        if self.kind == "later":
            return f"with a pickup up to {minutes} later"
        if self.kind == "earlier":
            return f"if ready {minutes} earlier"
        if self.kind == "arrive":
            return f"if arriving up to {minutes} later is fine"
        if self.kind == "ride":
            return f"with a ride up to {minutes} longer"
        if self.kind == "fewer":
            left = problem.rider(self.rider).party - self.amount
            return f"if only {left} {'person travels' if left == 1 else 'people travel'}"
        if self.kind == "extra van":
            return "with one more van"
        assert self.van is not None
        name = problem.van(self.van).name
        if self.kind == "shift start":
            return f"if {name} starts {minutes} earlier"
        return f"if {name} works {minutes} longer"


def _spare_van(problem: Problem, rider: Rider) -> Van:
    """A van like the best one in the fleet, on duty for the whole day of the others."""
    fleet = problem.vans
    taken = {v.id for v in fleet}
    number = 1
    while f"spare{number}" in taken:
        number += 1
    return Van(
        id=f"spare{number}",
        name="the extra van",
        start=fleet[0].start if fleet else problem.town.places.get("Depot", 0),
        seats=max([rider.seats, 4, *(v.seats for v in fleet)]),
        wheelchairs=max([1, *(v.wheelchairs for v in fleet)]),
        shift_start=min((v.shift_start for v in fleet), default=rider.earliest),
        shift_end=max((v.shift_end for v in fleet), default=rider.arrive_by + 60 * MINUTE),
    )
