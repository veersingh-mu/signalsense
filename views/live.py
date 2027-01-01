import time

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components import hero_fan, junction_view, live_chart, panel
from engine import config as C
from engine import sumo_adapter
from engine.explain import RULES, log_rows
from services import external
from views import state, ui

HEADLINE = "Two signals, the\u00a0same traffic."
SIMULATORS = {"builtin": "Built-in simulator", "sumo": "SUMO via TraCI"}
BADGES = {"normal": ("gray", ":material/check_circle:"), "degraded": ("gray", ":material/warning:"), "fallback": ("gray", ":material/sensors_off:")}
STATUS = {"adaptive": "Adaptive", "emergency": "Emergency priority", "fallback": "Sensor fallback", "operator": "Operator override"}


def set_running(value):
    state.current()["running"] = value


def reset():
    run = state.current()
    state.new_run(run["scenario"], run["seed"], run["duration"])


def run_again():
    run = state.current()
    state.new_run(run["scenario"], run["seed"], run["duration"], running=True)


def pick_scenario():
    chosen = st.session_state.live_scenario
    if chosen in C.SCENARIOS:
        state.new_run(C.SCENARIOS[chosen])
    elif "custom" in st.session_state:
        state.new_run(**st.session_state.custom)


def pick_simulator():
    run = state.current()
    state.new_run(run["scenario"], run["seed"], run["duration"], simulator=st.session_state.live_simulator)


def pick_speed():
    if st.session_state.live_speed:
        state.current()["speed"] = st.session_state.live_speed


def start_demo():
    state.new_run(C.SCENARIOS["unbalanced"], 101, running=True, speed=5, demo=True)
    st.session_state.live_scenario = "unbalanced"
    st.session_state.live_speed = 5


def pick_noise():
    state.set_noise(state.current(), st.session_state.live_noise / 100)


def sensors(run):
    """How far the controller trusts each approach's count, and what it does about it."""
    ctrl = run["adaptive"].controller
    with st.container(key="panel_sensors"):
        head, slide = ui.grid("inset_sensors", 6, 6)
        head.subheader("Sensor health", anchor=False)
        head.caption("Normal uses the count. Degraded blends it with its recent average. Fallback gives that road fixed timing.")
        st.session_state.live_noise = round(run["noise"] * 100)
        slide.slider("Sensor noise (average count error)", 0, 50, step=5, format="%d%%", key="live_noise", on_change=pick_noise,
                     disabled=state.finished(run))
        for col, name, q, mode in zip(ui.grid("inset_badges", 3, 3, 3, 3), C.APPROACHES, ctrl.quality, ctrl.modes):
            colour, icon = BADGES[mode]
            col.markdown(f"**{name}**")
            col.badge(f"{mode.capitalize()} {q.score:.2f}", icon=icon, color=colour)


def force():
    run = state.current()
    run["adaptive"].override(st.session_state.force_phase, st.session_state.force_seconds)


def operator(run):
    """A person can always take the signal. Amber, all-red and minimum green still apply."""
    j, done = run["adaptive"], state.finished(run)
    with st.container(key="panel_operator"):
        st.subheader("Operator override", anchor=False)
        phase, seconds, go, stop = ui.grid("inset_operator", 3, 3, 3, 3, vertical_alignment="bottom")
        phase.selectbox("Phase", range(5), format_func=C.PHASES.__getitem__, key="force_phase", disabled=done)
        seconds.number_input("Green (s)", C.MIN_GREEN, 120, 30, 5, key="force_seconds", disabled=done)
        go.button("Force phase", on_click=force, disabled=done, width="stretch")
        stop.button("Release", on_click=j.release, disabled=not j.forced, width="stretch")
        if j.forced:
            left = j.hold_left()
            name = C.PHASES[j.forced["phase"]]
            st.caption(f"{name} is held for {left} more s." if left is not None else f"Changing to {name} after minimum green, amber and all-red.")
        else:
            st.caption("Applies to SignalSense only. It always goes through amber and all-red, and is written to the log. "
                       "It also outranks ambulance priority. Pedestrians get at least 20 s.")


def last_decision(d):
    """The numbers and the rule behind the latest change."""
    st.markdown(f"**At {d.t} s, {d.to_phase} was chosen. Rule: {d.rule}.**")
    ui.small_table([{"Phase": p, "a × Q": q, "b × W": w, "c × P": c, "S": s} for (p, s), (q, w, c) in zip(d.scores.items(), d.terms)])
    if d.counterfactual:
        st.markdown(d.counterfactual)


def place_line(name):
    weather, air, road = external.weather(name), external.air_quality(name), external.road_speed(name)
    parts = [f"{weather['temperature']:.0f} °C, {weather['rain']:.1f} mm rain" if weather else "Weather: unavailable",
             f"PM2.5 {air['pm2_5']:.0f} µg/m³, PM10 {air['pm10']:.0f} µg/m³" if air else "Air quality: unavailable"]
    if road:
        parts.append(f"road speed {road['current']:.0f} of {road['free']:.0f} km/h")
    st.caption(f"{name} now: {'; '.join(parts)}. Location sets the weather context only. "
               "Junction layout and traffic demand are simulated.")


