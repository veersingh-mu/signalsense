"""Noisy, missing, jumping, stuck and stale readings, and what the controller does about them."""
import pytest

from engine import config as C
from engine.demand import generate
from engine.runner import make_controller, run
from engine.sensing import DEGRADED, FALLBACK, NORMAL, QualityMonitor, Reading
from engine.simulator import Junction


def build(scenario="peak", seed=101, kind="adaptive", noise=None):
    s = C.SCENARIOS[scenario]
    j = Junction(s, generate(s, seed), make_controller(kind, s))
    if noise is not None:
        j.sensors.noise = noise
    return j


def feed(readings, green=0, ok=True):
    q = QualityMonitor()
    for t, value in enumerate(readings):
        q.update(t, None if value is None else Reading(t, value, 0.0), ok, green)
    return q


def test_score_falls_with_each_kind_of_bad_data():
    assert feed([5.0] * 20).score == 1 and feed([5.0] * 20).mode == NORMAL
    assert feed([5.0, None, 5.0, 5.0] * 5).score == pytest.approx(0.75)                 # missing
    assert feed([5.0, 5.0, 5.0, 25.0] * 5).score < C.QUALITY_NORMAL                      # impossible jumps
    assert feed([5.0] * (C.STUCK_AFTER_S + 2), green=30).score == 0                      # stuck while it should discharge
    assert feed([5.0] * 60, green=0).score == 1                                          # a steady queue at red is fine
    assert feed([5.0] * 20 + [None] * (C.STALE_AFTER_S + 1)).score == 0                  # too old
    assert feed([5.0] * 20, ok=False).score == 0                                         # reported fault


def test_modes_follow_the_score():
    assert feed([5.0, None, 5.0] * 7).mode == DEGRADED
    assert feed([5.0, None, None] * 7).mode == FALLBACK


@pytest.mark.parametrize("scenario", ["low", "peak", "unbalanced", "mixed"])
def test_perfect_sensors_never_raise_an_alarm(scenario):
    j = build(scenario)
    while j.t < j.duration:
        j.step()
        assert j.controller.modes == [NORMAL] * 4


@pytest.mark.parametrize("noise", [0.1, 0.35])
def test_noise_slider_means_average_count_error(noise):
    errors = []
    for seed in range(101, 107):
        j = build(seed=seed, noise=noise)
        while j.t < j.duration:
            j.step()
            errors += [abs(r.queue / j.queue_pcu(a) - 1) for a, r in enumerate(j.readings) if r and j.queue_pcu(a)]
    assert sum(errors) / len(errors) == pytest.approx(noise, rel=0.1)


def test_only_the_failed_approach_goes_to_fixed_timing():
    j = build()
    j.set_sensor_ok(1, False)
    greens, start = [], 0
    while j.t < j.duration:
        phase, light = j.phase, j.light
        j.step()
        assert j.controller.modes == [NORMAL, FALLBACK, NORMAL, NORMAL]
        if light == "green" and (j.phase, j.light) != (phase, light):
            greens.append((phase, j.t - start))
        if j.light == "green" and light != "green":
            start = j.t
    east = [s for p, s in greens if p == 1]
    assert len(east) >= 4 and set(east) == {C.FIXED_GREEN_S}
    assert len({s for p, s in greens if p in (0, 2, 3)}) > 3, "healthy approaches still adapt"


def test_failed_approach_is_never_forgotten():
    j = build("unbalanced")
    j.set_sensor_ok(3, False)
    while j.t < j.duration:
        j.step()
        if j.phase != 3:
            assert j.t - j.last_green_end[3] <= C.FIXED_RED_S + C.MAX_GREEN + C.PED_PHASE_S


def test_all_failed_runs_the_fixed_plan():
    j = build()
    for a in range(4):
        j.set_sensor_ok(a, False)
    order = []
    while j.t < j.duration:
        j.step()
        if j.light == "green" and (not order or order[-1] != j.phase):
            order.append(j.phase)
    assert all((b - a) % 5 == 1 for a, b in zip(order, order[1:]))


def test_ambulance_still_gets_priority_while_another_sensor_is_down():
    j = build()
    j.set_sensor_ok(1, False)
    while j.t < 300:
        j.step()
    j.add_ambulance(2)
    while j.t < 400:
        j.step()
    amb = next(v for v in j.vehicles if v.kind == "ambulance")
    assert amb.released_at is not None and any(d.trigger == "emergency" for d in j.decisions)


def test_noise_is_the_same_for_every_controller():
    seen = []
    for kind in ("adaptive", C.NO_FALLBACK):
        j = build("noisy", kind=kind)
        for _ in range(100):
            j.step()
        seen.append(j.sensors.drift)
    assert seen[0] == seen[1]


def test_fallback_helps_when_a_sensor_dies():
    s = C.SCENARIOS["sensor_failure"]
    wait = {k: sum(run(s, k, seed).metrics.avg_wait for seed in range(101, 111)) for k in ("adaptive", C.NO_FALLBACK)}
    assert wait["adaptive"] < wait[C.NO_FALLBACK]
