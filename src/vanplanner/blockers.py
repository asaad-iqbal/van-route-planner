"""Which rule stops each van.

First each van is tried empty: if it could not make the trip even then, the rule
that prevents it is certain. Otherwise one rule at a time is lifted and every place
in the van's route is tried again; the rule whose removal lets the rider in is the
one that binds.
"""

from __future__ import annotations

import copy

from .insertion import Inserter
from .model import DAY, clock
from .question import Question
from .schedule import Instance, earliest_times, timetable
from .verdicts import VanReason
from .wording import listed, minutes, round_up, span_words


def when_empty(inst: Instance, v: int, r: int) -> VanReason | None:
    """Why this van could not take the rider even with nothing else to do."""
    if earliest_times(inst, v, (2 * r, 2 * r + 1)) is not None:
        return None
    problem = inst.problem
    rider, van = problem.riders[r], problem.vans[v]
    direct = inst.travel[rider.pickup][rider.dropoff]
    board = problem.boarding.seconds(rider)
    reach = van.shift_start + inst.travel[van.start][rider.pickup]

    def reason(rule: str, text: str) -> VanReason:
        return VanReason(van.id, rule, text)

    if rider.wheelchairs > van.wheelchairs:
        return reason("no wheelchair place", "no wheelchair place")
    if rider.seats > van.seats:
        return reason("too few seats", f"{van.seats} seats, {rider.seats} needed")
    if direct > rider.max_ride:
        return reason("ride too long", "the direct drive is longer than the accepted ride")
    if rider.earliest + board + direct > rider.arrive_by:
        return reason("deadline", "the deadline is too soon even going straight")
    if reach > rider.latest:
        return reason(
            "cannot reach",
            f"starts at {clock(van.shift_start)}, cannot reach the pickup by {clock(rider.latest)}",
        )
    if max(rider.earliest, reach) + board + direct > rider.arrive_by:
        return reason("cannot arrive", f"cannot arrive by {clock(rider.arrive_by)}")
    return reason("outside shift", f"cannot be back by {clock(van.shift_end)}, when its shift ends")


def _relaxed(inst: Instance, **lists: list[int]) -> Instance:
    other = copy.copy(inst)
    for name, values in lists.items():
        setattr(other, name, values)
    return other


def _with(values: list[int], index: int, value: int) -> list[int]:
    return [value if i == index else old for i, old in enumerate(values)]


def with_bookings(case: Question, v: int) -> VanReason:
    """Which rule binds, given what this van already carries."""
    inst, r, route = case.inst, case.r, case.routes[v]
    rider, van = case.problem.riders[r], case.problem.vans[v]

    def possible(other: Instance) -> bool:
        return Inserter(other).best(v, route, r) is not None

    if rider.wheelchair and possible(_relaxed(inst, chair_cap=_with(inst.chair_cap, v, 99))):
        spans = _full_spans(case, v, inst.chairs, inst.chair_cap[v] - rider.wheelchairs)
        return _taken(van.id, "wheelchair taken", "wheelchair place taken", spans)
    if possible(_relaxed(inst, seat_cap=_with(inst.seat_cap, v, 999))):
        spans = _full_spans(case, v, inst.seats, inst.seat_cap[v] - rider.seats)
        return _taken(van.id, "full", "full", spans)
    if possible(
        _relaxed(
            inst,
            shift_start=_with(inst.shift_start, v, 0),
            shift_end=_with(inst.shift_end, v, 10 * DAY),
        )
    ):
        return VanReason(van.id, "shift over", "would be working outside its shift")

    own = _least_harm(case, v, {r})
    others = _least_harm(case, v, {code >> 1 for code in route})
    if others is not None and (own is None or others[0] <= own[0]):
        harmed = others[1]
        names = tuple(case.problem.riders[i].id for i, _ in harmed)
        text = "would mean " + listed([words for _, words in harmed])
        return VanReason(van.id, "others late", text, riders=names)
    if own is not None:
        return VanReason(van.id, "busy", "busy: " + own[1][0][1])
    return VanReason(van.id, "full and busy", "full and already busy at that time")


Harm = tuple[int, list[tuple[int, str]]]
"""Seconds of broken promises, and a phrase for each rider harmed."""


def _least_harm(case: Question, v: int, forgiven: set[int]) -> Harm | None:
    """Let the riders in ``forgiven`` be let down, and find the insertion that does so least."""
    inst, r, route = case.inst, case.r, case.routes[v]
    if not forgiven:
        return None
    late, max_ride = list(inst.late), list(inst.max_ride)
    for i in forgiven:
        late[2 * i] = late[2 * i + 1] = 10 * DAY
        max_ride[i] = 10 * DAY
    loose = _relaxed(inst, late=late, max_ride=max_ride)
    best: Harm | None = None
    for i in range(len(route) + 1):
        for j in range(i, len(route) + 1):
            trial = (*route[:i], 2 * r, *route[i:j], 2 * r + 1, *route[j:])
            table = timetable(loose, v, trial)
            if table is None:
                continue
            at = dict(zip(trial, table.times, strict=True))
            total, harmed = 0, []
            for k in sorted(forgiven):
                if 2 * k not in at:
                    continue
                person = case.problem.riders[k]
                pick, drop = at[2 * k], at[2 * k + 1]
                too_late = max(0, pick - person.latest)
                arrives = max(0, drop - person.arrive_by)
                longer = max(0, drop - pick - inst.service[2 * k] - person.max_ride)
                if not (too_late or arrives or longer):
                    continue
                total += max(too_late, arrives) + longer
                new = k == r
                if too_late and too_late >= arrives:
                    words = (
                        f"could not pick up before {clock(round_up(pick))}"
                        if new
                        else f"{person.name} is picked up {minutes(too_late)} late"
                    )
                elif arrives:
                    words = (
                        f"could not arrive before {clock(round_up(drop))}"
                        if new
                        else f"{person.name} arrives {minutes(arrives)} late"
                    )
                else:
                    words = (
                        f"the ride would be {minutes(longer)} longer than accepted"
                        if new
                        else f"{person.name} rides {minutes(longer)} longer than accepted"
                    )
                harmed.append((k, words))
            if harmed and (best is None or total < best[0]):
                best = total, harmed
    return best


Spans = list[tuple[int, int]]


def _full_spans(case: Question, v: int, load: list[int], room: int) -> Spans:
    """When the van holds more than ``room``, around the time the new rider wants."""
    route = case.routes[v]
    table = timetable(case.inst, v, route)
    assert table is not None
    spans: Spans = []
    aboard = 0
    since: int | None = None
    for code, t in zip(route, table.times, strict=True):
        aboard += load[code]
        if aboard > room and since is None:
            since = t
        elif aboard <= room and since is not None:
            done = t + case.inst.service[code]
            if spans and since <= spans[-1][1]:
                spans[-1] = (spans[-1][0], done)
            else:
                spans.append((since, done))
            since = None
    rider = case.problem.riders[case.r]
    near = [s for s in spans if s[0] <= rider.arrive_by and s[1] >= rider.earliest]
    return near or spans


def _taken(van: str, rule: str, label: str, spans: Spans) -> VanReason:
    words = " and ".join(span_words(start, end) for start, end in spans) or span_words(None, None)
    start, end = (spans[0][0], spans[-1][1]) if spans else (None, None)
    return VanReason(van, rule, f"{label} {words}", start, end)
