"""Measure the planner and write eval/results/.

Run with ``make eval``. Everything except the run times is the same on every
machine, because all cases and searches are seeded.

Four questions:
1. On tiny cases, how far is the search from the best possible plan?
2. On larger cases, how does it compare with first-come dispatch, and how long does
   it take?
3. When there is no time to check every plan, how good are the reasons: does the
   search miss a way to fit a rider, and is the suggested change the smallest one?
4. How long does one explanation take?
"""

from __future__ import annotations

import json
import platform
import statistics
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from vanplanner.baseline import append_in_order, first_come
from vanplanner.cases import random_case
from vanplanner.changes import Change
from vanplanner.checker import check_plan
from vanplanner.exact import TooBig, can_serve, solve_exact
from vanplanner.jsonio import problem_to_dict
from vanplanner.model import Problem
from vanplanner.reasons import Explanation, explain
from vanplanner.schedule import Instance, make_plan
from vanplanner.solution import Solution
from vanplanner.solver import solve

OUT = Path(__file__).resolve().parent.parent / "eval" / "results"
TINY = [(6, 2)] * 150 + [(7, 2)] * 100 + [(8, 3)] * 50
SIZES = [(12, 3), (25, 4), (50, 7)]
CASES_PER_SIZE = 10
REASON_CASES = [(7, 1)] * 60 + [(9, 2)] * 60
PROOF_STEPS = 3_000_000

Method = Callable[[Problem], Solution]
METHODS: dict[str, Method] = {
    "this planner": solve,
    "first come, best place": first_come,
    "first come, added at the end": append_in_order,
}


def checked(case: Problem, result: Solution) -> Solution:
    broken = check_plan(case, make_plan(Instance(case), result.routes))
    assert not broken, broken
    return result


def served(case: Problem, result: Solution) -> int:
    return len(case.riders) - len(result.unserved)


# -- 1. distance from the best plan --------------------------------------------


@dataclass
class Gap:
    """How one method did against the best plan, over the tiny cases."""

    serves_as_many: int = 0
    is_a_best_plan: int = 0
    extra: list[float] = field(default_factory=list)


def gap_to_exact() -> dict[str, object]:
    rows = {name: Gap() for name in METHODS}
    worst: tuple[float, int, int, int, int, int] | None = None
    for seed, (riders, vans) in enumerate(TINY):
        case = random_case(seed, riders, vans)
        best = checked(case, solve_exact(case))
        for name, method in METHODS.items():
            got = checked(case, method(case))
            if len(got.unserved) != len(best.unserved):
                continue
            row = rows[name]
            row.serves_as_many += 1
            extra = (got.drive - best.drive) / best.drive if best.drive else 0.0
            row.extra.append(extra)
            if got.drive == best.drive:
                row.is_a_best_plan += 1
            elif name == "this planner" and (worst is None or extra > worst[0]):
                worst = (extra, seed, riders, vans, got.drive, best.drive)
    table = {
        name: {
            "serves_as_many": row.serves_as_many,
            "is_a_best_plan": row.is_a_best_plan,
            "mean_extra_driving_percent": round(100 * statistics.mean(row.extra), 2),
            "worst_extra_driving_percent": round(100 * max(row.extra), 1),
        }
        for name, row in rows.items()
    }
    return {"cases": len(TINY), "methods": table, "worst": worst}


# -- 2. larger cases -----------------------------------------------------------


def larger() -> list[dict[str, object]]:
    rows = []
    for riders, vans in SIZES:
        totals = {name: {"served": 0, "drive": 0} for name in METHODS}
        times, stopped = [], []
        for seed in range(CASES_PER_SIZE):
            case = random_case(seed, riders, vans)
            for name, method in METHODS.items():
                began = time.perf_counter()
                got = checked(case, method(case))
                if name == "this planner":
                    times.append(time.perf_counter() - began)
                    stopped.append(got.stopped_by)
                totals[name]["served"] += served(case, got)
                totals[name]["drive"] += got.drive
        rows.append(
            {
                "riders": riders,
                "vans": vans,
                "methods": {
                    name: {
                        "served_percent": round(100 * t["served"] / (riders * CASES_PER_SIZE), 1),
                        "driving_minutes_per_served_rider": round(t["drive"] / 60 / t["served"], 1),
                    }
                    for name, t in totals.items()
                },
                "seconds_median": round(statistics.median(times), 2),
                "seconds_worst": round(max(times), 2),
                "stopped_by_time_limit": stopped.count("time limit"),
            }
        )
    return rows


# -- 3. the reasons, when there is no time to try every plan --------------------


