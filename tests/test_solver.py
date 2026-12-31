import itertools

import pytest
from helpers import problem, rider, van

from vanplanner.baseline import append_in_order, first_come
from vanplanner.cases import random_case
from vanplanner.checker import check_plan
from vanplanner.exact import TooBig, can_serve, solve_exact
from vanplanner.model import Problem
from vanplanner.schedule import Instance, drive_seconds, earliest_times, make_plan
from vanplanner.solver import Settings, Solution, solve

QUICK = Settings(iterations=150, stall=150)


def assert_valid(case: Problem, result: Solution) -> None:
    inst = Instance(case)
    assert check_plan(case, make_plan(inst, result.routes)) == []
    carried = {code >> 1 for route in result.routes for code in route}
    assert carried | set(result.unserved) == set(range(len(case.riders)))
    assert not carried & set(result.unserved)
    assert result.drive == sum(drive_seconds(inst, v, r) for v, r in enumerate(result.routes))


def score(result: Solution) -> tuple[int, int]:
    return (len(result.unserved), result.drive)


def test_serves_everyone_when_that_is_easy() -> None:
    case = problem(
        [rider("a", 1, 3), rider("b", 2, 4, earliest=2000), rider("c", 5, 1, earliest=5000)]
    )
    result = solve(case, QUICK)
    assert result.unserved == ()
    assert_valid(case, result)


def test_random_cases_always_give_valid_plans() -> None:
    for seed in range(25):
        case = random_case(seed, riders=10, vans=2)
        assert_valid(case, solve(case, QUICK))
        assert_valid(case, first_come(case))
        assert_valid(case, append_in_order(case))


def test_the_search_is_never_worse_than_first_come() -> None:
    for seed in range(15):
        case = random_case(seed, riders=14, vans=3)
        assert score(solve(case, QUICK)) <= score(first_come(case))


def test_same_seed_and_iterations_give_the_same_plan() -> None:
    case = random_case(4, riders=12, vans=3)
    assert solve(case, QUICK).routes == solve(case, QUICK).routes


def test_reports_what_stopped_the_search() -> None:
    case = random_case(1, riders=12, vans=2)
    assert solve(case, Settings(iterations=5, stall=100)).stopped_by == "iterations"
    assert solve(case, Settings(iterations=10_000, stall=3)).stopped_by == "no improvement"
    assert solve(case, Settings(time_limit=0.0)).stopped_by == "time limit"


def test_starting_routes_that_no_longer_work_are_dropped() -> None:
    case = problem([rider("a", 1, 3, latest=10)], [van(), van("green", start=1)])
    result = solve(case, QUICK, start=[(0, 1), ()])  # blue starts too far away
    assert result.unserved == ()
    assert result.routes == ((), (0, 1))


def test_stops_as_soon_as_the_goal_is_reached() -> None:
    case = random_case(2, riders=8, vans=3)
    result = solve(case, Settings(iterations=500), goal=frozenset({0}))
    assert result.stopped_by == "goal"
    assert 0 not in result.unserved


def brute_force(case: Problem) -> tuple[int, int]:
    """Every split of riders over vans and every stop order. Only for tiny cases."""
    inst = Instance(case)
    n, vans = len(case.riders), len(case.vans)
    best = (n, 0)
    for split in itertools.product(range(-1, vans), repeat=n):
        drive = 0
        for v in range(vans):
            codes = [c for r in range(n) if split[r] == v for c in (2 * r, 2 * r + 1)]
            orders = [
                drive_seconds(inst, v, order)
                for order in itertools.permutations(codes)
                if all(order.index(c) < order.index(c + 1) for c in codes if c % 2 == 0)
                and earliest_times(inst, v, order) is not None
            ]
            if not orders:
                break
            drive += min(orders)
        else:
            best = min(best, (split.count(-1), drive))
    return best


def test_exact_solver_agrees_with_trying_every_order() -> None:
    for seed in range(20):
        case = random_case(seed, riders=3, vans=2)
        result = solve_exact(case)
        assert_valid(case, result)
        assert score(result) == brute_force(case), seed


def test_the_search_never_beats_the_exact_answer() -> None:
    for seed in range(20):
        case = random_case(seed, riders=6, vans=2)
        exact = solve_exact(case)
        assert_valid(case, exact)
        assert score(solve(case, QUICK)) >= score(exact)


def test_can_serve_agrees_with_the_exhaustive_optimum() -> None:
    answers = {True: 0, False: 0}
    for seed in range(60):
        case = random_case(seed, riders=7, vans=1 + seed % 2)
        everyone = set(range(7))
        routes = can_serve(Instance(case), everyone)
        assert (routes is not None) == (solve_exact(case).unserved == ()), seed
        if routes is not None:
            assert check_plan(case, make_plan(Instance(case), routes)) == []
            assert {c >> 1 for route in routes for c in route} == everyone
        answers[routes is not None] += 1
    assert min(answers.values()) > 5


def test_giving_up_on_checking_every_plan_is_said_out_loud() -> None:
    with pytest.raises(TooBig):
        can_serve(Instance(random_case(1, riders=12, vans=3)), set(range(12)), max_steps=20)
