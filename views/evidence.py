from math import ceil

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from engine import config as C
from engine.corridor import make_corridor
from engine.predictor import best_control
from engine import replay
from engine.runner import EVIDENCE_PATH, SUMO_EVIDENCE_PATH, kinds, run
from views import ui

NAMES = {s.id: s.name for s in C.SCENARIOS.values()}
TICKS = {s: n.replace(" (", "<br>(").replace(" ", "<br>", 1) if len(n) > 12 else n for s, n in NAMES.items()}
LABELS = {**C.CONTROLLERS, C.NO_FALLBACK: "Adaptive, no fallback"}
METRICS = {"avg_wait": "Average wait (s)", "queue_pcu": "Average queue (PCU)", "throughput": "Vehicles cleared",
           "max_wait": "Longest wait (s)", "ped_wait": "Pedestrian wait (s)",
           "ped_max_wait": "Longest pedestrian wait (s)", "yield_s": "Turning traffic held for pedestrians (s)"}
MAIN = [m for m in METRICS if m != "yield_s"]          # more yielding is a cost of serving people, not a fault


def experiment(seeds):
    jobs = [(s, k, seed) for s in C.SCENARIOS.values() for k in kinds(s) for seed in C.EVIDENCE_SEEDS[:seeds]]
    bar, rows, linked = st.progress(0.0, "Running matched simulations"), [], [(k, seed) for k in C.CORRIDOR_MODES for seed in C.EVIDENCE_SEEDS[:seeds]]
    total = len(jobs) + len(linked)
    for i, (s, k, seed) in enumerate(jobs, 1):
        rows.append(run(s, k, seed, forecast=best_control()).row())
        bar.progress(i / total, f"Running matched simulations: {i} of {total}")
    for i, (k, seed) in enumerate(linked, len(jobs) + 1):
        rows.append(make_corridor(k, seed).run().row())
        bar.progress(i / total, f"Running the corridor: {i} of {total}")
    bar.empty()
    return pd.DataFrame(rows)


@st.cache_data(show_spinner="Replaying the counts through every controller", max_entries=20)
def replay_counts(text):
    counts = replay.parse(text)
    return counts, replay.compare(counts)


st.title("Evidence", anchor=False)
st.markdown("Every controller faces exactly the same vehicles and pedestrians for each scenario and seed")
pick, again, get = ui.grid("controls", 3, 2, 3, vertical_alignment="bottom")
seeds = pick.segmented_control("Seeds per scenario", [5, 10, 20], default=5, width="stretch") or 5
if again.button("Run again", key="back_evidence", icon=":material/replay:", width="stretch"):
    st.session_state.evidence = experiment(seeds)
if "evidence" in st.session_state:
    df = st.session_state.evidence
elif EVIDENCE_PATH.exists():
    df = pd.read_csv(EVIDENCE_PATH)
else:
    st.info("No saved results yet. Choose the number of seeds and press Run again.")
    st.stop()
get.download_button("Download CSV", df.to_csv(index=False), "signalsense_evidence.csv", "text/csv", icon=":material/download:", width="stretch")

df = df[df.scenario.isin(C.SCENARIOS)]          # corridor results have their own page
every = df.groupby(["scenario", "controller"])[list(METRICS) + ["idle_fuel_l", "co2_kg"]].mean()
mean = every[every.index.get_level_values("controller").isin(C.CONTROLLERS)]
order = [s for s in C.SCENARIOS if s in set(df.scenario)]
wait = mean["avg_wait"].unstack().loc[order]
wins, wins_tuned = int((wait.adaptive < wait.fixed).sum()), int((wait.adaptive < wait.tuned).sum())
finding, picture = ui.grid("finding", 4, 8)
with finding.container(key="ink_finding", height="stretch", vertical_alignment="distribute"):
    st.header(f"Adaptive cut average wait in {wins} of {len(order)} scenarios against Fixed, and in {wins_tuned} of {len(order)} "
              "against Tuned fixed", anchor=False)
    st.caption(f"Mean of {df.seed.nunique()} seeds. Tuned fixed sets its green times from the scenario's true average demand, "
               "which a real fixed plan would only know approximately.")

