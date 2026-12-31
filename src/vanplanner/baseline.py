"""Two simple dispatch rules to compare against. Riders are taken in the order they asked."""

from __future__ import annotations

from .insertion import Inserter
from .model import Problem
from .schedule import Instance, drive_seconds, earliest_times
from .solution import Solution, solution_of


def first_come(problem: Problem) -> Solution:
    """Each rider goes where they cost least; nobody already booked is moved."""
    inst = Instance(problem)
    inserter = Inserter(inst)
    routes: list[tuple[int, ...]] = [() for _ in problem.vans]
    for r in range(len(problem.riders)):
        options = []
        for v, route in enumerate(routes):
            found = inserter.best(v, route, r)
            if found is not None:
                options.append((found[0], v, found[1]))
        if options:
            _, v, routes[v] = min(options)
    return solution_of(inst, routes)


def append_in_order(problem: Problem) -> Solution:
    """Each rider is added after a van's last booked stop, whichever van adds least driving."""
    inst = Instance(problem)
    routes: list[tuple[int, ...]] = [() for _ in problem.vans]
    for r in range(len(problem.riders)):
        options = []
        for v, route in enumerate(routes):
            trial = (*route, 2 * r, 2 * r + 1)
            if earliest_times(inst, v, trial) is not None:
                added = drive_seconds(inst, v, trial) - drive_seconds(inst, v, route)
                options.append((added, v, trial))
        if options:
            _, v, routes[v] = min(options)
    return solution_of(inst, routes)
