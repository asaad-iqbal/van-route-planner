"""Each kind of reason on a hand-made case, then every suggestion proven on random ones.

The hand-made town is a row of corners one minute apart, and boarding is instant,
so the right answers can be worked out on paper.
"""

import pytest
from helpers import line_town, problem, rider, van

from vanplanner.cases import random_case
from vanplanner.changes import Change
from vanplanner.checker import check_plan
from vanplanner.exact import can_serve
from vanplanner.model import Problem
from vanplanner.reasons import Explanation, explain
from vanplanner.schedule import Instance
from vanplanner.solver import Settings, solve

FULL = problem(
    [
        rider("ben", 1, 5, party=2, earliest=600, latest=600),
        rider("mina", 2, 4, earliest=660, latest=720, arrive_by=900),
    ],
    [van(seats=2)],
)


def explained(case: Problem, who: str) -> Explanation:
    index = [r.id for r in case.riders].index(who)
    result = solve(case)
    assert index in result.unserved, "the case should leave this rider out"
    return explain(case, result.routes, who)


def told_about_mina() -> Explanation:
    """Ben keeps the only van: Mina is explained against that plan."""
    return explain(FULL, ((0, 1),), "mina")


def kinds(explanation: Explanation) -> dict[str, int]:
    return {s.change.kind: s.change.amount for s in explanation.suggestions}


def test_a_full_van_is_named_with_the_time_it_is_full() -> None:
    told = told_about_mina()
    assert [v.rule for v in told.vans] == ["full"]
    assert told.headline == "Mina does not fit: Blue is full from 0:10 to 0:14."
    assert told.certainty == "all plans checked"


def test_the_smallest_changes_match_the_ones_worked_out_by_hand() -> None:
    told = told_about_mina()
    assert kinds(told) == {"later": 5, "earlier": 6}
    assert told.suggestions[0].change == Change("later", 5, "mina")
    assert told.suggestions[0].smallest_proved
    assert told.advice == "Mina would fit with a pickup up to 5 minutes later."


def test_a_taken_wheelchair_place() -> None:
    case = problem(
        [
            rider("ann", 1, 5, wheelchair=True, earliest=600, latest=600),
            rider("mina", 2, 4, wheelchair=True, earliest=660, latest=720, arrive_by=900),
        ]
    )
    told = explain(case, ((0, 1),), "mina")
    assert [v.rule for v in told.vans] == ["wheelchair taken"]
    assert "wheelchair place in Blue is taken from 0:10 to 0:14" in told.headline
    assert "There is room for Mina or for Ann, not both." in told.notes


def test_no_van_with_a_wheelchair_place_is_proved_and_needs_another_van() -> None:
    case = problem([rider("mina", 1, 3, wheelchair=True)], [van(wheelchairs=0)])
    told = explained(case, "mina")
    assert told.certainty == "proved"
    assert told.headline == "Mina does not fit: no van has a wheelchair place."
    assert kinds(told) == {"extra van": 1}


def test_a_direct_drive_longer_than_the_accepted_ride() -> None:
    case = problem([rider("mina", 0, 5, max_ride=240)])
    told = explained(case, "mina")
    assert told.certainty == "proved"
    assert "the direct drive takes 5 minutes, longer than the 4 minutes" in told.headline
    assert kinds(told) == {"ride": 1}


def test_a_van_that_starts_too_late_to_get_there() -> None:
    case = problem(
        [rider("mina", 5, 2, earliest=600, latest=720, arrive_by=2000)],
        [van(shift_start=600)],
    )
    told = explained(case, "mina")
    assert told.certainty == "proved"
    assert "no van can reach the pickup by 0:12" in told.headline
    assert kinds(told)["later"] == 3
    assert kinds(told)["shift start"] == 3


def test_a_deadline_no_drive_can_meet() -> None:
    case = problem([rider("mina", 0, 5, earliest=600, latest=900, arrive_by=780)])
    told = explained(case, "mina")
    assert told.certainty == "proved"
    assert "even going straight, the trip cannot end before 0:15" in told.headline
    assert kinds(told) == {"arrive": 2, "earlier": 2}
    assert told.suggestions[0].change.kind == "arrive"