with picture.container(key="panel_wait", height="stretch"):
    st.subheader("Average wait by scenario", anchor=False)
    fig = go.Figure([go.Bar(name=label, x=[TICKS[s] for s in order], y=wait[k], marker_color=ui.COLOURS[label],
                            text=wait[k].round(0).astype(int), textposition="outside", cliponaxis=False)
                     for k, label in C.CONTROLLERS.items()])
    ui.chart(ui.style(fig, 360, "Seconds"), "wait_chart")

with st.container(key="panel_seeds"):
    st.subheader("Every run, seed by seed", anchor=False)
    fig = go.Figure()
    for i, (k, label) in enumerate(C.CONTROLLERS.items()):
        part = df[df.controller == k]
        x = [order.index(s) + (i - 1) * .24 + ((seed * 7) % 10 - 4.5) * .012 for s, seed in zip(part.scenario, part.seed)]
        fig.add_scatter(name=label, x=x, y=part.avg_wait, mode="markers", marker=dict(color=ui.COLOURS[label], size=7, opacity=.75),
                        customdata=part.seed, hovertemplate="Seed %{customdata}: %{y:.1f} s")
    ui.style(fig, 320, "Average wait (s)").update_layout(hovermode="closest")
    fig.update_xaxes(tickvals=list(range(len(order))), ticktext=[TICKS[s] for s in order])
    ui.chart(fig, "seed_chart")

with st.container(key="panel_table"):
    st.subheader("All measures", anchor=False)
    table = mean[MAIN].reset_index()
    table["scenario"] = pd.Categorical(table.scenario, order, ordered=True)
    table["controller"] = pd.Categorical(table.controller.map(C.CONTROLLERS), list(C.CONTROLLERS.values()), ordered=True)
    table = table.sort_values(["scenario", "controller"])
    table["scenario"] = table.scenario.astype(str).map(NAMES)
    table["controller"] = table.controller.astype(str)
    ui.table(table.rename(columns={"scenario": "Scenario", "controller": "Controller", **METRICS}), "measures",
             lamps=("Controller", ui.COLOURS))
    trade = []
    for s in order:
        for m, label in ((m, METRICS[m]) for m in MAIN):
            for other in ("fixed", "tuned"):
                x, y = mean.loc[(s, "adaptive"), m], mean.loc[(s, other), m]
                if (y - x if m == "throughput" else x - y) > 0.05:
                    trade.append(f"- **Trade-off, {NAMES[s]}:** {label[0].lower() + label[1:]} is {x:.1f} with Adaptive and {y:.1f} with {C.CONTROLLERS[other]}.")
    st.markdown("\n".join(trade) if trade else "Adaptive was not worse than either baseline on any measure in these runs.")

with ui.section("walk", "Vehicles and people on foot"):
    both = [s for s in order if mean.loc[(s, "adaptive"), "avg_wait"] < mean.loc[(s, "fixed"), "avg_wait"]
            and mean.loc[(s, "adaptive"), "ped_wait"] < mean.loc[(s, "fixed"), "ped_wait"]]
    longer = sum(mean.loc[(s, "adaptive"), "ped_max_wait"] > mean.loc[(s, "fixed"), "ped_max_wait"] for s in order)
    st.markdown(f"Adaptive cut the average wait for vehicles and for pedestrians in {len(both)} of {len(order)} scenarios against Fixed. "
                f"The longest pedestrian wait was longer with Adaptive in {longer} of {len(order)}. "
                "The last column is the time turning vehicles held their lane to let people cross. It is part of the vehicle wait.")
    ui.table(pd.DataFrame([{"Scenario": NAMES[s], "Controller": LABELS[k], "Vehicle wait (s)": mean.loc[(s, k), "avg_wait"],
                            "Longest vehicle wait (s)": mean.loc[(s, k), "max_wait"], "Pedestrian wait (s)": mean.loc[(s, k), "ped_wait"],
                            "Longest pedestrian wait (s)": mean.loc[(s, k), "ped_max_wait"], "Turning traffic held (s)": mean.loc[(s, k), "yield_s"]}
                           for s in order for k in ("fixed", "adaptive")]), "walk_table", lamps=("Controller", ui.COLOURS))

