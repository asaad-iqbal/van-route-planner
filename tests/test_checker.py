from dataclasses import replace

from helpers import problem, rider, van

from vanplanner.checker import check_plan
from vanplanner.model import Plan, Route, Stop

PROBLEM = problem(
    [
        rider("ada", 1, 3, earliest=100, latest=400, arrive_by=600, max_ride=300),
        rider("ben", 2, 4, party=3, latest=900),
        rider("cy", 3, 5),
    ],
    [van(seats=4, shift_end=2000)],
)

GOOD = Plan(
    routes=(
        Route(
            van="blue",
            leave=40,
            back=600,
            stops=(
                Stop("ada", "pickup", 1, 100),
                Stop("ben", "pickup", 2, 160),
                Stop("ada", "dropoff", 3, 220),
                Stop("ben", "dropoff", 4, 280),
            ),
        ),
    ),
    unserved=("cy",),
)


def moved(index: int, **changes: object) -> Plan:
    route = GOOD.routes[0]
    stops = list(route.stops)
    stops[index] = replace(stops[index], **changes)  # type: ignore[arg-type]
    return replace(GOOD, routes=(replace(route, stops=tuple(stops)),))


def rerouted(**changes: object) -> Plan:
    return replace(GOOD, routes=(replace(GOOD.routes[0], **changes),))  # type: ignore[arg-type]


def problems(plan: Plan) -> str:
    return " | ".join(check_plan(PROBLEM, plan))


def test_a_correct_plan_passes() -> None:
    assert check_plan(PROBLEM, GOOD) == []


def test_too_fast_between_two_stops() -> None:
    assert "faster than the roads" in problems(moved(1, time=150))


def test_leaving_before_the_shift_or_too_late_for_the_first_stop() -> None:
    assert "before its shift" in problems(rerouted(leave=-1))
    assert "faster than the roads" in problems(rerouted(leave=50))


def test_back_after_the_shift() -> None:
    assert "after its shift" in problems(rerouted(back=2001))
    assert "faster than the roads" in problems(rerouted(back=500))


def test_pickup_outside_the_window() -> None:
    assert "too early" in problems(moved(0, time=99))
    assert "too late" in problems(moved(0, time=401))


def test_arrival_after_the_deadline() -> None:
    assert "arrives after" in problems(moved(2, time=601))


def test_ride_longer_than_accepted() -> None:
    assert "rides longer" in problems(moved(2, time=401))


def test_wrong_corner() -> None:
    assert "wrong corner" in problems(moved(0, node=2))


def test_too_many_on_board() -> None:
    crowded = replace(PROBLEM, vans=(van(seats=3, shift_end=2000),))
    assert "seats" in " ".join(check_plan(crowded, GOOD))
    chairs = replace(
        PROBLEM,
        riders=(replace(PROBLEM.riders[0], wheelchair=True), *PROBLEM.riders[1:]),
        vans=(van(wheelchairs=0, shift_end=2000),),
    )
    assert "wheelchair" in " ".join(check_plan(chairs, GOOD))


def test_drop_off_before_pickup_and_missing_drop_off() -> None:
    route = GOOD.routes[0]
    swapped = (route.stops[2], route.stops[1], route.stops[0], route.stops[3])
    assert "before pickup" in problems(rerouted(stops=swapped))
    assert "never dropped off" in problems(rerouted(stops=route.stops[:3]))


def test_every_rider_is_accounted_for_once() -> None:
    assert "neither served nor listed" in problems(replace(GOOD, unserved=()))
    assert "both served and" in problems(replace(GOOD, unserved=("cy", "ada")))
    assert "unknown rider" in problems(replace(GOOD, unserved=("cy", "zed")))
    twice = replace(GOOD, routes=(GOOD.routes[0], GOOD.routes[0]))
    assert "more than once" in problems(twice)


def test_unknown_van() -> None:
    assert "unknown van" in problems(rerouted(van="pink"))
