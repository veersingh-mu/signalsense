"""The live run, kept in session state so it survives page changes."""
import time
import uuid

import streamlit as st

from engine import config as C
from engine.demand import generate
from engine.predictor import Forecaster, best_control
from engine.controllers import AdaptiveController, FixedController
from engine.runner import make_junction
from engine.sumo_adapter import SumoError


SUMO_NOTICE = "SUMO is not responding, so this run uses the built-in simulator."


def junctions(simulator, scenario, demand, seed):
    controllers = FixedController(), AdaptiveController(Forecaster(best_control()))
    return [make_junction(simulator, scenario, demand, c, seed) for c in controllers]


def new_run(scenario: C.Scenario, seed=C.DEFAULT_SEED, duration=C.DEFAULT_DURATION, running=False, speed=None, demo=False,
            simulator=None):
    demand = generate(scenario, seed, duration)
    old = st.session_state.get("run", {})
    for name in ("fixed", "adaptive"):
        if hasattr(old.get(name), "close"):
            old[name].close()
    simulator, notice = simulator or old.get("simulator", "builtin"), None
    try:
        fixed, adaptive = junctions(simulator, scenario, demand, seed)
    except SumoError:
        simulator, notice = "builtin", SUMO_NOTICE
        fixed, adaptive = junctions(simulator, scenario, demand, seed)
    run = {
        "id": uuid.uuid4().hex, "scenario": scenario, "seed": seed, "duration": duration,
        "fixed": fixed, "adaptive": adaptive, "simulator": simulator, "notice": notice,
        "running": running, "speed": speed or old.get("speed", 1), "last": 0.0,
        "demo": {"caption": "Same traffic, two controllers."} if demo else None,
        "noise": scenario.sensor_noise,
    }
    run["frames"] = [frame(run)]
    st.session_state.run = run
    return run


def frame(run):
    return {"t": run["fixed"].t, "fixed": run["fixed"].snapshot(), "adaptive": run["adaptive"].snapshot()}


def current():
    return st.session_state.get("run") or new_run(C.SCENARIOS[C.DEFAULT_SCENARIO])


def pause():
    if "run" in st.session_state:
        st.session_state.run["running"] = False


def finished(run):
    return run["fixed"].t >= run["duration"]


def advance(run):
    """Move the run forward. If SUMO fails, restart the same run in the built-in simulator."""
    try:
        _advance(run)
    except SumoError:
        fresh = new_run(run["scenario"], run["seed"], run["duration"], running=True, speed=run["speed"],
                        demo=bool(run["demo"]), simulator="builtin")
        set_noise(fresh, run["noise"])
        fresh["notice"] = SUMO_NOTICE + " It has restarted from the beginning."


def _advance(run):
    """Called on every refresh; button clicks must not add extra simulated time."""
    now = time.monotonic()
    if not run["running"] or now - run["last"] < 0.8:
        return
    run["last"], run["frames"] = now, []
    for _ in range(run["speed"]):
        if finished(run) or not run["running"]:
            break
        if run["demo"]:
            demo_before(run)
        run["fixed"].step()
        run["adaptive"].step()
        run["frames"].append(frame(run))
        if run["demo"]:
            demo_after(run)
    run["frames"] = run["frames"] or [frame(run)]
    if finished(run):
        run["running"] = False


def set_noise(run, share):
    """Count error on the adaptive junction. Fixed timing does not use sensors."""
    run["noise"] = run["adaptive"].sensors.noise = share


def dispatch(run, approach):
    run["fixed"].add_ambulance(approach)
    run["adaptive"].add_ambulance(approach)


# ---- guided demo: driven by simulation time, captions built from the live run ----
def demo_before(run):
    t = run["fixed"].t
    if t == 300:
        dispatch(run, 2)
        run["demo"]["caption"] = "An ambulance is arriving from the South at both junctions."
    if t == 390:
        run["adaptive"].fail_sensor(1)


def demo_after(run):
    fixed, adaptive, demo = run["fixed"], run["adaptive"], run["demo"]
    t = fixed.t
    if t == 180:
        q = [sum(j.queue_pcu(a) for a in range(4)) for j in (fixed, adaptive)]
        demo["caption"] = f"After 3 minutes, {q[0]:.0f} PCU are queued under fixed timing and {q[1]:.0f} PCU under SignalSense."
    if 300 < t < 390:
        amb = [next((v for v in j.vehicles if v.kind == "ambulance"), None) for j in (fixed, adaptive)]
        if amb[1] and amb[1].released_at is not None:
            other = (f"It waited {amb[0].waited} s under fixed timing." if amb[0].released_at is not None
                     else f"Under fixed timing it is still queued, after {amb[0].waited} s stopped.")
            demo["caption"] = f"SignalSense cleared the ambulance after {amb[1].waited} s stopped. {other}"
    if t == 391:
        demo["caption"] = "The East sensor failed. East now gets fixed timing, and the other roads stay adaptive."
    if t == 451:
        demo["caption"] = f"The East sensor is back. SignalSense waits for {C.SENSOR_RECOVERY} s of healthy data."
    if t > 451 and adaptive.controller.mode != "fallback" and "is back" in demo["caption"]:
        demo["caption"] = "Data is healthy again, so adaptive control has resumed on East."
    if t == 480:
        a, b = fixed.metrics().avg_wait, adaptive.metrics().avg_wait
        demo["caption"] = f"Average wait so far: {a:.1f} s with fixed timing, {b:.1f} s with SignalSense."
        demo["done"] = True
        run["running"] = False
