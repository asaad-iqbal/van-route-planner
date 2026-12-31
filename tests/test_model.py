import pytest
from helpers import problem, rider, van

from vanplanner.model import Boarding, clock, parse_clock


def test_clock_shows_hours_and_minutes_and_keeps_seconds_when_present() -> None:
    assert clock(7 * 3600 + 5 * 60) == "7:05"
    assert clock(7 * 3600 + 5 * 60 + 9) == "7:05:09"
    assert clock(0) == "0:00"


def test_parse_clock_reads_both_forms() -> None:
    assert parse_clock("07:40") == 27600
    assert parse_clock("7:40:30") == 27630


@pytest.mark.parametrize("text", ["", "7", "7:60", "24:00", "-1:00", "7:40:99", "a:b"])
def test_parse_clock_rejects_nonsense(text: str) -> None:
    with pytest.raises(ValueError):
        parse_clock(text)


def test_boarding_takes_longer_for_groups_and_wheelchairs() -> None:
    boarding = Boarding(base=60, extra_person=30, wheelchair=120)
    assert boarding.seconds(rider("a", 0, 1)) == 60
    assert boarding.seconds(rider("b", 0, 1, party=3)) == 120
    assert boarding.seconds(rider("c", 0, 1, party=2, wheelchair=True)) == 210


def test_a_wheelchair_uses_a_wheelchair_place_and_companions_use_seats() -> None:
    assert rider("a", 0, 1, party=3).seats == 3
    assert rider("b", 0, 1, party=3, wheelchair=True).seats == 2
    assert rider("b", 0, 1, wheelchair=True).wheelchairs == 1


@pytest.mark.parametrize(
    "bad",
    [
        {"party": 0},
        {"latest": -1},
        {"earliest": 100, "latest": 50},
        {"max_ride": 0},
        {"pickup": 99},
        {"dropoff": 0},
    ],
)
def test_a_problem_rejects_riders_that_make_no_sense(bad: dict[str, int]) -> None:
    values = {"pickup": 0, "dropoff": 2} | bad
    with pytest.raises(ValueError):
        problem([rider("a", values.pop("pickup"), values.pop("dropoff"), **values)])


def test_a_problem_rejects_repeated_ids() -> None:
    with pytest.raises(ValueError):
        problem([rider("a", 0, 1), rider("a", 1, 2)])
    with pytest.raises(ValueError):
        problem([rider("a", 0, 1)], [van("x"), van("x")])
