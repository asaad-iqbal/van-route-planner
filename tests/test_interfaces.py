"""The command line and the JSON entry points the browser demo calls."""

import json
from itertools import pairwise
from pathlib import Path
from typing import Any

import pytest

from vanplanner import web
from vanplanner.checker import check_plan
from vanplanner.cli import main
from vanplanner.jsonio import plan_from_dict, problem_from_dict

WHEELCHAIRS: dict[str, Any] = {
    "town": {"seed": 7},
    "vans": [
        {
            "id": "blue",
            "name": "Blue",
            "seats": 4,
            "wheelchair_places": 1,
            "shift": ["07:00", "09:00"],
        }
    ],
    "riders": [
        {
            "id": "omar",
            "name": "Omar",
            "from": "Library",
            "to": "Clinic",
            "earliest": "07:40",
            "latest": "07:45",
            "arrive_by": "08:00",
            "wheelchair": True,
        },
        {
            "id": "mina",
            "name": "Mina",
            "from": "Mill",
            "to": "Clinic",
            "earliest": "07:40",
            "latest": "07:45",
            "arrive_by": "08:00",
            "wheelchair": True,
        },
    ],
}


@pytest.fixture
def problem_file(tmp_path: Path) -> Path:
    path = tmp_path / "problem.json"
    path.write_text(json.dumps(WHEELCHAIRS))
    return path


def test_plan_prints_routes_and_the_reason(
    problem_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["plan", str(problem_file)]) == 0
    out = capsys.readouterr().out
    assert "pick up" in out and "Blue" in out
    assert "does not fit" in out and "would fit" in out


def test_a_written_plan_passes_the_check_and_a_tampered_one_does_not(
    problem_file: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    plan_file = tmp_path / "plan.json"
    assert main(["plan", str(problem_file), "--out", str(plan_file)]) == 0
    assert main(["check", str(problem_file), str(plan_file)]) == 0
    plan = json.loads(plan_file.read_text())
    plan["routes"][0]["stops"][0]["time"] = "09:00"
    plan_file.write_text(json.dumps(plan))
    capsys.readouterr()
    assert main(["check", str(problem_file), str(plan_file)]) == 1
    assert "too late" in capsys.readouterr().out


def test_bad_input_gives_a_message_not_a_crash(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    broken = tmp_path / "broken.json"
    broken.write_text('{"town": {"seed": 7}, "riders": [{}], "vans": []}')
    assert main(["plan", str(broken)]) == 2
    assert main(["plan", str(tmp_path / "missing.json")]) == 2
    broken.write_text("not json")
    assert main(["plan", str(broken)]) == 2
    assert "Traceback" not in capsys.readouterr().err


def test_the_town_data_is_enough_to_draw_it() -> None:
    town = json.loads(web.town(7))
    assert len(town["corners"]) == 88
    assert all(0 <= s["a"] < 88 and 0 <= s["b"] < 88 for s in town["streets"])
    assert "Clinic" in town["places"] and len(town["river"]) == 11


def test_web_plan_gives_a_track_for_each_van_that_follows_the_streets() -> None:
    town = json.loads(web.town(7))
    joined = {(s["a"], s["b"]) for s in town["streets"]}
    joined |= {(s["b"], s["a"]) for s in town["streets"] if not s["oneway"]}
    told = json.loads(web.plan(json.dumps(WHEELCHAIRS)))
    (track,) = told["tracks"]
    times = [t for t, _ in track["moves"]]
    assert times == sorted(times)
    corners = [corner for _, corner in track["moves"]]
    assert all(a == b or (a, b) in joined for a, b in pairwise(corners))
    case = problem_from_dict(told["problem"])
    assert check_plan(case, plan_from_dict(case, told["plan"])) == []
    assert [c["aboard"] for c in track["cargo"]][-1] == []


def test_web_why_returns_plans_that_can_be_adopted_directly() -> None:
    told = json.loads(web.plan(json.dumps(WHEELCHAIRS)))
    (left_out,) = told["plan"]["unserved"]
    reason = json.loads(web.why(json.dumps(told["problem"]), json.dumps(told["plan"]), left_out))
    assert "does not fit" in reason["headline"]
    assert reason["suggestions"]
    for suggestion in reason["suggestions"]:
        case = problem_from_dict(suggestion["problem"])
        assert check_plan(case, plan_from_dict(case, suggestion["plan"])) == []
        assert suggestion["plan"]["unserved"] == []


def test_web_plan_keeps_what_it_can_of_the_previous_plan() -> None:
    first = json.loads(web.plan(json.dumps(WHEELCHAIRS)))
    fewer = dict(WHEELCHAIRS, riders=WHEELCHAIRS["riders"][:1])
    again = json.loads(web.plan(json.dumps(fewer), json.dumps(first["plan"])))
    assert again["plan"]["unserved"] == []
    no_vans: dict[str, Any] = dict(WHEELCHAIRS, vans=[])
    empty = json.loads(web.plan(json.dumps(no_vans), json.dumps(first["plan"])))
    assert empty["plan"]["unserved"] == ["omar", "mina"]
    reason = json.loads(web.why(json.dumps(no_vans), json.dumps(empty["plan"]), "mina"))
    assert "no vans" in reason["headline"]


def test_exact_planning_from_the_command_line(
    problem_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["plan", str(problem_file), "--exact", "--no-why"]) == 0
    assert "Every possible plan was tried" in capsys.readouterr().out


def test_search_only_says_that_it_is_not_a_proof(
    problem_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["plan", str(problem_file), "--search-only"]) == 0
    assert "not a proof" in capsys.readouterr().out
