"""Crosswalk queues, people crossing beside through traffic, and turning vehicles giving way."""
import pytest

from engine import config as C
from engine.demand import generate
from engine.runner import make_controller, run
from engine.simulator import Junction


def build(kind="adaptive", scenario="school", seed=101):
    s = C.SCENARIOS[scenario]
    return Junction(s, generate(s, seed), make_controller(kind, s))


def test_each_scenario_sends_people_to_its_own_crosswalks():
    j = build()
    while j.t < j.duration:
        j.step()
        assert sum(j.crosswalk_queue(c) for c in range(4)) == len(j.waiting_peds)
    share = sum(p.crosswalk == 1 for p in j.pedestrians) / len(j.pedestrians)
    assert share == pytest.approx(0.55, abs=0.08)


@pytest.mark.parametrize("kind", ["fixed", "tuned", "adaptive"])
@pytest.mark.parametrize("scenario", ["school", "mixed", "sensor_failure"])
def test_no_vehicle_is_sent_into_people(kind, scenario):
    """Nobody is on the entry crosswalk or the one straight ahead, and turning lanes are clear first."""
    j, crossed = build(kind, scenario), 0
    while j.t < j.duration:
        if j.t == 400:
            j.add_ambulance(2)
        j.step()
        now = j.t - 1
        crossed += sum(j.stepped_off)
        for v in j.released_now:
            arm = (v.approach + C.EXIT_AFTER[v.turn]) % 4
            for p in j.pedestrians:
                if p.served_at is None or now - p.served_at >= C.PED_CROSS_S or p.served_at > now:
                    continue
                assert p.crosswalk != v.approach
                if p.crosswalk == arm:
                    assert v.turn != "straight" and now - p.served_at >= C.TURN_YIELD_S
    assert crossed > 20 and j.yield_s > 0


def test_people_only_walk_on_their_own_signal():
    j = build()
    while j.t < j.duration:
        phase, light = j.phase, j.light
        j.step()
        for c, n in enumerate(j.stepped_off):
            assert not n or (light == "green" and (phase == C.PED or (c - phase) % 2 == 1))


def test_long_pedestrian_wait_forces_a_walk_phase():
    j = build(scenario="mixed")
    while j.t < j.duration:
        waited, green, vehicles = j.longest_ped_wait(), j.elapsed, j.phase != C.PED and j.light == "green"
        before = len(j.decisions)
        j.step()
        if vehicles and waited > C.PED_WAIT_LIMIT and green > C.GUARD_MIN_GREEN + C.PED_CROSS_S:
            pytest.fail(f"pedestrians left waiting {waited} s at {j.t}")
        for d in j.decisions[before:]:
            assert d.trigger != "pedestrian" or d.to_phase == "Pedestrians"


@pytest.mark.parametrize("scenario", ["peak", "mixed", "school"])
def test_adaptive_is_fair_to_vehicles_and_pedestrians(scenario):
    s = C.SCENARIOS[scenario]
    mean = {k: [sum(x) / 10 for x in zip(*((m.avg_wait, m.ped_wait) for m in (run(s, k, seed).metrics for seed in range(101, 111))))]
            for k in ("fixed", "adaptive")}
    assert mean["adaptive"][0] < mean["fixed"][0] and mean["adaptive"][1] < mean["fixed"][1]