def smallest_amount(case: Problem, change: Change, booked: set[int], r: int) -> int:
    """The least amount of this kind of change for which any plan at all works."""
    low, high = 1, change.amount
    while low < high:
        middle = (low + high) // 2
        trial = Change(change.kind, middle, change.rider, change.van).apply(case)
        if can_serve(Instance(trial), booked | {r}, PROOF_STEPS) is None:
            low = middle + 1
        else:
            high = middle
    return low


def reasons_without_proof() -> dict[str, object]:
    explained = missed = suggestions = smallest = accepted = skipped = 0
    best_first = best_first_smallest = 0
    too_large: list[tuple[int, int, int, str, str, int, int]] = []
    missed_example: tuple[int, int, int, str] | None = None
    for seed, (riders, vans) in enumerate(REASON_CASES):
        case = random_case(seed, riders, vans)
        base = checked(case, solve(case))
        if not base.unserved:
            continue
        r = base.unserved[0]
        who = case.riders[r].id
        booked = set(range(riders)) - set(base.unserved)
        try:
            possible = can_serve(Instance(case), booked | {r}, PROOF_STEPS) is not None
            told = explain(case, base.routes, who, exact_steps=0)
            explained += 1
            if possible and told.fits is None:
                missed += 1
                missed_example = missed_example or (seed, riders, vans, told.headline)
            for place, suggestion in enumerate(told.suggestions):
                changed = suggestion.change.apply(case)
                accepted += not check_plan(changed, suggestion.plan)
                suggestions += 1
                if suggestion.change.kind == "extra van":
                    skipped += 1
                    continue
                true_amount = smallest_amount(case, suggestion.change, booked, r)
                is_smallest = true_amount == suggestion.change.amount
                smallest += is_smallest
                if place == 0:
                    best_first += 1
                    best_first_smallest += is_smallest
                if not is_smallest:
                    too_large.append(
                        (seed, riders, vans, who, suggestion.advice, suggestion.change.amount,
                         true_amount)
                    )  # fmt: skip
        except TooBig:
            skipped += 1
    too_large.sort(key=lambda t: t[6] - t[5])
    return {
        "riders_left_out": explained,
        "search_missed_a_way_to_fit": missed,
        "suggestions": suggestions,
        "suggestions_accepted_by_checker": accepted,
        "suggestions_compared": suggestions - skipped,
        "suggestions_that_were_smallest": smallest,
        "first_suggestions_compared": best_first,
        "first_suggestions_that_were_smallest": best_first_smallest,
        "too_large": too_large[:5],
        "missed_example": missed_example,
    }


# -- 4. time to explain one rider ----------------------------------------------


def explanation_times() -> list[dict[str, object]]:
    rows = []
    for riders, vans in [(12, 3), (25, 3), (50, 5)]:
        times: list[float] = []
        kinds: list[str] = []
        seed = 0
        while len(times) < 5 and seed < 300:
            case = random_case(seed, riders, vans)
            base = solve(case)
            seed += 1
            if not base.unserved:
                continue
            began = time.perf_counter()
            told: Explanation = explain(case, base.routes, case.riders[base.unserved[0]].id)
            times.append(time.perf_counter() - began)
            kinds.append(told.certainty)
        rows.append(
            {
                "riders": riders,
                "vans": vans,
                "explained": len(times),
                "seconds_median": round(statistics.median(times), 2),
                "seconds_worst": round(max(times), 2),
                "certainty": {k: kinds.count(k) for k in sorted(set(kinds))},
            }
        )
    return rows


# -- writing it down -----------------------------------------------------------


