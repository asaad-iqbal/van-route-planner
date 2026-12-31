"""Putting one rider into one van's route at the cheapest place that works."""

from __future__ import annotations

from .schedule import Instance, earliest_times

Route = tuple[int, ...]
Option = tuple[int, Route]
"""Extra driving seconds, and the route with the rider in it."""


class Inserter:
    """Finds cheapest insertions and remembers them, as the search asks again and again."""

    def __init__(self, inst: Instance) -> None:
        self.inst = inst
        self._best: dict[tuple[int, Route, int], Option | None] = {}

    def best(self, v: int, route: Route, r: int) -> Option | None:
        key = (v, route, r)
        if key not in self._best:
            self._best[key] = self._search(v, route, r)
        return self._best[key]

    def _search(self, v: int, route: Route, r: int) -> Option | None:
        inst = self.inst
        p, d = 2 * r, 2 * r + 1
        if inst.seats[p] > inst.seat_cap[v] or inst.chairs[p] > inst.chair_cap[v]:
            return None
        times = earliest_times(inst, v, route)
        if times is None:
            return None
        travel = inst.travel
        start = inst.start[v]
        at = [start, *(inst.node[c] for c in route), start]  # around each gap
        free = [inst.shift_start[v]]
        free += [t + inst.service[c] for t, c in zip(times, route, strict=True)]
        pick, drop = inst.node[p], inst.node[d]

        candidates: list[tuple[int, int, int]] = []
        n = len(route)
        for i in range(n + 1):
            # Adding stops never makes an earlier stop happen sooner, so these are
            # lower limits and a gap that is already too late can be skipped.
            if free[i] + travel[at[i]][pick] > inst.late[p]:
                continue
            before, after = at[i], at[i + 1]
            gap = travel[before][after]
            alone = travel[before][pick] + travel[pick][drop] + travel[drop][after] - gap
            candidates.append((alone, i, i))
            split = travel[before][pick] + travel[pick][after] - gap
            for j in range(i + 1, n + 1):
                if free[j] + travel[at[j]][drop] > inst.late[d]:
                    break
                here, onward = at[j], at[j + 1]
                extra = travel[here][drop] + travel[drop][onward] - travel[here][onward]
                candidates.append((split + extra, i, j))

        candidates.sort()
        for delta, i, j in candidates:
            trial = (*route[:i], p, *route[i:j], d, *route[j:])
            if earliest_times(inst, v, trial) is not None:
                return delta, trial
        return None
