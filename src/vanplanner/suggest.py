"""The smallest changes that would let the rider in, each shown by a plan.

For every kind of change the smallest amount is looked for: an empty van gives a
lower limit, inserting into the booked routes an upper one, and the planner, which
may also rearrange, searches between them. For small problems every plan is then
checked to confirm that nothing smaller works.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .changes import Change, Kind
from .checker import check_plan
from .exact import MAX_RIDERS, TooBig, can_serve
from .insertion import Inserter
from .model import Plan, Problem
from .question import Question, Routes
from .schedule import Instance, earliest_times, make_plan
from .solver import Settings, solve

MAX_MINUTES = 60
QUICK = Settings(iterations=150, stall=60, time_limit=5.0, most_removed=6)
EXACT_STEPS = 60_000
"""Above this many stop orders, "every plan was checked" is not attempted."""


@dataclass(frozen=True)
class Suggestion:
    change: Change
    advice: str
    plan: Plan
    smallest_proved: bool
    """True when it was checked that no smaller amount of this change works."""
    warm: Routes
    """Routes the planner was started from to find ``plan``."""
    weights: tuple[tuple[int, int], ...]
    goal: frozenset[int]

    def replan(self, problem: Problem) -> Plan:
        """Run the planner on the changed problem again."""
        changed = self.change.apply(problem)
        found = solve(changed, QUICK, start=self.warm, weights=dict(self.weights), goal=self.goal)
        return make_plan(Instance(changed), found.routes)


_ORDER: tuple[Kind, ...] = (
    "arrive",
    "ride",
    "later",
    "earlier",
    "shift start",
    "shift end",
    "fewer",
    "extra van",
)


def _first(test: Callable[[int], bool], low: int, high: int) -> int | None:
    """Smallest amount in low..high that passes, given that more never hurts."""
    if low > high or not test(high):
        return None
    while low < high:
        middle = (low + high) // 2
        if test(middle):
            high = middle
        else:
            low = middle + 1
    return low


def _smallest(case: Question, kind: Kind, van: str | None) -> Suggestion | None:
    problem, r = case.problem, case.r
    rider = problem.riders[r]
    top = rider.party - 1 if kind == "fewer" else 1 if kind == "extra van" else MAX_MINUTES
    routes = case.routes if kind != "extra van" else (*case.routes, ())

    def change(amount: int) -> Change:
        return Change(kind, amount, rider.id, van)

    def empty_van_could(amount: int) -> bool:
        inst = Instance(change(amount).apply(problem))
        return any(
            earliest_times(inst, v, (2 * r, 2 * r + 1)) is not None
            for v in range(len(inst.problem.vans))
        )

    def fits_as_booked(amount: int) -> bool:
        inst = Instance(change(amount).apply(problem))
        inserter = Inserter(inst)
        return any(inserter.best(v, route, r) is not None for v, route in enumerate(routes))

    low = _first(empty_van_could, 1, top)
    if low is None:
        return None
    found: dict[int, Routes] = {}

    def planner_can(amount: int) -> bool:
        got = case.search(change(amount).apply(problem), routes, QUICK)
        if got is not None:
            found[amount] = got
        return got is not None

    # Inserting into the booked routes is quick and gives an upper limit; the full
    # planner, which may also rearrange, then looks below it.
    high = _first(fits_as_booked, low, top) or top
    if not planner_can(high):
        return None
    amount = high
    while low < amount:
        middle = (low + amount) // 2
        if planner_can(middle):
            amount = middle
        else:
            low = middle + 1
    warm = routes

    # For small problems, check by trying everything that nothing smaller works.
    proved = False
    if len(case.goal) <= MAX_RIDERS:
        everything: dict[int, Routes] = {}

        def any_plan(smaller: int) -> bool:
            inst = Instance(change(smaller).apply(problem))
            got = can_serve(inst, set(case.goal), case.exact_steps)
            if got is not None:
                everything[smaller] = tuple(got)
            return got is not None

        try:
            if amount > 1 and any_plan(amount - 1):
                better = _first(any_plan, 1, amount - 1)
                assert better is not None
                amount, warm = better, everything[better]
                found[amount] = warm
            proved = True
        except TooBig:
            pass

    changed = change(amount).apply(problem)
    plan = make_plan(Instance(changed), found[amount])
    if check_plan(changed, plan):  # never offer what the checker does not accept
        return None
    advice = f"{case.name} would fit {change(amount).phrase(problem)}."
    return Suggestion(
        change(amount), advice, plan, proved, warm, tuple(case.weights.items()), case.goal
    )


def suggestions_for(case: Question) -> tuple[Suggestion, ...]:
    found: dict[Kind, Suggestion] = {}
    for kind in _ORDER[:-1]:
        vans: list[str | None] = [None]
        if kind.startswith("shift"):
            vans = [v.id for v in case.problem.vans]
        for van in vans:
            suggestion = _smallest(case, kind, van)
            if suggestion is None:
                continue
            if kind not in found or suggestion.change.amount < found[kind].change.amount:
                found[kind] = suggestion
    # Moving the whole pickup later asks more than only allowing a later arrival.
    arrive, later = found.get("arrive"), found.get("later")
    if arrive and later and arrive.change.amount <= later.change.amount:
        del found["later"]
    if not found:
        spare = _smallest(case, "extra van", None)
        if spare is not None:
            found["extra van"] = spare
    return tuple(
        sorted(
            found.values(),
            key=lambda s: (s.change.kind == "fewer", s.change.amount, _ORDER.index(s.change.kind)),
        )
    )