def metric_strip(f, a):
    panel("metrics", "metrics", items=[
        ui.measure("Average wait", f.avg_wait, a.avg_wait, " s"),
        ui.measure("Average queue", f.queue_pcu, a.queue_pcu, " PCU"),
        ui.measure("Vehicles cleared", f.throughput, a.throughput, "", 0, True),
        ui.measure("Longest wait", f.max_wait, a.max_wait, " s", 0),
        ui.measure("Pedestrian wait", f.ped_wait, a.ped_wait, " s"),
        ui.measure("Longest pedestrian wait", f.ped_max_wait, a.ped_max_wait, " s", 0),
    ])


def start_button(slot, run, place=""):
    """Start, Pause or Run again. Shown at the top, and again beside the settings so nobody has to scroll back up."""
    if state.finished(run):
        slot.button("Run again", key=f"back_live{place}", icon=":material/replay:", type="primary", width="stretch", on_click=run_again)
    elif run["running"]:
        slot.button("Pause", key=f"go_pause{place}", icon=":material/pause:", type="primary", width="stretch", on_click=set_running, args=(False,))
    else:
        slot.button("Start", key=f"go_start{place}", icon=":material/play_arrow:", type="primary", width="stretch", on_click=set_running, args=(True,))


def hero(run):
    """One headline, one sentence, one button. It fills the first screen until a run starts."""
    ready = not run["running"] and run["fixed"].t == 0
    with st.container(key="hero_ready" if ready else "hero_live"):
        if ready:
            ui.sheet()
        st.markdown("SignalSense")
        if ready:
            # The reveal plays once, when the app opens. This page redraws every second, so the mark stays on until it is over.
            opened = st.session_state.setdefault("opened_at", time.monotonic())
            ui.headline(HEADLINE, reveal=time.monotonic() - opened < 3)
        else:
            st.title(HEADLINE, anchor=False)
        with st.container(key="hero_line"):
            st.markdown("One follows a timer, the other responds.")
        with st.container(key="hero_actions"):
            main, link = ui.grid("start", 2, 3, vertical_alignment="center")
        start_button(main, run)
        link.button("Run guided demo", type="tertiary", on_click=start_demo)
        if ready:
            hero_fan(key="hero_fan", default=None)


def controls(run):
    done = state.finished(run)
    speed, approach, scenario, simulator = ui.grid("settings", 3, 3, 3, 3)
    dispatch, fail, clear, go = ui.grid("actions", 3, 3, 3, 3, vertical_alignment="center")
    # The run is the source of truth, so the controls always show what is really running
    st.session_state.live_speed = run["speed"]
    st.session_state.live_scenario = run["scenario"].id
    st.session_state.live_simulator = run["simulator"]
    speed.segmented_control("Speed", [1, 2, 5], format_func=lambda x: f"{x}x", key="live_speed", on_change=pick_speed, width="stretch")
    side = approach.selectbox("Approach", range(4), format_func=C.APPROACHES.__getitem__, index=2)
    dispatch.button("Dispatch ambulance", type="tertiary", on_click=state.dispatch, args=(run, side), disabled=done)
    fail.button("Fail sensor", type="tertiary", on_click=run["adaptive"].fail_sensor, args=(side,),
               disabled=done, help="Fails the chosen approach's sensor for 60 simulated seconds.")
    clear.button("Reset", type="tertiary", on_click=reset)
    start_button(go, run, "_settings")
    options = list(C.SCENARIOS) + (["custom"] if "custom" in st.session_state else [])
    scenario.selectbox("Scenario", options, key="live_scenario", on_change=pick_scenario,
                       format_func=lambda s: C.SCENARIOS[s].name if s in C.SCENARIOS else "Custom")
    if sumo_adapter.available():
        simulator.selectbox("Simulator", list(SIMULATORS), key="live_simulator", on_change=pick_simulator,
                            format_func=SIMULATORS.get)


