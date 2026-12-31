"""Checks a finished plan against every rule, without using the planner's code.

This module deliberately does not import the timing or solving modules, and it
finds its own driving times from the streets. A bug in the planner should not be
able to hide itself here.
"""

from __future__ import annotations

import heapq
from functools import cache

from .model import Plan, Problem, Route, clock


def check_plan(problem: Problem, plan: Plan) -> list[str]:
    """Return every broken rule, in plain words. An empty list means the plan is valid."""
    found: list[str] = []
    riders = {r.id: r for r in problem.riders}
    vans = {v.id: v for v in problem.vans}

    roads: dict[int, list[tuple[int, int]]] = {}
    for s in problem.town.streets:
        roads.setdefault(s.a, []).append((s.b, s.seconds))
        if not s.oneway:
            roads.setdefault(s.b, []).append((s.a, s.seconds))

    @cache
    def drive(source: int) -> dict[int, int]:
        best = {source: 0}
        queue = [(0, source)]
        while queue:
            so_far, corner = heapq.heappop(queue)
            if so_far > best[corner]:
                continue
            for nxt, seconds in roads.get(corner, []):
                if nxt not in best or so_far + seconds < best[nxt]:
                    best[nxt] = so_far + seconds
                    heapq.heappush(queue, (so_far + seconds, nxt))
        return best

    carried: list[str] = []
    seen_vans: set[str] = set()
    for route in plan.routes:
        if route.van not in vans:
            found.append(f"unknown van {route.van}")
            continue
        if route.van in seen_vans:
            found.append(f"van {route.van} is listed more than once")
        seen_vans.add(route.van)
        carried += [s.rider for s in route.stops if s.kind == "pickup"]
        found += _check_route(problem, route, drive)

    for rider_id in sorted(set(carried)):
        if carried.count(rider_id) > 1:
            found.append(f"rider {rider_id} is picked up more than once")
    for rider_id in [*carried, *plan.unserved]:
        if rider_id not in riders:
            found.append(f"unknown rider {rider_id}")
    for rider_id in riders:
        if rider_id in carried and rider_id in plan.unserved:
            found.append(f"rider {rider_id} is both served and listed as unserved")
        if rider_id not in carried and rider_id not in plan.unserved:
            found.append(f"rider {rider_id} is neither served nor listed as unserved")
    return found


def _check_route(problem: Problem, route: Route, drive) -> list[str]:  # type: ignore[no-untyped-def]
    van = problem.van(route.van)
    riders = {r.id: r for r in problem.riders}
    found: list[str] = []
    if not route.stops:
        return found
    if route.leave < van.shift_start:
        found.append(f"{van.id} leaves before its shift")
    if route.back > van.shift_end:
        found.append(f"{van.id} is back after its shift")

    corner, free = van.start, route.leave
    on_board: dict[str, int] = {}  # rider -> time boarding was finished
    for stop in route.stops:
        if stop.rider not in riders:
            continue
        rider = riders[stop.rider]
        who = f"{van.id}: {rider.id}"
        if stop.time < free + drive(corner)[stop.node]:
            found.append(f"{who} at {clock(stop.time)} is reached faster than the roads allow")
        boarding = problem.boarding.seconds(rider)
        if stop.kind == "pickup":
            if stop.node != rider.pickup:
                found.append(f"{who} is picked up at the wrong corner")
            if stop.time < rider.earliest:
                found.append(f"{who} is picked up too early")
            if stop.time > rider.latest:
                found.append(f"{who} is picked up too late")
            on_board[rider.id] = stop.time + boarding
            seats = sum(riders[i].seats for i in on_board)
            chairs = sum(riders[i].wheelchairs for i in on_board)
            if seats > van.seats:
                found.append(f"{who}: {seats} seats needed, {van.seats} fitted")
            if chairs > van.wheelchairs:
                found.append(f"{who}: more wheelchairs than wheelchair places")
        else:
            if stop.node != rider.dropoff:
                found.append(f"{who} is dropped off at the wrong corner")
            if rider.id not in on_board:
                found.append(f"{who} is dropped off before pickup")
            else:
                if stop.time - on_board.pop(rider.id) > rider.max_ride:
                    found.append(f"{who} rides longer than accepted")
            if stop.time > rider.arrive_by:
                found.append(f"{who} arrives after {clock(rider.arrive_by)}")
        corner, free = stop.node, stop.time + boarding

    for rider_id in on_board:
        found.append(f"{van.id}: {rider_id} is never dropped off")
    if route.back < free + drive(corner)[van.start]:
        found.append(f"{van.id} is back faster than the roads allow")
    return found
