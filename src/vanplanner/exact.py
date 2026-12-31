"""Answers that come from looking at every possibility, for small problems.

Two questions are answered this way. ``solve_exact``: what is the best plan? Every
stop order of every van is tried, then the vans' sets of riders are combined.
``can_serve``: is there any plan at all that carries these riders? Riders are
shared out over the vans with backtracking, which is much quicker because one
working order per van is enough.

The work grows very fast with the number of riders, so both give up, and say so,
when a problem is too large.
"""

from __future__ import annotations

from collections.abc import Sequence

from .model import Problem
from .schedule import Instance, drive_seconds, earliest_times
from .solution import Solution, solution_of

MAX_RIDERS = 12
MAX_STEPS = 600_000


class TooBig(Exception):
    """The problem is too large to check every possible plan."""


def solve_exact(problem: Problem) -> Solution:
    """Most riders served, then least driving. Proven, not estimated."""
    inst = Instance(problem)
    return solution_of(inst, best_plan(inst, van_tables(inst)))


Table = dict[int, tuple[int, tuple[int, ...]]]
"""Set of riders (as bits) -> least driving and a route that achieves it."""


def van_tables(
    inst: Instance, riders: Sequence[int] | None = None, max_steps: int = MAX_STEPS
) -> list[Table]:
    chosen = range(len(inst.problem.riders)) if riders is None else riders
    if len(chosen) > MAX_RIDERS:
        raise TooBig(f"{len(chosen)} riders; checking every plan is limited to {MAX_RIDERS}")
    steps = 0

    def table(v: int) -> Table:
        best: Table = {0: (0, ())}

        def extend(route: tuple[int, ...], aboard: int, started: int) -> None:
            nonlocal steps
            steps += 1
            if steps > max_steps:
                raise TooBig("too many stop orders to try them all")
            if route and not aboard:
                drive = drive_seconds(inst, v, route)
                if started not in best or drive < best[started][0]:
                    best[started] = (drive, route)
            drops = []
            for r in chosen:
                if aboard >> r & 1:
                    longer = (*route, 2 * r + 1)
                    # If dropping off now does not work, it never will later.
                    if earliest_times(inst, v, longer) is None:
                        return
                    drops.append((r, longer))
            for r, longer in drops:
                extend(longer, aboard & ~(1 << r), started)
            for r in chosen:
                if not started >> r & 1:
                    longer = (*route, 2 * r)
                    if earliest_times(inst, v, longer) is not None:
                        extend(longer, aboard | 1 << r, started | 1 << r)

        extend((), 0, 0)
        return best

    return [table(v) for v in range(len(inst.problem.vans))]


def best_plan(inst: Instance, tables: list[Table]) -> list[tuple[int, ...]]:
    """Routes serving the most riders, then driving least."""
    combined: dict[int, tuple[int, list[tuple[int, ...]]]] = {0: (0, [])}
    for table in tables:
        merged: dict[int, tuple[int, list[tuple[int, ...]]]] = {}
        for done, (drive, routes) in combined.items():
            for more, (extra, route) in table.items():
                if done & more:
                    continue
                key, total = done | more, drive + extra
                if key not in merged or total < merged[key][0]:
                    merged[key] = (total, [*routes, route])
        combined = merged
    winner = min(combined, key=lambda key: (-key.bit_count(), combined[key][0], key))
    return combined[winner][1]


def can_serve(
    inst: Instance, required: set[int], max_steps: int = MAX_STEPS
) -> list[tuple[int, ...]] | None:
    """Routes that carry every rider in ``required``, or None if no such plan exists.

    None is a proof. Raises ``TooBig`` when the search had to give up instead.
    """
    if len(required) > MAX_RIDERS:
        raise TooBig(f"{len(required)} riders; checking every plan is limited to {MAX_RIDERS}")
    vans = range(len(inst.problem.vans))
    steps = 0
    known: dict[tuple[int, frozenset[int]], tuple[int, ...] | None] = {}

    def order(v: int, riders: frozenset[int]) -> tuple[int, ...] | None:
        """A stop order with which van v carries all of these, if there is one."""
        if (v, riders) not in known:
            known[v, riders] = extend(v, (), frozenset(), riders)
        return known[v, riders]

    def extend(
        v: int, route: tuple[int, ...], aboard: frozenset[int], waiting: frozenset[int]
    ) -> tuple[int, ...] | None:
        nonlocal steps
        steps += 1
        if steps > max_steps:
            raise TooBig("too many stop orders to try them all")
        if not aboard and not waiting:
            return route
        times = earliest_times(inst, v, route)
        assert times is not None
        at = inst.node[route[-1]] if route else inst.start[v]
        free = times[-1] + inst.service[route[-1]] if route else inst.shift_start[v]
        # Stops added later never happen sooner: if a waiting rider can no longer
        # be reached in time, nothing that starts this way can work.
        for r in waiting:
            if free + inst.travel[at][inst.node[2 * r]] > inst.late[2 * r]:
                return None
        drops = []
        for r in aboard:
            longer = (*route, 2 * r + 1)
            if earliest_times(inst, v, longer) is None:
                return None  # likewise, a drop-off that fails now fails later
            drops.append((r, longer))
        nexts = [(longer, aboard - {r}, waiting) for r, longer in drops]
        for r in waiting:
            longer = (*route, 2 * r)
            if earliest_times(inst, v, longer) is not None:
                nexts.append((longer, aboard | {r}, waiting - {r}))
        nexts.sort(key=lambda item: (inst.late[item[0][-1]], item[0][-1]))
        for longer, now_aboard, still_waiting in nexts:
            found = extend(v, longer, now_aboard, still_waiting)
            if found is not None:
                return found
        return None

    fits = {r: [v for v in vans if order(v, frozenset({r})) is not None] for r in required}
    hardest_first = sorted(required, key=lambda r: (len(fits[r]), inst.late[2 * r], r))
    shares: list[frozenset[int]] = [frozenset() for _ in vans]

    def assign(i: int) -> bool:
        if i == len(hardest_first):
            return True
        r = hardest_first[i]
        tried: set[tuple[object, ...]] = set()
        for v in fits[r]:
            # Two vans that are alike and carry the same riders need only one try.
            alike = (
                inst.start[v],
                inst.seat_cap[v],
                inst.chair_cap[v],
                inst.shift_start[v],
                inst.shift_end[v],
                shares[v],
            )
            if alike in tried:
                continue
            tried.add(alike)
            if order(v, shares[v] | {r}) is None:
                continue
            shares[v] = shares[v] | {r}
            if assign(i + 1):
                return True
            shares[v] = shares[v] - {r}
        return False

    if not assign(0):
        return None
    routes = []
    for v in vans:
        found = order(v, shares[v])
        assert found is not None
        routes.append(found)
    return routes