with ui.section("linked", "Three junctions in a row"):
    st.markdown("The corridor results are in the same CSV and have their own page")
    st.page_link(st.session_state.pages["corridor"], label="See the corridor", icon=":material/linear_scale:")

with ui.section("fallback", "When the sensors are wrong"):
    cases = [s for s in ("noisy", "sensor_failure") if (s, C.NO_FALLBACK) in every.index]
    if not cases:
        st.markdown("Press Run again to compare the controller with and without its fallback.")
    else:
        rows, words = [], []
        for s in cases:
            for k in ("fixed", C.NO_FALLBACK, "adaptive"):
                rows.append({"Scenario": NAMES[s], "Controller": "Adaptive with fallback" if k == "adaptive" else LABELS[k],
                             **{label: every.loc[(s, k), m] for m, label in METRICS.items() if m not in ("queue_pcu", "yield_s", "ped_max_wait")}})
            x, y = every.loc[(s, "adaptive"), "avg_wait"], every.loc[(s, C.NO_FALLBACK), "avg_wait"]
            result = "made no real difference" if abs(x - y) < 0.5 else "helped" if x < y else "made waiting longer"
            words.append(f"- **{NAMES[s]}:** the fallback {result}. Average wait was {x:.1f} s with it and {y:.1f} s without it.")
        st.markdown("The same controller, with and without its data checks\n\n" + "\n".join(words))
        ui.table(pd.DataFrame(rows), "fallback_table", lamps=("Controller", {**ui.COLOURS, "Adaptive with fallback": ui.INK, LABELS[C.NO_FALLBACK]: ui.QUIET}))

if SUMO_EVIDENCE_PATH.exists():
    with ui.section("sumo", "Checked in SUMO"):
        sumo = pd.read_csv(SUMO_EVIDENCE_PATH)
        order = [s for s in order if s in set(sumo.scenario)]
        sm = sumo[sumo.controller.isin(C.CONTROLLERS)].groupby(["scenario", "controller"])[list(METRICS)].mean()
        sw = sm["avg_wait"].unstack().loc[order]
        st.markdown(f"The same controllers and traffic, with vehicles moved by SUMO, an independent open-source traffic simulator. "
                    f"Adaptive had a lower average wait in {int((sw.adaptive < sw.fixed).sum())} of {len(order)} scenarios against Fixed, "
                    f"and in {int((sw.adaptive < sw.tuned).sum())} of {len(order)} against Tuned fixed.")
        fig = go.Figure([go.Bar(name=label, x=[TICKS[s] for s in order], y=sw[k], marker_color=ui.COLOURS[label],
                                text=sw[k].round(0).astype(int), textposition="outside", cliponaxis=False)
                         for k, label in C.CONTROLLERS.items()])
        ui.chart(ui.style(fig, 320, "Average wait (s)"), "sumo_chart")
        # Every measure where Adaptive did worse than Fixed or Tuned fixed, with all three results
        worse = [{"Scenario": NAMES[s], "Measure": label, **{C.CONTROLLERS[k]: sm.loc[(s, k), m] for k in C.CONTROLLERS}}
                 for s in order for m, label in ((m, METRICS[m]) for m in MAIN)
                 if any((sm.loc[(s, o), m] - sm.loc[(s, "adaptive"), m]) * (1 if m == "throughput" else -1) > 0.05 for o in ("fixed", "tuned"))]
        if worse:
            st.markdown("**Trade-offs in SUMO:** where Adaptive did worse than Fixed or Tuned fixed")
            ui.table(pd.DataFrame(worse), "sumo_trade")
        st.caption(f"Mean of {sumo.seed.nunique()} seeds. SUMO handles car-following, lane changes and turning. Signals, sensors and pedestrians are SignalSense's own. "
                   "The controller was not retuned for SUMO.")
        st.download_button("Download SUMO CSV", sumo.to_csv(index=False), "signalsense_evidence_sumo.csv", "text/csv", icon=":material/download:")

