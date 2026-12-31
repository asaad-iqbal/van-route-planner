"""The question every step of an explanation asks: can this rider join, and nobody leave?"""

from __future__ import annotations

from dataclasses import dataclass

from .model import Problem
from .schedule import Instance
from .solver import Settings, solve

Routes = tuple[tuple[int, ...], ...]


@dataclass(frozen=True)
class Question:
    problem: Problem
    inst: Instance
    routes: Routes
    """The plan as it stands, one tuple of stop codes per van."""
    r: int
    """Position of the rider who was left out."""
    exact_steps: int
    """How many stop orders may be tried to check "every possible plan"; 0 turns it off."""

    @property
    def booked(self) -> frozenset[int]:
        return frozenset(code >> 1 for route in self.routes for code in route)

    @property
    def goal(self) -> frozenset[int]:
        return self.booked | {self.r}

    @property
    def weights(self) -> dict[int, int]:
        # The new rider counts for more than any booked one, so the search keeps plans
        # that have them even while a booked rider is still looking for a new place.
        # Only a plan with everyone in it is ever accepted.
        return {**dict.fromkeys(self.booked, 100), self.r: 1000}

    @property
    def name(self) -> str:
        return self.problem.riders[self.r].name

    def search(self, problem: Problem, warm: Routes, settings: Settings) -> Routes | None:
        """Run the planner on ``problem``; routes only if the goal is in them."""
        found = solve(problem, settings, start=warm, weights=self.weights, goal=self.goal)
        carried = {code >> 1 for route in found.routes for code in route}
        return found.routes if self.goal <= carried else None
