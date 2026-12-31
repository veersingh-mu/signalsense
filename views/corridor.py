import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from engine import config as C
from engine.corridor import E, W, make_corridor
from engine.runner import EVIDENCE_PATH, SUMO_EVIDENCE_PATH
from views import ui

COLOURS = {"fixed": ui.COLOURS["Fixed"], "adaptive_independent": ui.QUIET, "adaptive_coordinated": ui.INK}
SIMULATORS = {"builtin": "Built-in simulator", "sumo": "SUMO"}
MEASURES = {"travel_time_s": "Travel time (s)", "stops": "Stops", "avg_wait": "Average wait (s)", "side_max_wait": "Longest side-road wait (s)",
            "ped_wait": "Pedestrian wait (s)", "ped_max_wait": "Longest pedestrian wait (s)"}


def saved(path):
    df = pd.read_csv(path) if path.exists() else pd.DataFrame(columns=["scenario"])
    return df[df.scenario == "corridor"]


@st.cache_data(show_spinner="Running the corridor")
def one_run(mode, seed):
    """Green times and journeys of one run, enough to draw them."""
    c = make_corridor(mode, seed).run()
    greens = {(j.k, a): [(s, e) for p, s, e in j.greens if p == a] for j in c.junctions for a in (E, W)}
    return greens, [(t.approach, t.start, t.passed, t.end) for t in c.trips if t.through], c.row()


st.title("Corridor", anchor=False)
st.markdown("Three junctions, 300 m apart, that tell each other what is coming")

results = {name: saved(path) for name, path in (("builtin", EVIDENCE_PATH), ("sumo", SUMO_EVIDENCE_PATH))}
results = {k: d for k, d in results.items() if len(d)}
if results:
    pick = ui.grid("source", 3, 9)[0]
    source = pick.segmented_control("Simulator", list(results), format_func=SIMULATORS.get, default="builtin" if "builtin" in results else None,
                                    key="corridor_source", width="stretch") or next(iter(results))
    df = results[source]
    mean = df.groupby("controller")[list(MEASURES)].mean().loc[list(C.CORRIDOR_MODES)]
    alone, linked = mean.loc["adaptive_independent"], mean.loc["adaptive_coordinated"]
    change = 1 - linked.travel_time_s / alone.travel_time_s
    finding, travel, stops = ui.grid("corridor", 4, 4, 4)
    with finding.container(key="ink_corridor", height="stretch", vertical_alignment="distribute"):
        st.header(f"Linking the signals made the trip {abs(change):.0%} {'faster' if change > 0 else 'slower'} than independent adaptive signals", anchor=False)
        st.caption(f"Mean of {df.seed.nunique()} seeds in {'SUMO' if source == 'sumo' else 'our built-in simulator'}, for vehicles that drive all "
                   "three junctions. Every mode gets the same traffic.")
    for col, m, title, form in ((travel, "travel_time_s", "Travel time (seconds)", "{:.0f}"), (stops, "stops", "Stops per trip", "{:.1f}")):
        with col.container(key=f"panel_{m}", height="stretch"):
            st.subheader(title, anchor=False)
            fig = go.Figure(go.Bar(x=["Fixed", "Independent", "Coordinated"], y=mean[m], marker_color=[COLOURS[k] for k in mean.index],
                                   text=[form.format(v) for v in mean[m]], textposition="outside", cliponaxis=False))
            ui.style(fig, 300).update_layout(margin=dict(l=0, r=0))
            fig.update_xaxes(tickangle=0, range=[-0.42, 2.42])
            ui.chart(fig, f"{m}_chart")
    with st.container(key="panel_corridor_table"):
        st.subheader("All measures", anchor=False)
        ui.table(mean.reset_index().assign(controller=lambda d: d.controller.map(C.CORRIDOR_MODES)).rename(columns={"controller": "Mode", **MEASURES}),
                 "corridor_table", lamps=("Mode", {C.CORRIDOR_MODES[k]: c for k, c in COLOURS.items()}))
        units = " (s)"
        worse = [f"{(label[0].lower() + label[1:]).removesuffix(units)} is {linked[m]:.1f} s with coordination and {alone[m]:.1f} s without" for m, label in MEASURES.items()
                 if linked[m] - alone[m] > 0.05]
        st.markdown(f"**Trade-offs:** {'; '.join(worse)}." if worse else "Coordination was not worse than independent signals on any of these measures.")
        st.caption(f"Fixed gives every road the same {C.FIXED_GREEN_S} s, starts all three junctions together, and is not tuned to this traffic. "
                   "A real corridor may already have better fixed timing, so compare the two adaptive modes first.")

