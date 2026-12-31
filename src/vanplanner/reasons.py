"""Why a rider could not be served, and the smallest change that would help.

Start reading here. ``explain`` asks four things, in order:

1. Does the rider fit after all, if the planner looks again?
2. Is it certain that they cannot? Either no van could make the trip even when
   empty, or every possible plan is tried (small problems only). Failing both, the
   search merely found no way, and the answer says so.
3. Which rule stops each van (``blockers.py``), put into one sentence (``wording.py``).
4. What small change would help, shown by a plan (``suggest.py``).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from .blockers import when_empty, with_bookings
from .exact import MAX_RIDERS, TooBig, can_serve
from .insertion import Inserter
from .model import Plan, Problem
from .question import Question, Routes
from .schedule import Instance, make_plan
from .solver import Settings
from .suggest import EXACT_STEPS, Suggestion, suggestions_for
from .verdicts import VanReason
from .wording import cause

__all__ = ["Certainty", "Explanation", "Suggestion", "VanReason", "explain"]

Certainty = Literal["proved", "all plans checked", "not found"]
LOOK_AGAIN = Settings(iterations=600, stall=200, time_limit=10.0, most_removed=8)


@dataclass(frozen=True)
class Explanation:
    rider: str
    headline: str
    advice: str
    certainty: Certainty
    certainty_text: str
    vans: tuple[VanReason, ...] = ()
    notes: tuple[str, ...] = ()
    suggestions: tuple[Suggestion, ...] = ()
    fits: Plan | None = None
    """A plan that does serve the rider, when the given routes had missed one."""


def explain(
    problem: Problem,
    routes: Sequence[Sequence[int]],
    rider_id: str,
    exact_steps: int = EXACT_STEPS,
) -> Explanation:
    """Say why the rider is in none of ``routes`` and what would change that."""
    r = next(i for i, rider in enumerate(problem.riders) if rider.id == rider_id)
    fixed: Routes = tuple(tuple(route) for route in routes)
    case = Question(problem, Instance(problem), fixed, r, exact_steps)
    if r in case.booked:
        raise ValueError(f"{case.name} is already served")

    again = case.search(problem, case.routes, LOOK_AGAIN)
    if again is not None:
        return _fits(case, again)

    alone = [when_empty(case.inst, v, r) for v in range(len(problem.vans))]
    certainty: Certainty = "proved"
    if not all(alone):
        certainty = "not found"
        if len(case.goal) <= MAX_RIDERS:
            try:
                everything = can_serve(case.inst, set(case.goal), exact_steps)
            except TooBig:
                pass
            else:
                if everything is not None:
                    return _fits(case, tuple(everything))
                certainty = "all plans checked"

    vans = tuple(reason or with_bookings(case, v) for v, reason in enumerate(alone))
    suggestions = suggestions_for(case)
    name = case.name
    if suggestions:
        advice = suggestions[0].advice
    else:
        advice = f"No single change of up to an hour was found that gets {name} a ride."
    text = {
        "proved": "Certain: no van could make this trip even with nothing else to do.",
        "all plans checked": (
            f"Certain: every possible plan was checked. None serves {name} "
            "and everyone already booked."
        ),
        "not found": (
            "Not certain: the search found no way. It does not try every plan, "
            "so this is not a proof."
        ),
    }[certainty]
    return Explanation(
        rider=rider_id,
        headline=f"{name} does not fit: {cause(case, vans, [a is not None for a in alone])}.",
        advice=advice,
        certainty=certainty,
        certainty_text=text,
        vans=vans,
        notes=_either_or(case),
        suggestions=suggestions,
    )


def _fits(case: Question, routes: Routes) -> Explanation:
    return Explanation(
        rider=case.problem.riders[case.r].id,
        headline=f"{case.name} fits after all: the planner found a place.",
        advice="",
        certainty="proved",
        certainty_text="Certain: the plan passes the independent checker.",
        fits=make_plan(case.inst, routes),
    )


def _either_or(case: Question) -> tuple[str, ...]:
    """Booked riders whose place the new rider could have, but not as well as them."""
    inserter = Inserter(case.inst)
    swaps = []
    for k in sorted(case.booked):
        without = [tuple(c for c in route if c >> 1 != k) for route in case.routes]
        for v, route in enumerate(without):
            found = inserter.best(v, route, case.r)
            if found is None:
                continue
            after = [*without[:v], found[1], *without[v + 1 :]]
            if all(inserter.best(w, other, k) is None for w, other in enumerate(after)):
                swaps.append(case.problem.riders[k].name)
                break
    if not swaps:
        return ()
    others = " or for ".join(swaps[:3])
    return (f"There is room for {case.name} or for {others}, not both.",)


# -- what would help -----------------------------------------------------------
