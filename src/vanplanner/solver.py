"""Adaptive large neighbourhood search for the dial-a-ride problem.

Follows S. Ropke and D. Pisinger, "An adaptive large neighborhood search heuristic
for the pickup and delivery problem with time windows", Transportation Science
40(4), 2006: take some riders out, put them back with greedy or regret insertion,
accept the result by simulated annealing, and favour the operators that have been
paying off. Riders who fit nowhere wait in a request bank and are tried again in
every step. Removal by relatedness follows P. Shaw (1998). Ride time limits are
handled by the timing check in ``schedule.py``.

The goal is, in order: serve as many riders as possible, then drive as little as
possible. This is a heuristic. It does not prove that its answer is the best one.
"""

from __future__ import annotations

import math
import random
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from .baseline import first_come
from .insertion import Inserter, Option, Route
from .model import Problem
from .schedule import Instance, drive_seconds, earliest_times
from .solution import Solution, solution_of

__all__ = ["Settings", "Solution", "solve"]

UNSERVED = 10**7  # cost of one rider left out, far above any amount of driving
NO_ROUTE = 10**6  # stands for "no place in this van" when working out regret
SEGMENT = 50
REACTION = 0.1
SCORE_BEST, SCORE_BETTER, SCORE_ACCEPTED = 33.0, 9.0, 13.0  # as in the paper
WORSE_AT_START = 0.05  # a plan this much worse is accepted half the time at first
COOLED_TO = 0.002


@dataclass(frozen=True)
class Settings:
    seed: int = 1
    iterations: int = 1500
    stall: int = 400
    """Stop after this many iterations without a better plan."""
    time_limit: float = 20.0
    """Seconds. Only when this is reached can two runs with the same seed differ."""
    most_removed: int = 30
    """The most riders taken out in one step. Fewer makes each step much quicker."""


def solve(
    problem: Problem,
    settings: Settings | None = None,
    start: Sequence[Sequence[int]] | None = None,
    weights: Mapping[int, int] | None = None,
    goal: frozenset[int] | None = None,
) -> Solution:
    """Plan the vans.

    ``start`` gives routes to begin from. ``weights`` makes some riders (by position)
    count for more than one when deciding whom to leave out. With ``goal``, the
    search stops as soon as all of those riders are served.
    """
    settings = settings or Settings()
    began = time.perf_counter()
    search = _Search(Instance(problem), random.Random(settings.seed), weights or {})
    best = search.initial(start)

    def finish(iterations: int, why: str) -> Solution:
        return solution_of(search.inst, best, iterations, why, time.perf_counter() - began)

    if goal is not None and search.serves(best, goal):
        return finish(0, "goal")
    if not problem.riders or not problem.vans:
        return finish(0, "nothing to plan")

    current = list(best)
    best_cost = current_cost = search.cost(best)
    drive = max(best_cost % UNSERVED, 600)
    hot = WORSE_AT_START * drive / math.log(2)
    cooling = COOLED_TO ** (1 / max(settings.iterations, 1))
    temperature = hot
    destroy = _Roulette(
        [search.remove_random, search.remove_worst, search.remove_related, search.remove_van]
    )
    repair = _Roulette([1, 2, 3])  # regret-k; 1 is plain greedy
    noisy = _Roulette([False, True])
    last_gain = 0

    for it in range(1, settings.iterations + 1):
        if time.perf_counter() - began >= settings.time_limit:
            return finish(it - 1, "time limit")
        served = [code >> 1 for route in current for code in route if not code & 1]
        limit = max(4, min(settings.most_removed, round(0.4 * len(problem.riders))))
        count = min(len(served), search.rng.randint(1, limit))
        trial = list(current)
        remove, k, noise = destroy.pick(search.rng), repair.pick(search.rng), noisy.pick(search.rng)
        remove(trial, served, count)
        search.insert_all(trial, k, noise)
        cost = search.cost(trial)

        score = 0.0
        if cost < best_cost:
            best, best_cost, last_gain = list(trial), cost, it
            score = SCORE_BEST
            current, current_cost = trial, cost
        elif cost < current_cost:
            score = SCORE_BETTER
            current, current_cost = trial, cost
        elif search.rng.random() < math.exp(-(cost - current_cost) / temperature):
            score = SCORE_ACCEPTED if cost > current_cost else 0.0
            current, current_cost = trial, cost
        for wheel in (destroy, repair, noisy):
            wheel.reward(score)
        if it % SEGMENT == 0:
            for wheel in (destroy, repair, noisy):
                wheel.learn()
        temperature *= cooling

        if goal is not None and search.serves(best, goal):
            return finish(it, "goal")
        if it - last_gain >= settings.stall:
            return finish(it, "no improvement")
    return finish(settings.iterations, "iterations")


class _Roulette[T]:
    """Picks operators in proportion to how well they have done lately."""

    def __init__(self, choices: list[T]) -> None:
        self.choices = choices
        self.weights = [1.0] * len(choices)
        self.scores = [0.0] * len(choices)
        self.uses = [0] * len(choices)
        self.last = 0

    def pick(self, rng: random.Random) -> T:
        self.last = rng.choices(range(len(self.choices)), self.weights)[0]
        return self.choices[self.last]

    def reward(self, score: float) -> None:
        self.scores[self.last] += score
        self.uses[self.last] += 1

    def learn(self) -> None:
        for i, used in enumerate(self.uses):
            if used:
                learned = self.scores[i] / used
                self.weights[i] = max(0.05, (1 - REACTION) * self.weights[i] + REACTION * learned)
            self.scores[i], self.uses[i] = 0.0, 0