def test_taking_a_rider_would_make_another_late() -> None:
    case = problem(
        [
            rider("ben", 1, 3, latest=0, arrive_by=130),
            rider("mina", 0, 3, latest=60, arrive_by=1000),
        ],
        [van(start=1)],
    )
    told = explained(case, "mina")
    assert [v.rule for v in told.vans] == ["others late"]
    assert told.headline == "Mina does not fit: taking Mina would make Ben late in Blue."
    assert told.vans[0].text == "would mean Ben arrives 2 minutes late"


def test_a_rider_the_given_plan_missed_is_reported_as_fitting() -> None:
    case = problem([rider("mina", 1, 3)])
    told = explain(case, ((),), "mina")
    assert told.fits is not None
    assert told.fits.served == ("mina",)
    assert told.headline == "Mina fits after all: the planner found a place."


def test_a_large_problem_says_it_is_not_a_proof() -> None:
    case = random_case(1, riders=40, vans=3)
    result = solve(case, Settings(iterations=100))
    assert len(case.riders) - len(result.unserved) > 12, "too many to check every plan"
    who = case.riders[result.unserved[0]].id
    told = explain(case, result.routes, who)
    if told.certainty != "proved":
        assert told.certainty == "not found"
        assert "not a proof" in told.certainty_text


def test_explaining_a_served_rider_is_an_error() -> None:
    case = problem([rider("mina", 1, 3)])
    with pytest.raises(ValueError):
        explain(case, solve(case).routes, "mina")


def suggestions_on_random_cases() -> list[tuple[int, int, int]]:
    return [(seed, 7, 1) for seed in range(25)] + [(seed, 16, 2) for seed in range(6)]


def test_every_suggestion_is_proven_by_running_the_planner_with_it() -> None:
    proven = 0
    for seed, riders, vans in suggestions_on_random_cases():
        case = random_case(seed, riders, vans)
        base = solve(case, Settings(iterations=300))
        booked = {case.riders[r].id for r in range(riders) if r not in base.unserved}
        for r in base.unserved[:2]:
            who = case.riders[r].id
            told = explain(case, base.routes, who)
            if told.fits is not None:
                assert check_plan(case, told.fits) == []
                continue
            assert told.suggestions, (seed, who)
            for suggestion in told.suggestions:
                changed = suggestion.change.apply(case)
                # The plan that came with the suggestion obeys every rule...
                assert check_plan(changed, suggestion.plan) == [], (seed, who, suggestion)
                assert booked | {who} <= set(suggestion.plan.served)
                # ...and running the planner on the changed problem serves them all.
                again = suggestion.replan(case)
                assert booked | {who} <= set(again.served), (seed, who, suggestion)
                proven += 1
    assert proven > 40


def test_when_smallest_is_claimed_one_minute_less_cannot_work() -> None:
    claimed = 0
    for seed in range(40):
        case = random_case(seed, 7, 1)
        base = solve(case, Settings(iterations=300))
        for r in base.unserved[:1]:
            told = explain(case, base.routes, case.riders[r].id)
            if told.fits is not None or not told.suggestions:
                continue
            best = told.suggestions[0]
            if not best.smallest_proved or best.change.amount < 2:
                continue
            smaller = Change(
                best.change.kind, best.change.amount - 1, best.change.rider, best.change.van
            )
            changed = smaller.apply(case)
            required = set(range(7)) - set(base.unserved) | {r}
            assert can_serve(Instance(changed), required) is None, (seed, best)
            claimed += 1
    assert claimed > 5


def test_a_change_never_alters_the_original_problem() -> None:
    case = problem([rider("mina", 1, 3, party=3, latest=100)], town=line_town())
    Change("later", 5, "mina").apply(case)
    Change("fewer", 1, "mina").apply(case)
    assert case.riders[0].latest == 100
    assert case.riders[0].party == 3


def test_vans_full_at_different_times_are_not_said_to_be_full_all_along() -> None:
    case = problem(
        [
            rider("ben", 1, 4, party=2, earliest=600, latest=600),
            rider("cai", 2, 5, party=2, earliest=660, latest=660),
            rider("mina", 2, 4, earliest=660, latest=720, arrive_by=900),
        ],
        [van("blue", seats=2), van("green", seats=2)],
    )
    told = explain(case, ((0, 1), (2, 3)), "mina")
    assert [v.text for v in told.vans] == ["full from 0:10 to 0:13", "full from 0:11 to 0:14"]
    assert told.headline == "Mina does not fit: every van fills up between 0:10 and 0:14."
