from itertools import pairwise

from vanplanner.town import PLACE_SPOTS, Town, build_town


def test_same_seed_same_town() -> None:
    a, b = build_town(7), build_town(7)
    assert a.coords == b.coords
    assert a.streets == b.streets


def test_different_seed_different_town() -> None:
    assert build_town(7).coords != build_town(8).coords


def test_every_corner_can_reach_every_other() -> None:
    for seed in range(12):
        town = build_town(seed)
        n = len(town.coords)
        assert all(town.seconds(a, b) < 10**8 for a in range(n) for b in range(n))


def test_travel_times_obey_the_triangle_inequality() -> None:
    town = build_town(7)
    nodes = range(0, len(town.coords), 5)
    for a in nodes:
        for b in nodes:
            for c in nodes:
                assert town.seconds(a, c) <= town.seconds(a, b) + town.seconds(b, c)


def test_one_way_streets_make_some_trips_uneven() -> None:
    town = build_town(7)
    n = len(town.coords)
    assert any(s.oneway for s in town.streets)
    assert any(town.seconds(a, b) != town.seconds(b, a) for a in range(n) for b in range(n))


def test_main_roads_are_faster_than_side_streets() -> None:
    town = build_town(7)

    def speed(main: bool) -> float:
        picked = [s for s in town.streets if s.main == main]
        return sum(town.length_m(s.a, s.b) / s.seconds for s in picked) / len(picked)

    assert speed(True) > 1.5 * speed(False)


def test_path_is_made_of_real_streets_and_adds_up() -> None:
    town = build_town(7)
    edges = {(s.a, s.b): s.seconds for s in town.streets}
    edges |= {(s.b, s.a): s.seconds for s in town.streets if not s.oneway}
    path = town.path(0, len(town.coords) - 1)
    assert path[0] == 0 and path[-1] == len(town.coords) - 1
    total = sum(edges[(a, b)] for a, b in pairwise(path))
    assert total == town.seconds(0, len(town.coords) - 1)


def test_named_places_are_distinct_corners() -> None:
    town: Town = build_town(7)
    assert set(town.places) == set(PLACE_SPOTS)
    assert len(set(town.places.values())) == len(town.places)