def machine() -> str:
    cpu = platform.processor()
    if platform.system() == "Darwin":
        cpu = subprocess.run(
            ["sysctl", "-n", "machdep.cpu.brand_string"],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
    return f"{cpu}, {platform.system()} {platform.machine()}, Python {platform.python_version()}"


def report(results: dict[str, object]) -> str:
    gap, big, why, times = (
        results["gap"],
        results["larger"],
        results["reasons"],
        results["times"],
    )
    assert isinstance(gap, dict) and isinstance(big, list)
    assert isinstance(why, dict) and isinstance(times, list)
    lines = [
        "# Measured results",
        "",
        f"Machine: {results['machine']}.",
        "Command: `make eval` (runs `scripts/evaluate.py`). One core, default settings, seed 1.",
        "Cases are random requests in the made-up town (`src/vanplanner/cases.py`).",
        "",
        "## 1. Against the best possible plan",
        "",
        f"{gap['cases']} tiny cases (6 riders and 2 vans, 7 and 2, 8 and 3). The best plan",
        "comes from trying every stop order.",
        "",
        "| Method | Serves as many as possible | Is a best plan | Extra driving, mean | worst |",
        "|---|---|---|---|---|",
    ]
    for name, row in gap["methods"].items():
        lines.append(
            f"| {name} | {row['serves_as_many']} of {gap['cases']} | {row['is_a_best_plan']} "
            f"| {row['mean_extra_driving_percent']} % | {row['worst_extra_driving_percent']} % |"
        )
    lines += [
        "",
        "Extra driving is counted only over cases where the method serves as many riders.",
        "",
        "## 2. Larger cases",
        "",
        f"{CASES_PER_SIZE} cases of each size. No best answer is known at these sizes.",
        "",
        "| Riders, vans | Method | Riders served | Driving minutes per served rider |",
        "|---|---|---|---|",
    ]
    for size in big:
        for name, row in size["methods"].items():
            lines.append(
                f"| {size['riders']}, {size['vans']} | {name} | {row['served_percent']} % "
                f"| {row['driving_minutes_per_served_rider']} |"
            )
    lines += ["", "| Riders, vans | Planning time, median | worst |", "|---|---|---|"]
    for size in big:
        lines.append(
            f"| {size['riders']}, {size['vans']} | {size['seconds_median']} s "
            f"| {size['seconds_worst']} s |"
        )
    lines += [
        "",
        "## 3. The reasons, when not every plan can be tried",
        "",
        "On larger problems the planner cannot try every plan. To see how much that costs,",
        "the checking of every plan is switched off on small cases (7 riders and 1 van,",
        "9 and 2) and each answer is then compared with the truth.",
        "",
        "| Measure | Result |",
        "|---|---|",
        f"| Riders left out that were explained | {why['riders_left_out']} |",
        f"| Times the search missed a way to fit the rider | {why['search_missed_a_way_to_fit']} |",
        f"| Suggestions made | {why['suggestions']} |",
        "| Suggested plans accepted by the independent checker | "
        f"{why['suggestions_accepted_by_checker']} of {why['suggestions']} |",
        "| Suggestions that were the smallest possible of their kind | "
        f"{why['suggestions_that_were_smallest']} of {why['suggestions_compared']} |",
        "| Same, for the first suggestion shown | "
        f"{why['first_suggestions_that_were_smallest']} of "
        f"{why['first_suggestions_compared']} |",
        "",
        "## 4. Time to explain one rider",
        "",
        "| Riders, vans | Median | Worst | Riders timed |",
        "|---|---|---|---|",
    ]
    for row in times:
        lines.append(
            f"| {row['riders']}, {row['vans']} | {row['seconds_median']} s "
            f"| {row['seconds_worst']} s | {row['explained']} |"
        )
    return "\n".join(lines) + "\n"


def save_failures(results: dict[str, object]) -> None:
    """Keep the inputs of the worst cases, so that anyone can run them again."""
    gap, why = results["gap"], results["reasons"]
    assert isinstance(gap, dict) and isinstance(why, dict)
    picked: dict[str, tuple[int, int, int]] = {}
    if gap["worst"]:
        _, seed, riders, vans, _, _ = gap["worst"]
        picked["more_driving_than_needed"] = (seed, riders, vans)
    if why["missed_example"]:
        seed, riders, vans = why["missed_example"][:3]
        picked["missed_a_way_to_fit"] = (seed, riders, vans)
    for example in why["too_large"]:
        case_of = tuple(example[:3])
        if case_of not in picked.values():
            picked["suggestion_not_smallest"] = case_of
            break
    folder = OUT / "failures"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.json"):
        old.unlink()
    for name, (seed, riders, vans) in picked.items():
        data = problem_to_dict(random_case(seed, riders, vans))
        (folder / f"{name}.json").write_text(json.dumps(data, indent=1) + "\n")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    results: dict[str, object] = {"machine": machine()}
    parts: list[tuple[str, Callable[[], object]]] = [
        ("gap", gap_to_exact),
        ("larger", larger),
        ("reasons", reasons_without_proof),
        ("times", explanation_times),
    ]
    for name, part in parts:
        began = time.perf_counter()
        results[name] = part()
        print(f"{name}: {time.perf_counter() - began:.0f} s", flush=True)
    (OUT / "results.json").write_text(json.dumps(results, indent=1) + "\n")
    (OUT / "results.md").write_text(report(results))
    save_failures(results)
    print(f"written to {OUT.relative_to(OUT.parent.parent)}/")


if __name__ == "__main__":
    main()
