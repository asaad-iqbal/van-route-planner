from typing import Any

import pytest

from vanplanner.cases import random_case
from vanplanner.jsonio import plan_from_dict, plan_to_dict, problem_from_dict, problem_to_dict
from vanplanner.schedule import Instance, make_plan
from vanplanner.solver import Settings, solve


def small() -> dict[str, Any]:
    return {
        "town": {"seed": 7},
        "vans": [
            {
                "id": "blue",
                "name": "Blue",
                "start": "Depot",
                "seats": 4,
                "wheelchair_places": 1,
                "shift": ["07:00", "09:00"],
            }
        ],
        "riders": [
            {
                "id": "mina",
                "name": "Mina",
                "from": "library",
                "to": 5,
                "earliest": "07:30",
                "latest": "07:45",
                "arrive_by": "08:15",
                "max_ride_min": 20,
            }
        ],
    }


def test_reads_places_by_name_or_number_and_fills_in_the_usual_values() -> None:
    case = problem_from_dict(small())
    mina = case.riders[0]
    assert mina.pickup == case.town.places["Library"]
    assert mina.dropoff == 5
    assert (mina.party, mina.wheelchair, mina.max_ride) == (1, False, 1200)
    assert mina.earliest == 7 * 3600 + 1800


def test_a_problem_survives_writing_and_reading() -> None:
    for seed in range(10):
        case = random_case(seed, 8, 3)
        again = problem_from_dict(problem_to_dict(case))
        assert (again.riders, again.vans, again.boarding) == (case.riders, case.vans, case.boarding)


def test_a_plan_survives_writing_and_reading() -> None:
    case = random_case(3, 8, 2)
    plan = make_plan(Instance(case), solve(case, Settings(iterations=50)).routes)
    assert plan_from_dict(case, plan_to_dict(case, plan)) == plan


@pytest.mark.parametrize(
    ("path", "value", "message"),
    [
        (("riders", 0, "from"), "Harbour", "no place called 'Harbour'"),
        (("riders", 0, "earliest"), "half seven", "rider mina"),
        (("riders", 0, "latest"), None, "rider mina"),
        (("vans", 0, "seats"), "many", "van blue"),
        (("vans", 0, "shift"), ["07:00"], "van blue"),
        (("town",), {}, "town"),
    ],
)
def test_mistakes_are_explained(path: tuple[Any, ...], value: object, message: str) -> None:
    data: Any = small()
    spot = data
    for key in path[:-1]:
        spot = spot[key]
    spot[path[-1]] = value
    with pytest.raises(ValueError, match=message):
        problem_from_dict(data)


def test_a_missing_field_is_named() -> None:
    data = small()
    del data["riders"][0]["to"]
    with pytest.raises(ValueError, match="rider mina: 'to' is missing"):
        problem_from_dict(data)
