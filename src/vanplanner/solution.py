"""What every solving method returns."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .schedule import Instance, drive_seconds


@dataclass(frozen=True)
class Solution:
    routes: tuple[tuple[int, ...], ...]
    """One tuple of stop codes per van, in the order of the problem's vans."""
    unserved: tuple[int, ...]
    """Positions, in the problem's rider list, of riders in no van."""
    drive: int
    """Total driving time of all vans, in seconds."""
    iterations: int = 0
    stopped_by: str = "done"
    seconds: float = 0.0


def solution_of(
    inst: Instance,
    routes: Sequence[Sequence[int]],
    iterations: int = 0,
    stopped_by: str = "done",
    seconds: float = 0.0,
) -> Solution:
    carried = {code >> 1 for route in routes for code in route}
    return Solution(
        routes=tuple(tuple(route) for route in routes),
        unserved=tuple(r for r in range(len(inst.problem.riders)) if r not in carried),
        drive=sum(drive_seconds(inst, v, route) for v, route in enumerate(routes)),
        iterations=iterations,
        stopped_by=stopped_by,
        seconds=seconds,
    )
