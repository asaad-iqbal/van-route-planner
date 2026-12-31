"""Timing one van's stop order, exactly.

A route is a tuple of stop codes: ``2 * i`` picks rider ``i`` up and ``2 * i + 1``
drops the same rider off. All timing rules have the form "this stop is at least so
long after that one" or "no later than", so there is an earliest possible time for
every stop, and the order works exactly when those earliest times break no limit.
Cordeau and Laporte (2003) give an eight-step test for this in the dial-a-ride
problem. Here it is done in another way that is also exact: start every stop at the
earliest possible time and push times later until no ride is too long.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .model import Plan, Problem, Route, Stop


class Instance:
    """A problem laid out in flat lists, so that timing a route is quick."""

    def __init__(self, problem: Problem) -> None:
        self.problem = problem
        self.travel = problem.town.matrix
        self.node: list[int] = []
        self.service: list[int] = []
        self.early: list[int] = []
        self.late: list[int] = []
        self.seats: list[int] = []
        self.chairs: list[int] = []
        for rider in problem.riders:
            board = problem.boarding.seconds(rider)
            self.node += [rider.pickup, rider.dropoff]
            self.service += [board, board]
            self.early += [rider.earliest, rider.earliest]
            self.late += [rider.latest, rider.arrive_by]
            self.seats += [rider.seats, -rider.seats]
            self.chairs += [rider.wheelchairs, -rider.wheelchairs]
        self.max_ride = [rider.max_ride for rider in problem.riders]
        self.start = [van.start for van in problem.vans]
        self.seat_cap = [van.seats for van in problem.vans]
        self.chair_cap = [van.wheelchairs for van in problem.vans]
        self.shift_start = [van.shift_start for van in problem.vans]
        self.shift_end = [van.shift_end for van in problem.vans]


def earliest_times(inst: Instance, v: int, seq: Sequence[int]) -> list[int] | None:
    """The earliest time for every stop of van ``v``, or None when the order cannot work.

    A route may still hold riders who are on board at the end; only the rules that
    apply to the stops listed are checked.
    """
    node, service, late, travel = inst.node, inst.service, inst.late, inst.travel
    seats = chairs = 0
    at = inst.start[v]
    free = inst.shift_start[v]
    times: list[int] = []
    unhurried: list[int] = []  # time along the route if the van never waited
    clock = 0
    picked: dict[int, int] = {}
    pairs: list[tuple[int, int]] = []
    for i, code in enumerate(seq):
        seats += inst.seats[code]
        chairs += inst.chairs[code]
        if seats > inst.seat_cap[v] or chairs > inst.chair_cap[v]:
            return None
        here = node[code]
        leg = travel[at][here]
        t = free + leg
        if t < inst.early[code]:
            t = inst.early[code]
        if t > late[code]:
            return None
        clock += leg
        if code & 1:
            j = picked[code >> 1]
            if clock - unhurried[j] - service[seq[j]] > inst.max_ride[code >> 1]:
                return None  # too long a ride even without any waiting
            pairs.append((j, i))
        else:
            picked[code >> 1] = i
        unhurried.append(clock)
        clock += service[code]
        times.append(t)
        at = here
        free = t + service[code]

    # A ride that is too long only because the van waits can be fixed by picking
    # up later, which may push the following stops later too.
    changed = True
    while changed:
        changed = False
        for i, j in pairs:
            need = times[j] - inst.max_ride[seq[i] >> 1] - service[seq[i]]
            if times[i] >= need:
                continue
            if need > late[seq[i]]:
                return None
            times[i] = need
            changed = True
            for k in range(i + 1, len(seq)):
                before = seq[k - 1]
                t = times[k - 1] + service[before] + travel[node[before]][node[seq[k]]]
                if t <= times[k]:
                    break
                if t > late[seq[k]]:
                    return None
                times[k] = t

    if seq and times[-1] + service[seq[-1]] + travel[at][inst.start[v]] > inst.shift_end[v]:
        return None
    return times


def drive_seconds(inst: Instance, v: int, seq: Sequence[int]) -> int:
    """Driving time of a route, from the van's start place and back to it."""
    if not seq:
        return 0
    travel, node = inst.travel, inst.node
    at = start = inst.start[v]
    total = 0
    for code in seq:
        total += travel[at][node[code]]
        at = node[code]
    return total + travel[at][start]


@dataclass(frozen=True)
class Timetable:
    leave: int
    times: list[int]
    back: int


def timetable(inst: Instance, v: int, seq: Sequence[int]) -> Timetable | None:
    """Times to print: each pickup is as late as the following stop allows."""
    times = earliest_times(inst, v, seq)
    if times is None:
        return None
    if not seq:
        return Timetable(inst.shift_start[v], times, inst.shift_start[v])
    node, service, travel = inst.node, inst.service, inst.travel
    for k in range(len(seq) - 2, -1, -1):
        code = seq[k]
        if code & 1:
            continue
        latest = times[k + 1] - service[code] - travel[node[code]][node[seq[k + 1]]]
        times[k] = max(times[k], min(latest, inst.late[code]))
    leave = times[0] - travel[inst.start[v]][node[seq[0]]]
    back = times[-1] + service[seq[-1]] + travel[node[seq[-1]]][inst.start[v]]
    return Timetable(leave, times, back)


def make_plan(inst: Instance, routes: Sequence[Sequence[int]]) -> Plan:
    """Turn stop orders (one per van) into a plan with times."""
    problem = inst.problem
    built: list[Route] = []
    served: set[int] = set()
    for v, seq in enumerate(routes):
        table = timetable(inst, v, seq)
        if table is None:
            raise ValueError(f"route of van {problem.vans[v].id} cannot be timed")
        stops = []
        for code, t in zip(seq, table.times, strict=True):
            rider = problem.riders[code >> 1]
            served.add(code >> 1)
            kind = "dropoff" if code & 1 else "pickup"
            stops.append(Stop(rider.id, kind, inst.node[code], t))  # type: ignore[arg-type]
        built.append(Route(problem.vans[v].id, table.leave, table.back, tuple(stops)))
    unserved = tuple(r.id for i, r in enumerate(problem.riders) if i not in served)
    return Plan(tuple(built), unserved)


def codes_of(problem: Problem, plan: Plan) -> list[tuple[int, ...]]:
    """The stop codes of a plan, one tuple per van of ``problem``.

    Riders and vans the problem no longer has are left out, so that an earlier plan
    can be used as a starting point after the problem changed.
    """
    index = {rider.id: i for i, rider in enumerate(problem.riders)}
    by_van = {route.van: route for route in plan.routes}
    routes = []
    for van in problem.vans:
        stops = by_van[van.id].stops if van.id in by_van else ()
        codes = [2 * index[s.rider] + (s.kind == "dropoff") for s in stops if s.rider in index]
        routes.append(tuple(c for c in codes if c ^ 1 in codes))
    return routes
