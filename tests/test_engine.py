import json

import pytest

from engine import config as C
from engine.controllers import Choice
from engine.demand import generate
from engine.runner import make_controller, run
from engine.simulator import Junction

KINDS = list(C.CONTROLLERS)


def build(kind="adaptive", scenario="peak", seed=101, duration=900):
    s = C.SCENARIOS[scenario]
    return Junction(s, generate(s, seed, duration), make_controller(kind, s))


def lights(j):
    """(phase, light) in force during the step about to run."""
    return j.phase, j.light


def intervals(j, events=None):
    """Run to the end; return [(phase, light, seconds, end_time)] for completed lights."""
    out, current, length = [], None, 0
    while j.t < j.duration:
        if events and j.t in events:
            events[j.t](j)
        now = lights(j)
        if now != current:
            if current:
                out.append((*current, length, j.t))
            current, length = now, 0
        length += 1
        j.step()
    return out


def test_seed_is_repeatable():
    s = C.SCENARIOS["peak"]
    assert generate(s, 5) == generate(s, 5)
    assert generate(s, 5) != generate(s, 6)


@pytest.mark.parametrize("kind", KINDS)
def test_vehicles_are_conserved_and_only_released_on_their_green(kind):
    j = build(kind)
    j.add_ambulance(2)
    while j.t < j.duration:
        phase, light = lights(j)
        j.step()
        for v in j.released_now:
            assert light == "green" and phase == v.approach, "released against the signal"
        assert len({v.approach for v in j.released_now}) <= 1
        queued = sum(len(j.lane_vehicles(a)) for a in range(4))
        exited = sum(v.state == "exited" for v in j.vehicles)
        assert len(j.vehicles) == queued + sum(map(len, j.backlog)) + len(j.crossing) + exited


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("scenario", ["peak", "mixed", "sensor_failure"])
def test_clearance_and_minimum_green(kind, scenario):
    events = {200: lambda j: j.add_ambulance(1), 420: lambda j: j.add_ambulance(3)}
    seq = intervals(build(kind, scenario), events)
    assert len(seq) > 10
    for (phase, light, secs, _), (nphase, nlight, *_rest) in zip(seq, seq[1:]):
        if light == "green" and phase != C.PED:
            assert secs >= C.MIN_GREEN and nlight == "amber" and nphase == phase
        elif light == "green":
            assert secs == C.PED_PHASE_S and nlight == "all_red"
        elif light == "amber":
            assert secs == C.AMBER_S and nlight == "all_red"
        else:
            assert secs == C.ALL_RED_S and nlight == "green" and nphase != phase


def test_box_is_empty_before_a_conflicting_green():
    j = build()
    while j.t < j.duration:
        j.step()
        assert not (j.light == "green" and any(
            v.approach != j.phase and j.t - v.released_at < C.CROSSING_S for v in j.crossing))


def test_identical_arrivals_for_every_controller():
    seen = []
    for kind in KINDS:
        j = build(kind)
        while j.t < j.duration:
            j.step()
        seen.append(([(v.arrived_at, v.approach, v.kind, v.turn) for v in j.vehicles],
                     [p.arrived_at for p in j.pedestrians]))
    assert seen[0] == seen[1] == seen[2]


def test_sensor_failure_falls_back_then_recovers():
    j = build(scenario="unbalanced")
    while j.t < 100:
        j.step()
    assert j.controller.mode == "adaptive"
    j.fail_sensor(1, 60)
    modes = {}
    while j.t < 200:
        t = j.t
        j.step()
        modes[t] = j.controller.mode
    assert all(modes[t] == "fallback" for t in range(100, 170))
    assert modes[170] == "adaptive"
    assert [d.trigger for d in j.decisions if d.from_phase == d.to_phase] == ["fallback", "fallback"]


def test_set_sensor_ok():
    j = build()
    j.set_sensor_ok(0, False)
    j.step()
    assert j.controller.mode == "fallback"
    j.set_sensor_ok(0, True)
    for _ in range(C.SENSOR_RECOVERY + 1):
        j.step()
    assert j.controller.mode == "adaptive"


@pytest.mark.parametrize("approach", range(4))
def test_ambulance_is_served_with_priority(approach):
    j = build()
    while j.t < 300:
        j.step()
    j.add_ambulance(approach)
    while j.t < 480:
        j.step()
    amb = next(v for v in j.vehicles if v.kind == "ambulance")
    assert amb.released_at is not None


def test_guard_triggers_fire():
    triggers = set()
    for scenario in ("peak", "mixed", "unbalanced"):
        for seed in (101, 102, 103):
            j = build(scenario=scenario, seed=seed)
            while j.t < j.duration:
                j.step()
            triggers |= {d.trigger for d in j.decisions}
    assert {"pedestrian", "gap_out"} <= triggers


def test_fairness_guard_serves_the_most_neglected_approach():
    j = build()
    while j.t < 250:
        j.step()
    while not (j.light == "green" and j.phase < 4 and j.elapsed >= C.GUARD_MIN_GREEN):
        j.step()
    others = [a for a in range(4) if a != j.phase and j.queue_pcu(a) > 0]
    j.waiting_peds = []
    j.last_green_end = [j.t] * 5
    j.last_green_end[others[0]] = j.t - C.STARVATION_LIMIT
    choice = j.controller.decide(j)
    assert isinstance(choice, Choice) and (choice.phase, choice.trigger) == (others[0], "fairness")


def test_queued_vehicles_count_in_average_wait():
    j = build("fixed", "unbalanced")
    while j.t < j.duration:
        j.step()
    queued = [v for v in j.vehicles if v.released_at is None]
    assert queued
    assert j.metrics().avg_wait == pytest.approx(sum(v.waited for v in j.vehicles) / len(j.vehicles))


def test_snapshot_is_json_safe_and_decisions_explain():
    j = build()
    while j.t < 300:
        j.step()
        json.dumps(j.snapshot(), allow_nan=False)
    assert j.decisions and all(d.reason.endswith(".") and len(d.scores) == 5 for d in j.decisions)


@pytest.mark.parametrize("forecast", ["ewma", "ml"])
@pytest.mark.parametrize("scenario", ["low", "peak", "unbalanced", "mixed"])
def test_adaptive_beats_fixed(scenario, forecast):
    s = C.SCENARIOS[scenario]
    mean = {k: sum(run(s, k, seed, forecast=forecast).metrics.avg_wait for seed in range(101, 106)) / 5 for k in ("fixed", "adaptive")}
    assert mean["adaptive"] < mean["fixed"]
