"""What the browser demo calls. Everything goes in and comes out as JSON text."""

from __future__ import annotations

import json
from itertools import pairwise

from .jsonio import Data, plan_from_dict, plan_to_dict, problem_from_dict, problem_to_dict
from .model import Plan, Problem
from .reasons import Explanation, explain
from .schedule import Instance, codes_of, make_plan
from .solver import Settings, solve
from .town import Town, build_town

SETTINGS = Settings(iterations=800, stall=250, time_limit=6.0)


def town(seed: int = 7) -> str:
    """The streets, the river and the named places, for drawing."""
    built = build_town(seed)
    return json.dumps(
        {
            "corners": built.coords,
            "streets": [
                {"a": s.a, "b": s.b, "main": s.main, "oneway": s.oneway} for s in built.streets
            ],
            "river": built.river,
            "places": built.places,
        }
    )


def plan(problem_json: str, previous_json: str = "") -> str:
    """Plan the vans, starting from the previous plan where it still works."""
    problem = problem_from_dict(json.loads(problem_json))
    start = None
    if previous_json:
        start = codes_of(problem, plan_from_dict(problem, json.loads(previous_json)))
    found = solve(problem, SETTINGS, start=start)
    made = make_plan(Instance(problem), found.routes)
    return json.dumps({**_shown(problem, made), "seconds": round(found.seconds, 2)})


def why(problem_json: str, plan_json: str, rider_id: str) -> str:
    """Why the rider is not in the plan, and what would change that."""
    problem = problem_from_dict(json.loads(problem_json))
    current = plan_from_dict(problem, json.loads(plan_json))
    told = explain(problem, codes_of(problem, current), rider_id)
    return json.dumps(_explanation(problem, told))


def _explanation(problem: Problem, told: Explanation) -> Data:
    return {
        "rider": told.rider,
        "headline": told.headline,
        "advice": told.advice,
        "certainty": told.certainty,
        "certainty_text": told.certainty_text,
        "notes": told.notes,
        "vans": [
            {"van": v.van, "rule": v.rule, "text": v.text, "start": v.start, "end": v.end}
            for v in told.vans
        ],
        "suggestions": [
            {
                "text": s.advice,
                "kind": s.change.kind,
                "amount": s.change.amount,
                "van": s.change.van,
                "smallest_proved": s.smallest_proved,
                **_shown(s.change.apply(problem), s.plan),
            }
            for s in told.suggestions
        ],
        "fits": _shown(problem, told.fits) if told.fits else None,
    }


def _shown(problem: Problem, made: Plan) -> Data:
    return {
        "problem": problem_to_dict(problem),
        "plan": plan_to_dict(problem, made),
        "tracks": _tracks(problem, made),
    }


def _tracks(problem: Problem, made: Plan) -> list[Data]:
    """Where each van is over time, and who is on board.

    ``moves`` is a list of (time, corner): the van drives, or waits, in a straight
    line from one entry to the next.
    """
    roads = problem.town
    routes = {route.van: route for route in made.routes}
    tracks = []
    for van in problem.vans:
        route = routes.get(van.id)
        stops = route.stops if route else ()
        moves = [(route.leave if route and stops else van.shift_start, van.start)]
        cargo: list[Data] = []
        aboard: list[str] = []

        for stop in stops:
            rider = problem.rider(stop.rider)
            done = stop.time + problem.boarding.seconds(rider)
            _drive(roads, moves, stop.node)
            moves += [(stop.time, stop.node), (done, stop.node)]
            if stop.kind == "pickup":
                aboard.append(rider.id)
                changed_at = stop.time
            else:
                aboard.remove(rider.id)
                changed_at = done
            cargo.append(
                {
                    "time": changed_at,
                    "aboard": list(aboard),
                    "seats": sum(problem.rider(i).seats for i in aboard),
                    "wheelchairs": sum(problem.rider(i).wheelchairs for i in aboard),
                }
            )
        if stops:
            _drive(roads, moves, van.start)
        tracks.append({"van": van.id, "moves": moves, "cargo": cargo})
    return tracks


def _drive(roads: Town, moves: list[tuple[int, int]], to: int) -> None:
    """Add the corners passed on the way from the last move to ``to``."""
    at_time, at = moves[-1]
    for a, b in pairwise(roads.path(at, to)):
        at_time += roads.seconds(a, b)
        moves.append((at_time, b))
