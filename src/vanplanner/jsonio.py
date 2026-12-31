"""Problems and plans as JSON-ready dictionaries. Times are written as "7:45"."""

from __future__ import annotations

from typing import Any

from .cases import town_for
from .model import MINUTE, Boarding, Plan, Problem, Rider, Route, Stop, Van, clock, parse_clock
from .town import Town

Data = dict[str, Any]


def problem_from_dict(data: Data) -> Problem:
    """Read a problem. Raises ValueError saying which part is wrong."""
    try:
        town = town_for(int(data["town"]["seed"]))
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError('"town" needs a whole-number "seed"') from error
    riders = tuple(_rider(town, i, item) for i, item in enumerate(_list(data, "riders")))
    vans = tuple(_van(town, i, item) for i, item in enumerate(_list(data, "vans")))
    boarding = Boarding(**data["boarding"]) if "boarding" in data else Boarding()
    return Problem(town, riders, vans, boarding)


def _list(data: Data, key: str) -> list[Data]:
    value = data.get(key)
    if not isinstance(value, list):
        raise ValueError(f'"{key}" must be a list')
    return value


def _corner(town: Town, value: object) -> int:
    if isinstance(value, int):
        return value
    for name, corner in town.places.items():
        if name.lower() == str(value).lower():
            return corner
    raise ValueError(f"no place called {value!r}")


def _rider(town: Town, index: int, item: Data) -> Rider:
    who = f"rider {item.get('id', index + 1)}"
    try:
        return Rider(
            id=str(item["id"]),
            name=str(item.get("name", item["id"])),
            pickup=_corner(town, item["from"]),
            dropoff=_corner(town, item["to"]),
            earliest=parse_clock(item["earliest"]),
            latest=parse_clock(item["latest"]),
            arrive_by=parse_clock(item["arrive_by"]),
            party=int(item.get("party", 1)),
            wheelchair=bool(item.get("wheelchair", False)),
            max_ride=round(float(item.get("max_ride_min", 30)) * MINUTE),
        )
    except KeyError as error:
        raise ValueError(f"{who}: {error} is missing") from error
    except (TypeError, ValueError, AttributeError) as error:
        raise ValueError(f"{who}: {error}") from error


def _van(town: Town, index: int, item: Data) -> Van:
    who = f"van {item.get('id', index + 1)}"
    try:
        start, end = item["shift"]
        return Van(
            id=str(item["id"]),
            name=str(item.get("name", item["id"])),
            start=_corner(town, item.get("start", "Depot")),
            seats=int(item["seats"]),
            wheelchairs=int(item.get("wheelchair_places", 0)),
            shift_start=parse_clock(start),
            shift_end=parse_clock(end),
        )
    except KeyError as error:
        raise ValueError(f"{who}: {error} is missing") from error
    except (TypeError, ValueError, AttributeError) as error:
        raise ValueError(f"{who}: {error}") from error


def _place(town: Town, corner: int) -> str | int:
    for name, at in town.places.items():
        if at == corner:
            return name
    return corner


def problem_to_dict(problem: Problem) -> Data:
    town = problem.town
    boarding = problem.boarding
    return {
        "town": {"seed": town.seed},
        "boarding": {
            "base": boarding.base,
            "extra_person": boarding.extra_person,
            "wheelchair": boarding.wheelchair,
        },
        "vans": [
            {
                "id": v.id,
                "name": v.name,
                "start": _place(town, v.start),
                "seats": v.seats,
                "wheelchair_places": v.wheelchairs,
                "shift": [clock(v.shift_start), clock(v.shift_end)],
            }
            for v in problem.vans
        ],
        "riders": [
            {
                "id": r.id,
                "name": r.name,
                "from": _place(town, r.pickup),
                "to": _place(town, r.dropoff),
                "earliest": clock(r.earliest),
                "latest": clock(r.latest),
                "arrive_by": clock(r.arrive_by),
                "party": r.party,
                "wheelchair": r.wheelchair,
                "max_ride_min": _minutes(r.max_ride),
            }
            for r in problem.riders
        ],
    }


def _minutes(seconds: int) -> int | float:
    return seconds // MINUTE if seconds % MINUTE == 0 else seconds / MINUTE


def plan_to_dict(problem: Problem, plan: Plan) -> Data:
    return {
        "routes": [
            {
                "van": route.van,
                "leave": clock(route.leave),
                "back": clock(route.back),
                "stops": [
                    {
                        "rider": s.rider,
                        "kind": s.kind,
                        "at": _place(problem.town, s.node),
                        "time": clock(s.time),
                    }
                    for s in route.stops
                ],
            }
            for route in plan.routes
        ],
        "unserved": list(plan.unserved),
    }


def plan_from_dict(problem: Problem, data: Data) -> Plan:
    try:
        routes = tuple(
            Route(
                van=route["van"],
                leave=parse_clock(route["leave"]),
                back=parse_clock(route["back"]),
                stops=tuple(
                    Stop(
                        rider=s["rider"],
                        kind=s["kind"],
                        node=_corner(problem.town, s["at"]),
                        time=parse_clock(s["time"]),
                    )
                    for s in route["stops"]
                ),
            )
            for route in data["routes"]
        )
        return Plan(routes, tuple(data["unserved"]))
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError(f"not a plan: {error}") from error
