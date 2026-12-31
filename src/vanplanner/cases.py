"""Random made-up requests, for the tests and the measurements."""

from __future__ import annotations

import random

from .model import MINUTE, Problem, Rider, Van
from .town import Town, build_town

_TOWN_CACHE: dict[int, Town] = {}


def town_for(seed: int) -> Town:
    if seed not in _TOWN_CACHE:
        _TOWN_CACHE[seed] = build_town(seed)
    return _TOWN_CACHE[seed]


def random_case(
    seed: int,
    riders: int,
    vans: int,
    hours: float = 2.0,
    town_seed: int = 7,
) -> Problem:
    """Riders asking for trips in a morning, and vans to carry them.

    Riders want a pickup within a 10 to 20 minute window, can spare a few minutes
    more than the direct drive, and are sometimes in a group or use a wheelchair.
    The first van always has a wheelchair place.
    """
    rng = random.Random(f"case-{seed}")
    town = town_for(town_seed)
    corners = len(town.coords)
    opening = 7 * 60 * MINUTE

    people = []
    for i in range(riders):
        pickup = rng.randrange(corners)
        dropoff = rng.choice([c for c in range(corners) if town.seconds(pickup, c) >= 3 * MINUTE])
        direct = town.seconds(pickup, dropoff)
        earliest = opening + rng.randrange(0, int(hours * 60), 5) * MINUTE
        latest = earliest + rng.choice((10, 15, 20)) * MINUTE
        party = rng.choices((1, 2, 3), (7, 2, 1))[0]
        people.append(
            Rider(
                id=f"r{i + 1}",
                name=f"Rider {i + 1}",
                pickup=pickup,
                dropoff=dropoff,
                earliest=earliest,
                latest=latest,
                arrive_by=latest + _whole_minutes(direct) + rng.choice((5, 10, 15)) * MINUTE,
                party=party,
                wheelchair=rng.random() < 0.12,
                max_ride=_whole_minutes(direct * 3 // 2) + 5 * MINUTE,
            )
        )

    fleet = [
        Van(
            id=f"v{v + 1}",
            name=f"Van {v + 1}",
            start=town.places["Depot"],
            seats=rng.choice((4, 6)),
            wheelchairs=1 if v == 0 else rng.choice((0, 0, 1)),
            shift_start=opening - 15 * MINUTE,
            shift_end=opening + int(hours * 60 + 60) * MINUTE,
        )
        for v in range(vans)
    ]
    return Problem(town, tuple(people), tuple(fleet))


def _whole_minutes(seconds: int) -> int:
    return (seconds + MINUTE - 1) // MINUTE * MINUTE
