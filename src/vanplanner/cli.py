"""Command line: plan from a JSON file, or check a plan against it."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from .checker import check_plan
from .exact import TooBig, solve_exact
from .jsonio import plan_from_dict, plan_to_dict, problem_from_dict
from .model import Plan, Problem, clock
from .reasons import explain
from .schedule import Instance, codes_of, make_plan
from .solver import Settings, solve
from .suggest import EXACT_STEPS


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vanplanner", description="Plan shared vans.")
    commands = parser.add_subparsers(dest="command", required=True)

    planning = commands.add_parser("plan", help="plan the vans for a problem file")
    planning.add_argument("problem", type=Path)
    planning.add_argument("--out", type=Path, help="also write the plan as JSON here")
    planning.add_argument("--seed", type=int, default=Settings.seed)
    planning.add_argument("--iterations", type=int, default=Settings.iterations)
    planning.add_argument("--time-limit", type=float, default=Settings.time_limit)
    planning.add_argument("--no-why", action="store_true", help="skip the reasons")
    planning.add_argument(
        "--exact", action="store_true", help="try every plan instead (tiny problems only)"
    )
    planning.add_argument(
        "--search-only",
        action="store_true",
        help="give reasons without trying every plan, as happens for large problems",
    )

    checking = commands.add_parser("check", help="check a plan against every rule")
    checking.add_argument("problem", type=Path)
    checking.add_argument("plan", type=Path)

    args = parser.parse_args(argv)
    try:
        problem = problem_from_dict(json.loads(args.problem.read_text()))
        if args.command == "check":
            return _check(problem, plan_from_dict(problem, json.loads(args.plan.read_text())))
        settings = Settings(seed=args.seed, iterations=args.iterations, time_limit=args.time_limit)
        steps = 0 if args.search_only else EXACT_STEPS
        _plan(problem, settings, args.out, not args.no_why, args.exact, steps)
    except (OSError, ValueError, KeyError, TooBig) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


def _check(problem: Problem, plan: Plan) -> int:
    broken = check_plan(problem, plan)
    print("\n".join(broken) if broken else "The plan obeys every rule.")
    return 1 if broken else 0


def _plan(
    problem: Problem,
    settings: Settings,
    out: Path | None,
    why: bool,
    exact: bool,
    exact_steps: int,
) -> None:
    found = solve_exact(problem) if exact else solve(problem, settings)
    plan = make_plan(Instance(problem), found.routes)
    _print_routes(problem, plan)
    print(f"Served {len(plan.served)} of {len(problem.riders)} riders, ", end="")
    print(f"{found.drive // 60} minutes of driving.")
    if exact:
        print("Every possible plan was tried: no plan serves more, or as many with less driving.")
    else:
        print(
            f"Search: {found.iterations} steps, seed {settings.seed}, "
            f"stopped by {found.stopped_by}."
        )
    if out is not None:
        out.write_text(json.dumps(plan_to_dict(problem, plan), indent=2) + "\n")
    if not why:
        return
    for rider_id in plan.unserved:
        told = explain(problem, codes_of(problem, plan), rider_id, exact_steps)
        print(f"\n{told.headline}")
        if told.advice:
            print(f"  {told.advice}")
        for note in told.notes:
            print(f"  {note}")
        print(f"  {told.certainty_text}")
        if told.fits is not None:
            print()
            _print_routes(problem, told.fits)


def _print_routes(problem: Problem, plan: Plan) -> None:
    for route in plan.routes:
        name = problem.van(route.van).name
        if not route.stops:
            print(f"{name}: not used\n")
            continue
        print(f"{name}: leaves {_time(route.leave)}, back {_time(route.back)}")
        for stop in route.stops:
            verb = "pick up " if stop.kind == "pickup" else "drop off"
            rider = problem.rider(stop.rider)
            place = problem.town.place_name(stop.node)
            print(f"  {_time(stop.time):>5}  {verb}  {rider.name:<8} {place}")
        print()


def _time(seconds: int) -> str:
    return clock(seconds - seconds % 60)
