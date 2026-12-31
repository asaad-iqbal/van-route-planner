import itertools
import random

from helpers import line_town, problem, rider, van

from vanplanner.model import Boarding
from vanplanner.schedule import Instance, drive_seconds, earliest_times, timetable

ONE_SECOND = Boarding(base=1, extra_person=0, wheelchair=0)


def test_van_waits_until_the_rider_is_ready() -> None:
    inst = Instance(problem([rider("a", 1, 3, earliest=500, latest=600)]))
    assert earliest_times(inst, 0, (0, 1)) == [500, 620]


def test_late_arrival_is_not_allowed() -> None:
    inst = Instance(problem([rider("a", 1, 3, latest=100, arrive_by=179)]))
    assert earliest_times(inst, 0, (0, 1)) is None


def test_ride_limit_moves_the_pickup_later_instead_of_failing() -> None:
    # Rider b keeps the van waiting at corner 2, so a must be picked up later.
    riders = [
        rider("a", 1, 3, max_ride=200),
        rider("b", 2, 4, earliest=900, latest=1000),
    ]
    inst = Instance(problem(riders))
    times = earliest_times(inst, 0, (0, 2, 1, 3))
    assert times is not None
    assert times[2] - times[0] <= 200


def test_ride_that_is_too_long_even_without_waiting_fails() -> None:
    inst = Instance(problem([rider("a", 0, 5, max_ride=299)]))
    assert earliest_times(inst, 0, (0, 1)) is None


def test_seats_and_wheelchair_places_limit_who_is_on_board() -> None:
    riders = [rider("a", 1, 3, party=3), rider("b", 2, 4, party=2)]
    inst = Instance(problem(riders, [van(seats=4)]))
    assert earliest_times(inst, 0, (0, 2, 1, 3)) is None
    assert earliest_times(inst, 0, (0, 1, 2, 3)) is not None
    chairs = [rider("a", 1, 3, wheelchair=True), rider("b", 2, 4, wheelchair=True)]
    inst = Instance(problem(chairs))
    assert earliest_times(inst, 0, (0, 2, 1, 3)) is None


def test_van_must_be_back_before_its_shift_ends() -> None:
    inst = Instance(problem([rider("a", 1, 3)], [van(shift_end=359)]))
    assert earliest_times(inst, 0, (0, 1)) is None
    inst = Instance(problem([rider("a", 1, 3)], [van(shift_end=360)]))
    assert earliest_times(inst, 0, (0, 1)) is not None


def test_timetable_leaves_as_late_as_the_next_stop_allows() -> None:
    inst = Instance(problem([rider("a", 1, 3, earliest=0, latest=800, arrive_by=1000)]))
    table = timetable(inst, 0, (0, 1))
    assert table is not None
    assert table.times == [0 + 60, 180]
    riders = [rider("a", 1, 3), rider("b", 2, 4, earliest=900, latest=1000)]
    table = timetable(Instance(problem(riders)), 0, (0, 2, 1, 3))
    assert table is not None
    assert table.times[0] == 900 - 60  # picked up just in time, not at 60
    assert table.leave == table.times[0] - 60


def test_drive_time_includes_the_way_out_and_back() -> None:
    inst = Instance(problem([rider("a", 1, 3)]))
    assert drive_seconds(inst, 0, (0, 1)) == 60 + 120 + 180
    assert drive_seconds(inst, 0, ()) == 0


def test_earliest_times_agree_with_trying_every_time() -> None:
    """The fast timing must say yes exactly when some choice of times works."""
    rng = random.Random(3)
    horizon = 14
    town = line_town(4, block_s=1)
    checked = {True: 0, False: 0}
    for _ in range(600):
        riders = []
        for name in "ab":
            pickup, dropoff = rng.sample(range(4), 2)
            earliest = rng.randrange(4)
            riders.append(
                rider(
                    name,
                    pickup,
                    dropoff,
                    earliest=earliest,
                    latest=earliest + rng.randrange(3, 9),
                    arrive_by=rng.randrange(9, horizon + 1),
                    max_ride=rng.randrange(2, 11),
                )
            )
        vans = [van(shift_start=rng.randrange(2), shift_end=rng.randrange(13, 22))]
        inst = Instance(problem(riders, vans, town, ONE_SECOND))
        seq = rng.choice([(0, 1, 2, 3), (0, 2, 1, 3), (0, 2, 3, 1)])

        def works(
            times: tuple[int, ...], inst: Instance = inst, seq: tuple[int, ...] = seq
        ) -> bool:
            at, free = inst.start[0], inst.shift_start[0]
            picked: dict[int, int] = {}
            for code, t in zip(seq, times, strict=True):
                if t < free + inst.travel[at][inst.node[code]]:
                    return False
                if not inst.early[code] <= t <= inst.late[code]:
                    return False
                if code % 2 == 0:
                    picked[code // 2] = t + inst.service[code]
                elif t - picked[code // 2] > inst.max_ride[code // 2]:
                    return False
                at, free = inst.node[code], t + inst.service[code]
            return free + inst.travel[at][inst.start[0]] <= inst.shift_end[0]

        every = [c for c in itertools.combinations(range(horizon), 4) if works(c)]
        got = earliest_times(inst, 0, seq)
        assert (got is not None) == bool(every), (riders, vans, seq)
        if got is not None:
            assert got == [min(column) for column in zip(*every, strict=True)]
        checked[got is not None] += 1
    assert min(checked.values()) > 40
