"""SUMO adapter checks. Skipped where SUMO is not installed."""
import json

import pytest

from engine import config as C
from engine import sumo_adapter
from engine.demand import generate
from engine.runner import make_controller, run
from engine.sumo_adapter import SumoError, SumoJunction
from views import state

needs_sumo = pytest.mark.skipif(not sumo_adapter.available(), reason="SUMO is not installed")


def build(kind="adaptive", scenario="peak", seed=101, duration=900):
    s = C.SCENARIOS[scenario]
    return SumoJunction(s, generate(s, seed, duration), make_controller(kind, s), seed)


@needs_sumo
@pytest.mark.parametrize("kind", ["fixed", "adaptive"])
def test_vehicles_obey_signals_and_are_conserved(kind):
    j = build(kind)
    while j.t < j.duration:
        if j.t == 300:
            j.add_ambulance(2)
        phase, light = j.phase, j.light
        j.step()
        # A vehicle too close to stop may pass on amber, as on a real road
        assert all(v.approach == phase and light in ("green", "amber") for v in j.released_now)
        queued = sum(len(j.lane_vehicles(a)) for a in range(4))
        exited = sum(v.state == "exited" for v in j.vehicles)
        assert len(j.vehicles) == queued + sum(map(len, j.backlog)) + len(j.crossing) + exited
        json.dumps(j.snapshot(), allow_nan=False)
    assert j.collisions == 0 and j.released > 300
    assert next(v for v in j.vehicles if v.kind == "ambulance").released_at is not None
    assert not j.close.alive, "SUMO should close when the run ends"


@needs_sumo
def test_two_runs_can_be_live_together_and_repeat_exactly():
    a, b = build(duration=200), build(duration=200)
    while a.t < 200:
        a.step()
        b.step()
    assert a.metrics() == b.metrics() and a.released > 0


@needs_sumo
def test_sensor_failure_falls_back_in_sumo():
    j = build(duration=120)
    while j.t < 40:
        j.step()
    j.fail_sensor(1, 30)
    j.step()
    assert j.controller.mode == "fallback"
    j.close()


@needs_sumo
@pytest.mark.parametrize("scenario", ["low", "peak", "unbalanced", "mixed"])
def test_adaptive_beats_fixed_in_sumo(scenario):
    s = C.SCENARIOS[scenario]
    mean = {k: sum(run(s, k, seed, simulator="sumo").metrics.avg_wait for seed in (101, 102, 103)) / 3
            for k in ("fixed", "adaptive")}
    assert mean["adaptive"] < mean["fixed"]


@pytest.fixture
def session(monkeypatch):
    class Session(dict):
        __getattr__, __setattr__ = dict.__getitem__, dict.__setitem__
    monkeypatch.setattr(state.st, "session_state", Session())


def test_app_uses_built_in_simulator_when_sumo_cannot_start(session, monkeypatch):
    def broken(*_, **__):
        raise SumoError("no SUMO")
    monkeypatch.setattr(sumo_adapter, "SumoJunction", broken)
    result = state.new_run(C.SCENARIOS["peak"], simulator="sumo")
    assert result["simulator"] == "builtin" and "built-in" in result["notice"]


@needs_sumo
def test_app_recovers_when_sumo_dies_mid_run(session):
    first = state.new_run(C.SCENARIOS["peak"], simulator="sumo", running=True)
    assert first["simulator"] == "sumo"
    state.advance(first)
    first["fixed"].sumo._process.kill()
    first["fixed"].sumo._process.wait()
    first["last"] = -10 ** 9
    state.advance(first)
    second = state.current()
    assert second["simulator"] == "builtin" and second["running"] and second["notice"]
    assert not first["adaptive"].close.alive
    state.advance(second)
    assert second["fixed"].t > 0


def test_sumo_that_cannot_start_is_not_offered(monkeypatch, tmp_path):
    pytest.importorskip("traci")
    broken = tmp_path / "sumo.exe"
    broken.write_bytes(b"not a program")
    monkeypatch.setattr(sumo_adapter, "sumo_binary", lambda: str(broken))
    sumo_adapter.available.cache_clear()
    try:
        assert not sumo_adapter.available()
    finally:
        sumo_adapter.available.cache_clear()
