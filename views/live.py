from dataclasses import asdict

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components import junction_view, live_chart, panel
from engine import config as C
from engine import sumo_adapter
from services import external
from views import state, ui

SIMULATORS = {"builtin": "Built-in simulator", "sumo": "SUMO via TraCI"}
BADGES = {"normal": ("green", ":material/check_circle:"), "degraded": ("orange", ":material/warning:"), "fallback": ("red", ":material/sensors_off:")}
STATUS = {"adaptive": "Adaptive", "emergency": "Emergency priority", "fallback": "Sensor fallback"}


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


def place_line(name):
    weather, air, road = external.weather(name), external.air_quality(name), external.road_speed(name)
    parts = [f"{weather['temperature']:.0f} °C, {weather['rain']:.1f} mm rain" if weather else "Weather: unavailable",
             f"PM2.5 {air['pm2_5']:.0f} µg/m³, PM10 {air['pm10']:.0f} µg/m³" if air else "Air quality: unavailable"]
    if road:
        parts.append(f"road speed {road['current']:.0f} of {road['free']:.0f} km/h")
    st.caption(f"{name} now: {'; '.join(parts)}. Location sets the weather context only. "
               "Junction layout and traffic demand are simulated.")


def difference(fixed, adaptive, unit, more_is_better=False):
    d = adaptive - fixed
    if abs(d) < 0.05:
        return "Same"
    better = (d > 0) == more_is_better
    return f"{abs(d):.{0 if unit == '' else 1}f}{unit} {'more' if d > 0 else 'less'}{'' if better else ' (worse)'}"


def metric_strip(f, a):
    def cell(name, x, y, unit, digits=1, more=False):
        return {"name": name, "value": f"{y:.{digits}f}", "unit": unit.strip(), "baseline": f"{x:.{digits}f}{unit}",
                "change": difference(x, y, unit, more)}
    panel("metrics", "metrics", items=[
        cell("Average wait", f.avg_wait, a.avg_wait, " s"),
        cell("Average queue", f.queue_pcu, a.queue_pcu, " PCU"),
        cell("Vehicles cleared", f.throughput, a.throughput, "", 0, True),
        cell("Longest wait", f.max_wait, a.max_wait, " s", 0),
        cell("Pedestrian wait", f.ped_wait, a.ped_wait, " s"),
    ])


def hero(run):
    """One headline, one sentence, one button. It fills the first screen until a run starts."""
    ready = not run["running"] and run["fixed"].t == 0
    with st.container(key="hero_ready" if ready else "hero_live"):
        st.markdown("SignalSense")
        st.title("Two signals, the\u00a0same traffic.", anchor=False)
        st.markdown("One follows a timer, the other responds.")
        main, link = ui.grid("start", 2, 3, vertical_alignment="center")
        if state.finished(run):
            main.button("Run again", icon=":material/replay:", type="primary", width="stretch", on_click=run_again)
        elif run["running"]:
            main.button("Pause", icon=":material/pause:", type="primary", width="stretch", on_click=set_running, args=(False,))
        else:
            main.button("Start", icon=":material/play_arrow:", type="primary", width="stretch", on_click=set_running, args=(True,))
        link.button("Run guided demo", type="tertiary", on_click=start_demo)


def controls(run):
    done = state.finished(run)
    speed, approach, scenario, simulator = ui.grid("settings", 3, 3, 3, 3)
    dispatch, fail, clear = ui.grid("actions", 3, 3, 3)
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
    roads, board = ui.grid("roads", 8, 4)
    with roads:
        junction_view(run_id=run["id"], frames=run["frames"], speed=run["speed"], running=run["running"],
                      key="junction", default=None)
    with board:
        metric_strip(fm, am)
    progress = "Completed" if done else "Running" if run["running"] else "Paused" if fixed.t else "Ready"
    panel("status", "status", time=f"{fixed.t // 60:02d}:{fixed.t % 60:02d}", progress=progress, mode=ctrl.mode,
          duration=f"{run['duration'] // 60:02d}:{run['duration'] % 60:02d}", mode_label=STATUS[ctrl.mode],
          details=[f"Seed {run['seed']}", SIMULATORS[run["simulator"]]])
    controls(run)
    sensors(run)
    if am.ambulance_wait is not None:
        st.caption(f"Ambulance stopped time: {fm.ambulance_wait:.0f} s under fixed timing, {am.ambulance_wait:.0f} s under "
                   "SignalSense (average per ambulance, including any still queued).")

    left, right = ui.grid("reasons", 6, 6)
    with left.container(key="panel_why", height="stretch"):
        st.subheader("Why this signal?", anchor=False)
        last = adaptive.decisions[-1] if adaptive.decisions else None
        ui.scores(C.PHASES, ctrl.scores, adaptive.phase,
                  last.reason if last else "North starts green. The first decision comes after the minimum green.")
        st.caption("The controller switches when another score leads by more than "
                   f"{C.SWITCH_MARGIN}, the green runs out of traffic, or a safety rule applies.")
    with right.container(key="panel_demand", height="stretch"):
        st.subheader("Queue and predicted demand", anchor=False)
        predicted = ctrl.forecaster.display_forecast()
        fig = go.Figure([
            go.Bar(name="Queued now", x=C.APPROACHES, y=[adaptive.queue_pcu(a) for a in range(4)], marker_color=ui.LIVE),
            go.Bar(name="Predicted in next 15 s", x=C.APPROACHES, y=predicted, marker_color=ui.SOFT)])
        top = max(10, *(adaptive.queue_pcu(a) for a in range(4)))
        ui.style(fig, 250, "PCU").update_yaxes(range=[0, top * 1.1])
        live_chart(fig, "demand_chart")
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
        rows = [asdict(d) for d in run["adaptive"].decisions]
        kinds = ["score", "gap_out", "max_green", "fairness", "pedestrian", "emergency", "fallback"]
        chosen = pick.multiselect("Filter by trigger", kinds, format_func=lambda k: k.replace("_", " ").capitalize(), key="log_filter")
        if not rows:
            st.caption("No decisions yet")
            return
        df = pd.DataFrame(rows)
        full = pd.concat([df.drop(columns="scores"), pd.DataFrame(list(df["scores"])).add_prefix("score_")], axis=1)
        get.download_button("Download all", full.to_csv(index=False), "signalsense_decisions.csv", "text/csv",
                            icon=":material/download:", width="stretch")
        shown = df[df.trigger.isin(chosen)] if chosen else df
        shown = shown.tail(10).iloc[::-1]
        ui.table(pd.DataFrame({
            "Time (s)": shown.t, "From": shown.from_phase, "To": shown.to_phase,
            "Trigger": shown.trigger.str.replace("_", " ").str.capitalize(), "Reason": shown.reason}),
            "log", wide="Reason", lamps=("Trigger", {"Emergency": "#C62828", "Fallback": "#F4B52B", "Pedestrian": "#7A3FB0", "Fairness": "#0A0D13"}))


live()
options = list(C.JUNCTIONS)
name = ui.grid("place", 3, 9)[0].selectbox("Junction", options, index=options.index(st.session_state.get("place", options[0])))
st.session_state.place = name
place_line(name)