with ui.section("upload", "Try your own counts"):
    st.markdown("Upload a count from a real junction, for example made by hand from a video. The same vehicles are replayed through every controller")
    sample = replay.SAMPLE_PATH.read_text(encoding="utf-8")
    file = st.file_uploader("Counts (CSV)", type="csv", key="counts_file")
    try_it, take_it = ui.grid("sample", 5, 4)
    if try_it.button("Try the sample", icon=":material/play_arrow:", key="use_sample", width="stretch"):
        st.session_state.counts_sample = True
    take_it.download_button("Download the sample", sample, replay.SAMPLE_PATH.name, "text/csv", icon=":material/download:", width="stretch")
    if file or st.session_state.get("counts_sample"):
        try:
            counts, results = replay_counts(replay.decode(file.getvalue()) if file else sample)
        except replay.CountError as error:
            st.error(str(error))
        else:
            st.markdown(f"**{'Your counts' if file else 'Sample, not real data'}:** {len(counts.demand.vehicles):,} vehicles and {len(counts.demand.pedestrians):,} "
                        f"pedestrians in {ceil(counts.demand.duration / 60)} minutes, counted every {counts.interval} s")
            fixed, tuned, adaptive = (results[k]["avg_wait"] for k in C.CONTROLLERS)
            st.markdown(f"Adaptive: {adaptive:.1f} s average wait. Fixed: {fixed:.1f} s. Tuned fixed: {tuned:.1f} s.")
            ui.table(pd.DataFrame([{"Controller": label, **{METRICS[m]: results[k][m] for m in MAIN}} for k, label in C.CONTROLLERS.items()]),
                     "replay_table", lamps=("Controller", ui.COLOURS))
            if file and "not real" in counts.note:
                st.warning("This file says it is a sample, not real data.")
    with st.expander("File format"):
        st.markdown(f"""
- Four columns: `time`, `approach`, `vehicle_type`, `count`
- `time` is the start of each counting period, in seconds or as HH:MM or HH:MM:SS
- `approach` is the road the vehicle came from: North, East, South or West
- `vehicle_type` is {", ".join(replay.KINDS)}
- `pedestrian` is optional. Its approach is the road being crossed. With none in the file, nobody crosses
- Up to {replay.MAX_S // 3600} hours and {replay.MAX_VEHICLES:,} vehicles
""")
        st.markdown(f"The counts do not say the exact second or where a vehicle turned. Vehicles are placed at random seconds within their period, and turns are "
                    f"assumed: 20% left, 60% straight, 20% right. Results are the mean of {replay.PLACEMENTS} placements. The signals and driving are simulated. "
                    "The app does not save your file.")

order = list(wait.index)
with ui.section("fuel", "Estimated idling fuel and CO₂"):
    st.markdown("Estimate based on configurable assumptions, for one 15-minute run")
    saved = pd.DataFrame({"Scenario": [NAMES[s] for s in order]})
    for other, label in (("fixed", "Fixed"), ("tuned", "Tuned fixed")):
        for m, unit in (("idle_fuel_l", "Fuel saved (L)"), ("co2_kg", "CO₂ saved (kg)")):
            saved[f"{unit} vs {label}"] = [mean.loc[(s, other), m] - mean.loc[(s, "adaptive"), m] for s in order]
    ui.table(saved, "saved", digits=2)
    with st.expander("Assumptions"):
        st.dataframe(pd.DataFrame({"Vehicle": C.KIND_LABEL.values(), "Idle fuel (L per hour)": C.IDLE_L_PER_H.values(),
                                   "CO₂ (kg per L)": C.CO2_KG_PER_L.values()}), hide_index=True)
        st.markdown("Every stopped second is counted as engine idling. Drivers who switch off, and fuel used in moving off, are not modelled.")
