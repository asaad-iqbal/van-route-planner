"""A made-up town: a jittered street grid with a river, main roads and one-way streets.

The town is built from a seed, so the same seed always gives the same streets.
Travel times are whole seconds and come from shortest paths on the street network,
never from straight lines. Coordinates are metres, x to the east and y to the south.
"""

from __future__ import annotations

import heapq
import math
import random
from dataclasses import dataclass
from functools import cached_property

COLS, ROWS = 11, 8
BLOCK_M = 450
JITTER_M = 70
RIVER_AFTER_ROW = 3
RIVER_WIDTH_M = 130
BRIDGE_COLS = (2, 5, 8)
MAIN_ROWS = (1, 6)
MAIN_COLS = BRIDGE_COLS
MAIN_KMH, SIDE_KMH = 40.0, 18.0
JUNCTION_S = 6
UNREACHABLE = 10**9

PLACE_SPOTS: dict[str, tuple[int, int]] = {
    "Depot": (4, 0),
    "Station": (5, 1),
    "School": (9, 1),
    "College": (1, 2),
    "Market": (3, 2),
    "Museum": (7, 2),
    "Park": (6, 4),
    "Pool": (10, 4),
    "Library": (2, 5),
    "Mill": (0, 6),
    "Clinic": (8, 6),
    "Farm": (4, 7),
}


@dataclass(frozen=True)
class Street:
    """One block of street. A one-way block can only be driven from ``a`` to ``b``."""

    a: int
    b: int
    seconds: int
    main: bool
    oneway: bool


class Town:
    """Corners, streets and named places, with cached shortest travel times."""

    def __init__(
        self,
        seed: int,
        coords: tuple[tuple[int, int], ...],
        streets: tuple[Street, ...],
        places: dict[str, int],
        river: tuple[tuple[int, int], ...],
    ) -> None:
        self.seed = seed
        self.coords = coords
        self.streets = streets
        self.places = places
        self.river = river

    def length_m(self, a: int, b: int) -> float:
        (ax, ay), (bx, by) = self.coords[a], self.coords[b]
        return math.hypot(ax - bx, ay - by)

    @cached_property
    def _shortest(self) -> tuple[list[list[int]], list[list[int]]]:
        out: list[list[tuple[int, int]]] = [[] for _ in self.coords]
        for s in self.streets:
            out[s.a].append((s.b, s.seconds))
            if not s.oneway:
                out[s.b].append((s.a, s.seconds))
        dist, prev = [], []
        for source in range(len(self.coords)):
            d, p = _dijkstra(out, source)
            dist.append(d)
            prev.append(p)
        return dist, prev

    @property
    def matrix(self) -> list[list[int]]:
        """``matrix[a][b]`` is the driving time in seconds from corner a to corner b."""
        return self._shortest[0]

    def seconds(self, a: int, b: int) -> int:
        return self._shortest[0][a][b]

    def path(self, a: int, b: int) -> list[int]:
        """Corners passed on a fastest drive from a to b, both ends included."""
        prev = self._shortest[1][a]
        nodes = [b]
        while nodes[-1] != a:
            if prev[nodes[-1]] < 0:
                raise ValueError(f"no road from corner {a} to corner {b}")
            nodes.append(prev[nodes[-1]])
        return nodes[::-1]

    def place_name(self, node: int) -> str:
        """The name of the place at this corner, or a corner label."""
        for name, at in self.places.items():
            if at == node:
                return name
        return f"corner {node}"


def _dijkstra(out: list[list[tuple[int, int]]], source: int) -> tuple[list[int], list[int]]:
    dist = [UNREACHABLE] * len(out)
    prev = [-1] * len(out)
    dist[source] = 0
    queue = [(0, source)]
    while queue:
        d, node = heapq.heappop(queue)
        if d > dist[node]:
            continue
        for nxt, w in out[node]:
            if d + w < dist[nxt]:
                dist[nxt] = d + w
                prev[nxt] = node
                heapq.heappush(queue, (d + w, nxt))
    return dist, prev


def _strongly_connected(n: int, streets: list[Street]) -> bool:
    forward: list[list[int]] = [[] for _ in range(n)]
    backward: list[list[int]] = [[] for _ in range(n)]
    for s in streets:
        ends = [(s.a, s.b)] if s.oneway else [(s.a, s.b), (s.b, s.a)]
        for a, b in ends:
            forward[a].append(b)
            backward[b].append(a)
    for graph in (forward, backward):
        seen = {0}
        stack = [0]
        while stack:
            for nxt in graph[stack.pop()]:
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        if len(seen) != n:
            return False
    return True


def build_town(seed: int = 7) -> Town:
    """Make the town for a seed."""
    rng = random.Random(f"town-{seed}")

    coords: list[tuple[int, int]] = []
    for row in range(ROWS):
        below_river = RIVER_WIDTH_M if row > RIVER_AFTER_ROW else 0
        for col in range(COLS):
            x = col * BLOCK_M + rng.randint(-JITTER_M, JITTER_M)
            y = row * BLOCK_M + below_river + rng.randint(-JITTER_M, JITTER_M)
            coords.append((x, y))

    def street(a: int, b: int, main: bool) -> Street:
        (ax, ay), (bx, by) = coords[a], coords[b]
        metres = math.hypot(ax - bx, ay - by)
        kmh = MAIN_KMH if main else SIDE_KMH
        return Street(a, b, round(metres / (kmh / 3.6)) + JUNCTION_S, main, False)

    streets: list[Street] = []
    for row in range(ROWS):
        for col in range(COLS):
            node = row * COLS + col
            if col + 1 < COLS:
                streets.append(street(node, node + 1, row in MAIN_ROWS))
            if row + 1 < ROWS and (row != RIVER_AFTER_ROW or col in BRIDGE_COLS):
                streets.append(street(node, node + COLS, col in MAIN_COLS))

    n = len(coords)

    # Close a few side-street blocks, as long as every corner stays reachable.
    side = [i for i, s in enumerate(streets) if not s.main and _inside(s)]
    closed: set[int] = set()
    for i in rng.sample(side, k=len(side) // 6):
        rest = [s for j, s in enumerate(streets) if j != i and j not in closed]
        if _strongly_connected(n, rest):
            closed.add(i)
    streets = [s for j, s in enumerate(streets) if j not in closed]

    # Make some side streets one-way, alternating direction, block by block.
    for i, s in enumerate(streets):
        if s.main:
            continue
        row_a, col_a = divmod(s.a, COLS)
        row_b, _ = divmod(s.b, COLS)
        if row_a == row_b and row_a in (2, 5):
            turned = row_a == 5
        elif row_a != row_b and col_a in (3, 7):
            turned = col_a == 7
        else:
            continue
        a, b = (s.b, s.a) if turned else (s.a, s.b)
        trial = list(streets)
        trial[i] = Street(a, b, s.seconds, s.main, True)
        if _strongly_connected(n, trial):
            streets = trial

    river = []
    for col in range(COLS):
        above = coords[RIVER_AFTER_ROW * COLS + col]
        below = coords[(RIVER_AFTER_ROW + 1) * COLS + col]
        river.append(((above[0] + below[0]) // 2, (above[1] + below[1]) // 2))

    places = {name: row * COLS + col for name, (col, row) in PLACE_SPOTS.items()}
    return Town(seed, tuple(coords), tuple(streets), places, tuple(river))


def _inside(s: Street) -> bool:
    """True when the block is not on the edge of the town."""
    row_a, col_a = divmod(s.a, COLS)
    if row_a == s.b // COLS:
        return 0 < row_a < ROWS - 1
    return 0 < col_a < COLS - 1