with ui.section("wave", "See the green wave"):
    a, b = ui.grid("wave", 5, 4)
    mode = a.selectbox("Mode", list(C.CORRIDOR_MODES), index=2, format_func=C.CORRIDOR_MODES.get, key="wave_mode")
    way = b.selectbox("Direction", [W, E], format_func={W: "Eastbound", E: "Westbound"}.get, key="wave_way")
    greens, trips, row = one_run(mode, C.DEFAULT_SEED)
    place = [k * C.CORRIDOR_SPACING_M for k in range(C.CORRIDOR_N)]
    fig, first, last = go.Figure(), 300, 600
    for k in range(C.CORRIDOR_N):
        xs, ys = [], []
        for s, e in greens[(k, way)]:
            xs += [s, e, None]
            ys += [place[k], place[k], None]
        fig.add_scatter(x=xs, y=ys, mode="lines", line=dict(color=ui.SIGNAL_GREEN, width=9), name="Green for this direction", showlegend=k == 0, hoverinfo="skip")
    xs, ys = [], []
    for entry, start, passed, _ in trips:
        if entry != way or not passed or passed[-1][1] < first or start > last:
            continue
        step = 1 if way == W else -1
        for k, t, waited in passed:
            xs += [t - waited, t]                # reaches the queue, waits, then crosses
            ys += [place[k] - step * 6, place[k]]
        xs.append(None)
        ys.append(None)
    fig.add_scatter(x=xs, y=ys, mode="lines", line=dict(color=ui.INK, width=1), opacity=.5, name="One vehicle", hoverinfo="skip")
    ui.style(fig, 380, None, "Second of the run").update_layout(hovermode=False)
    fig.update_xaxes(range=[first, last])
    fig.update_yaxes(tickvals=place, ticktext=[f"Junction {k + 1}" for k in range(C.CORRIDOR_N)], range=[-60, place[-1] + 60], rangemode="normal")
    ui.chart(fig, "wave_chart")
    st.caption(f"One run in the built-in simulator, seed {C.DEFAULT_SEED}. A sloping line is a vehicle driving. A flat line is a vehicle waiting. "
               "In a green wave, the lines cross all three green bars without going flat.")

with ui.section("corridor_how", "How the junctions work together"):
    st.markdown(f"""
- Each junction runs its own SignalSense controller and decides for itself.
- When vehicles leave a junction towards the next one, it is told how many are coming. They are expected after {C.CORRIDOR_SPACING_M:.0f} m ÷ {C.SPEED_MPS:.0f} m/s = {C.CORRIDOR_TRAVEL_S} s.
- Around that time, the next junction adds up to {C.G_PLATOON} to that road's score, if at least {C.PLATOON_MIN_PCU} PCU are due. This helps it turn green in time, or stay green.
- The boost never overrides a safety rule. Side roads without green for {C.STARVATION_LIMIT} s and pedestrians waiting {C.PED_WAIT_LIMIT} s are still served first.
- Traffic: {C.CORRIDOR_MAIN_PCU_H[0]} PCU/h from the west, {C.CORRIDOR_MAIN_PCU_H[1]} from the east, {C.CORRIDOR_SIDE_PCU_H} on each side road, and {C.CORRIDOR_PED_PER_H} pedestrians/h at each junction, for 15 minutes. The run then continues until everyone has left.
- A stop means the vehicle had to stand still at that junction at least once.
""")