class _Search:
    def __init__(self, inst: Instance, rng: random.Random, weights: Mapping[int, int]) -> None:
        self.inst = inst
        self.rng = rng
        self.weights = weights
        self.inserter = Inserter(inst)
        longest = max((max(row) for row in inst.travel), default=0)
        self.noise = 0.025 * longest

    def initial(self, start: Sequence[Sequence[int]] | None) -> list[Route]:
        vans = len(self.inst.problem.vans)
        routes: list[Route] = [() for _ in range(vans)]
        if start is not None:
            for v, route in enumerate(start[:vans]):
                if earliest_times(self.inst, v, route) is not None:
                    routes[v] = tuple(route)
        self.insert_all(routes, 2, False)
        if start is None:
            simple = list(first_come(self.inst.problem).routes)
            if self.cost(simple) < self.cost(routes):
                return simple
        return routes

    def serves(self, routes: list[Route], riders: frozenset[int]) -> bool:
        return riders <= {code >> 1 for route in routes for code in route}

    def cost(self, routes: list[Route]) -> int:
        carried = {code >> 1 for route in routes for code in route}
        left_out = sum(
            self.weights.get(r, 1) for r in range(len(self.inst.problem.riders)) if r not in carried
        )
        return left_out * UNSERVED + sum(
            drive_seconds(self.inst, v, route) for v, route in enumerate(routes)
        )

    def insert_all(self, routes: list[Route], k: int, noise: bool) -> None:
        """Put every rider who is not in a route into one, most urgent first."""
        carried = {code >> 1 for route in routes for code in route}
        bank = [r for r in range(len(self.inst.problem.riders)) if r not in carried]
        while bank:
            chosen: tuple[tuple[float, float, float], int, int, Route] | None = None
            for r in list(bank):
                options: list[tuple[float, int, Option]] = []
                for v, route in enumerate(routes):
                    found = self.inserter.best(v, route, r)
                    if found is None:
                        continue
                    shaken = float(found[0])
                    if noise:
                        shaken += self.rng.uniform(-self.noise, self.noise)
                    options.append((shaken, v, found))
                if not options:
                    bank.remove(r)  # routes only fill up, so this will not change
                    continue
                options.sort()
                cheapest = options[0][0]
                regret = sum(
                    (options[i][0] if i < len(options) else NO_ROUTE) - cheapest
                    for i in range(1, k)
                )
                rank = (self.weights.get(r, 1), regret, -cheapest)
                if chosen is None or rank > chosen[0]:
                    chosen = (rank, r, options[0][1], options[0][2][1])
            if chosen is None:
                return
            _, r, v, route = chosen
            routes[v] = route
            bank.remove(r)

    # -- removal ---------------------------------------------------------------

    def _without(self, routes: list[Route], riders: set[int]) -> None:
        for v, route in enumerate(routes):
            kept = tuple(c for c in route if c >> 1 not in riders)
            if len(kept) != len(route):
                routes[v] = kept

    def _skewed(self, ranked: list[int], power: float) -> int:
        """Take one from the front of a ranked list more often than from the back."""
        return ranked.pop(int(self.rng.random() ** power * len(ranked)))

    def remove_random(self, routes: list[Route], served: list[int], count: int) -> None:
        self._without(routes, set(self.rng.sample(served, count)))

    def remove_worst(self, routes: list[Route], served: list[int], count: int) -> None:
        saving: dict[int, int] = {}
        for v, route in enumerate(routes):
            whole = drive_seconds(self.inst, v, route)
            for code in route:
                if not code & 1:
                    rest = [c for c in route if c >> 1 != code >> 1]
                    saving[code >> 1] = whole - drive_seconds(self.inst, v, rest)
        ranked = sorted(served, key=lambda r: (-saving[r], r))
        self._without(routes, {self._skewed(ranked, 3) for _ in range(count)})

    def remove_related(self, routes: list[Route], served: list[int], count: int) -> None:
        if not served:
            return
        inst = self.inst
        left = list(served)
        taken = [left.pop(self.rng.randrange(len(left)))]
        while left and len(taken) < count:
            a = self.rng.choice(taken)

            def distance(b: int, a: int = a) -> tuple[int, int]:
                apart = inst.travel[inst.node[2 * a]][inst.node[2 * b]]
                apart += inst.travel[inst.node[2 * a + 1]][inst.node[2 * b + 1]]
                return apart + abs(inst.early[2 * a] - inst.early[2 * b]) // 4, b

            left.sort(key=distance)
            taken.append(self._skewed(left, 6))
        self._without(routes, set(taken))

    def remove_van(self, routes: list[Route], served: list[int], count: int) -> None:
        busy = [v for v, route in enumerate(routes) if route]
        if busy:
            routes[self.rng.choice(busy)] = ()
