"""Small hand-made towns and riders for tests."""

from __future__ import annotations

from vanplanner.model import Boarding, Problem, Rider, Van
from vanplanner.town import Street, Town

INSTANT = Boarding(base=0, extra_person=0, wheelchair=0)


def line_town(corners: int = 6, block_s: int = 60) -> Town:
    """Corners in a row, one two-way street between neighbours."""
    coords = tuple((i * 100, 0) for i in range(corners))
    streets = tuple(Street(i, i + 1, block_s, False, False) for i in range(corners - 1))
    return Town(0, coords, streets, {}, ())


def rider(rider_id: str, pickup: int, dropoff: int, **changes: object) -> Rider:
    values: dict[str, object] = {
        "id": rider_id,
        "name": rider_id.title(),
        "pickup": pickup,
        "dropoff": dropoff,
        "earliest": 0,
        "latest": 10_000,
        "arrive_by": 20_000,
        "max_ride": 10_000,
    }
    values.update(changes)
    return Rider(**values)  # type: ignore[arg-type]


def van(van_id: str = "blue", **changes: object) -> Van:
    values: dict[str, object] = {
        "id": van_id,
        "name": van_id.title(),
        "start": 0,
        "seats": 4,
        "wheelchairs": 1,
        "shift_start": 0,
        "shift_end": 30_000,
    }
    values.update(changes)
    return Van(**values)  # type: ignore[arg-type]


def problem(
    riders: list[Rider],
    vans: list[Van] | None = None,
    town: Town | None = None,
    boarding: Boarding = INSTANT,
) -> Problem:
    return Problem(town or line_town(), tuple(riders), tuple(vans or [van()]), boarding)