@st.fragment(run_every=1.0)
def live():
    run = state.current()
    state.advance(run)
    run = state.current()      # a SUMO failure replaces the run
    fixed, adaptive = run["fixed"], run["adaptive"]
    ctrl, done = adaptive.controller, state.finished(run)
    hero(run)
    fm, am = fixed.metrics(), adaptive.metrics()
    if run["notice"]:
        panel("message", "notice", status="warning", title=run["notice"])
    if run["demo"]:
        panel("message", "demo", status="info", title=run["demo"]["caption"])
        if run["demo"].get("done"):
            st.page_link(st.session_state.pages["evidence"], label="See the evidence across all scenarios", icon=":material/query_stats:")
    elif done:
        change = f"{abs(1 - am.avg_wait / fm.avg_wait):.0%} {'lower' if am.avg_wait < fm.avg_wait else 'higher'}" if fm.avg_wait else "the same"
        panel("message", "complete", status="success",
              title=f"Run complete. SignalSense average wait was {am.avg_wait:.1f} s against {fm.avg_wait:.1f} s for fixed timing, {change}.")
    with st.container(key="story"):       # scroll.js holds this section still for one screen before a run starts
        roads, board = ui.grid("roads", 8, 4)
    with roads:
        junction_view(run_id=run["id"], frames=run["frames"], speed=run["speed"], running=run["running"],
                      key="junction", default=None)
    with board:
        metric_strip(fm, am)
    progress = "Completed" if done else "Running" if run["running"] else "Paused" if fixed.t else "Ready"
    panel("status", "status", time=f"{fixed.t // 60:02d}:{fixed.t % 60:02d}", progress=progress, mode="operator" if adaptive.forced else ctrl.mode,
          duration=f"{run['duration'] // 60:02d}:{run['duration'] % 60:02d}", mode_label=STATUS["operator" if adaptive.forced else ctrl.mode],
          details=[f"Seed {run['seed']}", SIMULATORS[run["simulator"]]])
    controls(run)
    sensors(run)
    operator(run)
    if am.ambulance_wait is not None:
        st.caption(f"Ambulance stopped time: {fm.ambulance_wait:.0f} s under fixed timing, {am.ambulance_wait:.0f} s under "
                   "SignalSense (average per ambulance, including any still queued).")

    left, right = ui.grid("reasons", 6, 6)
    with left.container(key="panel_why", height="stretch"):
        st.subheader("Why this signal?", anchor=False)
        last = adaptive.decisions[-1] if adaptive.decisions else None
        ui.scores(C.PHASES, ctrl.scores, adaptive.phase,
                  last.reason if last else "North starts green. The first decision comes after the minimum green.")
        if last:
            last_decision(last)
        st.caption("S = a × Q + b × W + c × P: queue, wait and pedestrians. The controller switches when another score leads by more than "
                   f"{C.SWITCH_MARGIN}, the green runs out of traffic, or a safety rule applies.")
    with right.container(key="panel_demand", height="stretch"):
        st.subheader("Queue and predicted demand", anchor=False)
        predicted = ctrl.forecaster.display_forecast()
        fig = go.Figure([
            go.Bar(name="Queued now", x=C.APPROACHES, y=[adaptive.queue_pcu(a) for a in range(4)], marker_color=ui.INK),
            go.Bar(name="Predicted in next 15 s", x=C.APPROACHES, y=predicted, marker_color=ui.LINE)])
        top = max(10, *(adaptive.queue_pcu(a) for a in range(4)))
        ui.style(fig, 250, "PCU").update_yaxes(range=[0, top * 1.1])
        live_chart(fig, "demand_chart")
        st.caption("Waiting to cross, by crosswalk: " + ", ".join(f"{a} {adaptive.crosswalk_queue(i)}" for i, a in enumerate(C.APPROACHES)))
        if ctrl.forecaster.model is None:
            st.caption("Using the moving-average forecast")
        else:
            st.caption("ML forecast shown" + (". The signal itself uses the moving-average forecast; see How It Works."
                                               if ctrl.forecaster.control == "ewma" else ""))
    with st.container(key="panel_history"):
        st.subheader("Total queue over time", anchor=False)
        if fixed.queue_history:
            fig = go.Figure([go.Scatter(name=n, x=[i / 60 for i in range(len(j.queue_history))], y=j.queue_history, mode="lines",
                                        line=dict(color=ui.COLOURS[n], width=2.5)) for n, j in (("Fixed", fixed), ("Adaptive", adaptive))])
            ui.style(fig, 240, "PCU", "Minutes").update_xaxes(range=[0, run["duration"] / 60])
            live_chart(fig, "history_chart")
        else:
            st.caption("Press Start to see the queue build and clear")
    decision_log(run)


def decision_log(run):
    with st.container(key="panel_log"):
        head, pick, get = ui.grid("inset_log", 3, 6, 3, vertical_alignment="center")
        head.subheader("Decision log", anchor=False)
        rows = log_rows(run["adaptive"])
        chosen = pick.multiselect("Filter by rule", RULES[:-1], key="log_filter")
        if not rows:
            st.caption("No decisions yet")
            return
        df = pd.DataFrame(rows)
        get.download_button("Download all", df.to_csv(index=False), "signalsense_decisions.csv", "text/csv",
                            icon=":material/download:", width="stretch")
        shown = df[df.rule.isin(chosen)] if chosen else df
        shown = shown.tail(10).iloc[::-1]
        ui.table(pd.DataFrame({
            "Time (s)": shown.time_s, "From": shown.from_phase, "To": shown.phase,
            "Green (s)": ["Now" if pd.isna(g) else f"{g:.0f}" for g in shown.green_s], "Rule": shown.rule, "Reason": shown.reason}),
            "log", wide="Reason", lamps=("Rule", dict.fromkeys(("Ambulance priority", "Sensor fallback", "Max-wait safeguard", "Operator override"), ui.INK)))


live()
options = list(C.JUNCTIONS)
name = ui.grid("place", 3, 9)[0].selectbox("Junction", options, index=options.index(st.session_state.get("place", options[0])))
st.session_state.place = name
place_line(name)
