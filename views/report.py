import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components import panel
from engine import config as C
from engine.predictor import model_metrics, replay_forecast
from engine.runner import EVIDENCE_PATH, PREDICTION_PATH
from views import ui

STEP = C.PREDICT_HORIZON


@st.cache_data
def forecast(scenario):
    return replay_forecast(C.SCENARIOS[scenario])


MEASURES = [("Average wait", "avg_wait", " s", 1, False), ("Average queue", "queue_pcu", " PCU", 1, False), ("Vehicles cleared", "throughput", "", 0, True),
            ("Longest wait", "max_wait", " s", 0, False), ("Pedestrian wait", "ped_wait", " s", 1, False), ("Longest pedestrian wait", "ped_max_wait", " s", 0, False)]


def compare(fixed, adaptive):
    """Every measure with fixed timing beside it. Both arguments hold the measures by name."""
    return [ui.measure(name, fixed[key], adaptive[key], unit, digits, more) for name, key, unit, digits, more in MEASURES]


st.title("Report", anchor=False)
st.markdown("What SignalSense predicts, how it prepares, and what that changes")

df = st.session_state.evidence if "evidence" in st.session_state else pd.read_csv(EVIDENCE_PATH)
df = df[df.scenario.isin(C.SCENARIOS) & df.controller.isin(C.CONTROLLERS)]
mean = df.groupby(["scenario", "controller"])[["avg_wait", "queue_pcu", "throughput", "max_wait", "ped_wait", "ped_max_wait"]].mean()
total = mean.groupby("controller").mean()
before, after = total.avg_wait["fixed"], total.avg_wait["adaptive"]
with st.container(key="report_top", gap=None):
    with st.container(key="ink_result"):
        finding, source = ui.grid("inset_result", 8, 4, vertical_alignment="center")
        finding.header(f"Average wait is {abs(1 - after / before):.0%} {'shorter' if after < before else 'longer'} than with fixed timing", anchor=False)
        source.caption(f"{before:.1f} s with fixed timing and {after:.1f} s with SignalSense. Mean of {len(mean) // len(C.CONTROLLERS)} scenarios and {df.seed.nunique()} seeds.")
    panel("metrics", "report_all", items=compare(total.loc["fixed"], total.loc["adaptive"]))

with ui.section("prediction", "Traffic prediction"):
    st.markdown(f"The system uses previous and current traffic to estimate how busy each road will be in the next {STEP} s. "
                "The signal counts those vehicles before they arrive, so it can prepare before a queue grows.")
    first, second = ui.grid("forecast", 5, 4)
    scenario = first.selectbox("Scenario", list(C.SCENARIOS), index=list(C.SCENARIOS).index("unbalanced"), format_func=lambda s: C.SCENARIOS[s].name)
    road = second.selectbox("Road", range(4), format_func=C.APPROACHES.__getitem__)
    predicted, arrived = forecast(scenario)
    minutes = [(i + 2) * STEP / 60 for i in range(len(predicted))]
    fig = go.Figure([
        go.Scatter(name="Arrived", x=minutes, y=arrived[:, road], mode="lines", line=dict(color=ui.LINE, width=2)),
        go.Scatter(name=f"Predicted {STEP} s earlier", x=minutes, y=predicted[:, road], mode="lines", line=dict(color=ui.INK, width=3))])
    fig.update_traces(hovertemplate="%{y:.1f} PCU")
    ui.chart(ui.style(fig, 300, f"PCU in {STEP} s", "Minutes"), "forecast_chart")
    busiest = predicted.mean(axis=0).argmax()
    st.markdown(f"**{C.APPROACHES[busiest]} is predicted to be the busiest road:** {predicted[:, busiest].mean():.1f} PCU every {STEP} s on average, "
                f"and {arrived[:, busiest].mean():.1f} PCU arrived")
    m = model_metrics()
    st.caption(f"One run, seed {C.DEFAULT_SEED}." + (f" In tests on new traffic the prediction is wrong by {m['mae_model']:.1f} PCU on average. "
               f"Repeating the last {STEP} s is wrong by {m['mae_repeat_last_window']:.1f} PCU." if m else "") + " It does not look hours ahead.")

if PREDICTION_PATH.exists():
    test = pd.read_csv(PREDICTION_PATH).pivot(index=["scenario", "seed"], columns="prediction")
    on, off = test.xs("on", axis=1, level=1), test.xs("off", axis=1, level=1)
    wins = int((on.avg_wait < off.avg_wait).sum())
    with ui.section("effect", "What prediction adds"):
        gain = off.avg_wait.mean() - on.avg_wait.mean()
        st.markdown(f"**The same traffic, with prediction on and off.** Prediction made the average wait {abs(gain):.1f} s {'shorter' if gain > 0 else 'longer'}. "
                    f"It was shorter in {wins} of {len(on)} runs, so the effect is small. Most of the improvement comes from reacting to real queues.")
        with ui.grid("effect", 5, 4)[0]:
            ui.small_table([{"Measure": name, "Off": float(off[k].mean()), "On": float(on[k].mean())} for k, name in
                            (("avg_wait", "Average wait (s)"), ("queue_pcu", "Average queue (PCU)"), ("max_wait", "Longest wait (s)"))], digits=1)

with ui.section("scenarios", "Every scenario"):
    st.markdown("Average wait per vehicle")
    wait = mean.avg_wait.unstack().loc[[s for s in C.SCENARIOS if s in mean.index]]
    ui.small_table([{"Scenario": C.SCENARIOS[s].name, "Fixed (s)": f"{r.fixed:.1f}", "Adaptive (s)": f"{r.adaptive:.1f}",
                            "Change": f"{r.adaptive / r.fixed - 1:+.0%}"} for s, r in wait.iterrows()])

with ui.section("latest", "Your latest run"):
    run = st.session_state.get("run")
    if run and run["fixed"].t:
        st.markdown(f"{run['scenario'].name}, first {run['fixed'].t // 60} min {run['fixed'].t % 60} s of traffic, seed {run['seed']}")
        ui.small_table([{"Measure": m["name"], "Fixed": m["baseline"], "Adaptive": f"{m['value']} {m['unit']}".strip(), "Change": m["change"]}
                        for m in compare(*(run[k].metrics().as_dict() for k in ("fixed", "adaptive")))])
    else:
        st.markdown("Start a run on the Live Junction page, then come back here to see its result")
