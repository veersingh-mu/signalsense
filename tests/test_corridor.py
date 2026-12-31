"""Three linked junctions: same traffic, safe signals, a real green wave, and no forgotten side road."""
import pytest

from engine import config as C
from engine import sumo_adapter
from engine.corridor import E, N, S, W, Corridor, make_corridor, make_trips, next_stop
from engine.controllers import CoordinatedController

needs_sumo = pytest.mark.skipif(not sumo_adapter.available(), reason="SUMO is not installed")


def test_vehicles_go_to_the_right_neighbour():
    assert next_stop(0, W, "straight") == (1, W) and next_stop(2, W, "straight") is None
    assert next_stop(1, E, "straight") == (0, E) and next_stop(0, E, "straight") is None
    assert next_stop(1, N, "left") == (2, W) and next_stop(1, N, "right") == (0, E) and next_stop(1, N, "straight") is None


def test_every_mode_gets_the_same_traffic():
    assert make_trips(5) == make_trips(5) != make_trips(6)
    peds = [[p for j in Corridor(m, 101).junctions for p in j.demand.pedestrians] for m in C.CORRIDOR_MODES]
    assert peds[0] == peds[1] == peds[2]


@pytest.mark.parametrize("simulator", ["builtin", pytest.param("sumo", marks=needs_sumo)])
@pytest.mark.parametrize("mode", list(C.CORRIDOR_MODES))
def test_signals_are_safe_and_everyone_gets_through(mode, simulator):
    c = make_corridor(mode, 101, simulator, duration=300)
    lit = [[] for _ in c.junctions]
    while not c.finished:
        before = [(j.phase, j.light) for j in c.junctions]
        c.step()
        for j, (phase, light), seen in zip(c.junctions, before, lit):
            assert all(v.approach == phase and light in ("green", "amber") for v in j.released_now)
            if not seen or seen[-1][0] != (phase, light):
                seen.append([(phase, light), 0])
            seen[-1][1] += 1
    for seen in lit:
        for ((p, light), n), ((q, after), _) in zip(seen, seen[1:]):
            assert (light, after) in {("green", "amber"), ("amber", "all_red"), ("all_red", "green")} or (p == C.PED and after == "all_red")
            assert light != "green" or n >= C.MIN_GREEN
            assert light != "amber" or n == C.AMBER_S
            assert light != "all_red" or n == C.ALL_RED_S
    for trip in c.trips:
        assert trip.end is not None and [k for k, *_ in trip.passed] == [k for k, *_ in trip.legs()]
    if simulator == "sumo":
        c.close()
        assert c.collisions == 0


def test_boost_comes_only_when_a_platoon_is_due():
    c = Corridor("adaptive_coordinated", 101)
    ctrl = c.junctions[1].controller
    assert isinstance(ctrl, CoordinatedController)
    ctrl.announce(W, 30, 6.0)
    seen = {}
    while c.t < 60:
        t = c.t
        c.junctions[1].step()
        c.t += 1
        seen[t] = ctrl.boost[W]
    early, late = C.PLATOON_WINDOW_S
    assert [t for t, b in seen.items() if b > 0] == list(range(30 - late, 30 - early + 1))


def test_coordination_never_overrides_the_wait_limits():
    c = Corridor("adaptive_coordinated", 103)
    while c.t < C.DEFAULT_DURATION:
        for j in c.junctions:
            j.controller.announce(W, c.t + 5, 20.0)      # a platoon that never ends
        c.step()
        for j in c.junctions:
            for a in (N, S):
                if j.controller.queue[a] and j.phase != a:
                    assert j.t - j.last_green_end[a] <= C.STARVATION_LIMIT + 3 * (C.MAX_GREEN + C.PED_PHASE_S)
            assert j.longest_ped_wait() <= C.PED_WAIT_LIMIT + C.MAX_GREEN + 10


def test_coordination_shortens_the_trip():
    rows = {m: [make_corridor(m, seed).run().row() for seed in range(101, 107)] for m in ("adaptive_independent", "adaptive_coordinated")}
    for measure in ("travel_time_s", "stops"):
        alone, linked = (sum(r[measure] for r in rows[m]) for m in rows)
        assert linked < alone
