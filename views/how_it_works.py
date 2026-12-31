import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components import crossroads, panel
from engine import config as C
from engine.bandit import BANDIT_FILE
from engine.controllers import ped_score, vehicle_score
from engine.explain import RULES, questions
from engine.predictor import DATA, model_metrics
from engine.runner import make_controller, make_junction
from engine.demand import generate
from views import ui

st.title("How It Works", anchor=False)
st.markdown("Green goes to the road that needs it most")
drawing, route = ui.grid("route", 7, 5)
with drawing:
    crossroads(key="crossroads", default=None)
with route:
    st.markdown("SignalSense repeats four steps every simulated second")
    panel("steps", "steps", items=[
        ["Sense", "Queue, longest wait, predicted arrivals, waiting pedestrians and sensor health."],
        ["Guard", "Check sensor failure, ambulances, pedestrian wait and starved approaches first."],
        ["Score", "Give each phase a score from its queue, wait and pedestrian demand."],
        ["Actuate", "Hold green, or switch through amber and all-red."]])
    st.caption("The new signal changes the queues, which are sensed again one second later")

with st.container(key="panel_score"):
    st.subheader("Try the score", anchor=False)
    st.latex(r"S = a\,Q + b\,W + c\,P")
    a, b = ui.grid("inset_score", 6, 6)
    with a:
        st.markdown("**North approach**")
        q = st.slider("Queue (PCU)", 0, 60, 18)
        p = st.slider("Predicted in next 15 s (PCU)", 0, 15, 4)
        w = st.slider("Longest wait (s)", 0, 180, 64)
        v = vehicle_score(q, p, w)
        st.markdown(f"{C.A_QUEUE} × min(({q} + {p}) / {C.QUEUE_NORM_PCU}, 1) + {C.B_WAIT} × min({w} / {C.WAIT_NORM_S}, 1) = **{v:.2f}**")
    with b:
        st.markdown("**Pedestrians**")
        n = st.slider("Pedestrians waiting", 0, 60, 12)
        pw = st.slider("Longest pedestrian wait (s)", 0, 180, 45)
        s = ped_score(n, pw)
        st.markdown(f"{C.C_PED} × min(0.5 × {n} / {C.PED_COUNT_NORM} + 0.5 × {pw} / {C.PED_WAIT_NORM_S}, 1) = **{s:.2f}**")
        higher, gap = ("North", v - s) if v >= s else ("Pedestrians", s - v)
        st.markdown(f"{higher} leads by {gap:.2f}. A lead must exceed {C.SWITCH_MARGIN} to interrupt a green that still has traffic. "
                    "Once the current approach is clear, the highest score goes next.")

with ui.section("safety", "Safety rules"):
    st.markdown(f"""
- Only one approach has green at a time.
- During the pedestrian phase, no vehicle is released and all four crosswalks open.
- When a road has green, people can also cross the two arms beside it. Vehicles turning into those arms wait until they are clear, and the next green waits until nobody is left on the crosswalk.
- Every vehicle green is followed by {C.AMBER_S} s of amber and {C.ALL_RED_S} s of all-red. Nothing shortens these, including an ambulance.
- Every vehicle green lasts at least {C.MIN_GREEN} s.
- Pedestrians get {C.PED_PHASE_S} s: {C.PED_WALK_S} s to start and {C.PED_PHASE_S - C.PED_WALK_S} s to finish crossing.
- After {C.PED_WAIT_LIMIT} s of pedestrian waiting, or {C.STARVATION_LIMIT} s without green for a queued approach, that phase is served next.
- If one road's sensor data becomes unreliable, that road gets fixed timing until its data has been healthy for {C.SENSOR_RECOVERY} s. The other roads stay adaptive. If all four fail, the whole junction runs the fixed plan.
- Automatic ambulance priority is off on a road whose sensor has failed.

The wait limits are triggers, not guarantees: the minimum green and clearance still have to finish first.
""")

with ui.section("quality", "Can the data be trusted?"):
    st.markdown(f"""
Every road's data gets a score from 0 to 1, every second:

score = (1 − share of readings missing) × (1 − share of impossible jumps), over the last {C.QUALITY_WINDOW_S} s

A reported fault, a count stuck for {C.STUCK_AFTER_S} s of green, or no reading for {C.STALE_AFTER_S} s sets it to 0.

- **Normal** ({C.QUALITY_NORMAL} or more): the count is used as it is.
- **Degraded** ({C.QUALITY_FALLBACK} to {C.QUALITY_NORMAL}): the count is averaged with its last {C.QUALITY_WINDOW_S} s. Its green lasts at least {C.DEGRADED_MIN_GREEN} s and at most {C.DEGRADED_MAX_GREEN} s, instead of {C.MIN_GREEN} and {C.MAX_GREEN}, so a wrong count can neither cut it short nor hold it long.
- **Fallback** (below {C.QUALITY_FALLBACK}): that road gets a fixed {C.FIXED_GREEN_S} s, at least as often as in the fixed plan.
""")



@st.cache_data
def past_decisions():
    """Three decisions from one saved-seed run with an ambulance and a failed sensor."""
    s = C.SCENARIOS["sensor_failure"]
    j = make_junction("builtin", s, generate(s, C.DEFAULT_SEED), make_controller("adaptive", s), C.DEFAULT_SEED)
    while j.t < j.duration:
        if j.t == 700:
            j.add_ambulance(3)
        j.step()
    return questions(j)


def ask(i, d):
    """One past decision: guess the green and the rule, then see what the log says."""
    with st.container(key=f"panel_check_{i}"):
        st.subheader(f"Question {i} of 3", anchor=False)
        note = f" An ambulance is waiting on {C.APPROACHES[d.ambulance]}." if d.ambulance is not None else ""
        st.markdown(f"At {d.t} s, {d.from_phase} had been green for {d.held_s} s.{note}")
        ui.small_table([{"Phase": p, "Queue": f"{q:.0f} people" if p == "Pedestrians" else "Unknown" if m == "fallback" else f"{q:.1f} PCU",
                                "Wait": f"{w} s", "Sensor": m.capitalize(), "Score": d.scores[p]}
                               for p, (q, w), m in zip(C.PHASES, d.seen, [*d.quality, "normal"])])
        with st.form(f"check_form_{i}", border=False):
            left, right = ui.grid(f"inset_check_{i}", 6, 6)
            phase = left.radio("Which phase got green next?", [p for p in C.PHASES if p != d.from_phase], index=None, key=f"check_phase_{i}")
            rule = right.radio("Why?", RULES[:4], index=None, key=f"check_rule_{i}")
            if st.form_submit_button("Show the answer") and phase and rule:
                st.session_state.setdefault("check", {})[i] = (phase == d.to_phase, rule == d.rule)
            elif i not in st.session_state.get("check", {}) and (phase is None) != (rule is None):
                st.caption("Choose an answer to both questions first")
        if i in st.session_state.get("check", {}):
            a, b = st.session_state.check[i]
            st.markdown(f"**{'Both right' if a and b else 'One of two right' if a or b else 'Not this time'}.** From the log: "
                        f"{d.to_phase} got green. Rule: {d.rule}. {d.reason} {d.counterfactual}")


with ui.section("check", "Operator check"):
    st.markdown("Can a person tell what the controller will do, and why? These are three real decisions from the log of one simulated run. "
                "Asking operators questions like these is a way to test whether the explanations work. We have not run such a study yet.")
for i, d in enumerate(past_decisions(), 1):
    ask(i, d)
answers = st.session_state.get("check", {})
if len(answers) == 3:
    st.markdown(f"**You got {sum(a + b for a, b in answers.values())} of 6 answers right**")

with ui.section("ml", "Demand prediction"):
    m = model_metrics()
    if not m:
        st.info("The model has not been trained. SignalSense is using its moving-average forecast.")
    else:
        left, right = ui.grid("model", 5, 4)
        with left:
            better = m["mae_model"] < m["mae_repeat_last_window"]
            st.markdown(f"""
A gradient-boosting model predicts how many PCU will arrive on each approach in the next {C.PREDICT_HORIZON} s.

- **Average error of the model:** {m['mae_model']:.2f} PCU
- **Average error of repeating the last 15 s:** {m['mae_repeat_last_window']:.2f} PCU
- **Tested on:** {m['test_rows']:,} predictions from seeds the model never saw

The model is {'more' if better else 'less'} accurate than the simple baseline. Arrivals are random, so some error always remains.

**Inputs:** arrivals in each of the last four 15 s windows, the 60 s mean, the approach, and time since the start.
""")
            e, l = m["control_wait_s"]["ewma"], m["control_wait_s"]["ml"]
            st.markdown(f"**Which forecast runs the signal?** In separate test runs, average wait was {l:.1f} s with the ML forecast and {e:.1f} s with a "
                        f"moving average. The signal therefore uses the **{'ML forecast' if m['control_forecast'] == 'ml' else 'moving average'}**"
                        + (", and the ML forecast is shown as a prediction only." if m["control_forecast"] == "ewma" else "."))
        with right:
            top = max(m["sample_actual"] + m["sample_predicted"])
            fig = go.Figure([go.Scatter(x=m["sample_predicted"], y=m["sample_actual"], mode="markers", name="Test prediction",
                                        marker=dict(color=ui.LIVE, size=6, opacity=.5)),
                             go.Scatter(x=[0, top], y=[0, top], mode="lines", name="Perfect prediction", line=dict(color=ui.COLOURS["Fixed"], dash="dash"))])
            ui.chart(ui.style(fig, 360, "Actual PCU", "Predicted PCU").update_layout(hovermode="closest"), "ml_chart")

path = DATA / BANDIT_FILE
if path.exists():
    r = json.loads(path.read_text())
    with ui.section("lab", "Learning lab"):
        st.markdown("A bandit-based reinforcement learning experiment. Over 40 episodes it tries 12 combinations of queue weight, wait weight "
                    "and switch margin, and favours the ones that give less waiting. It cannot change the safety rules. These runs use the moving-average forecast.")
        h = pd.DataFrame(r["history"])
        fig = go.Figure([go.Scatter(x=h.episode, y=h.reward, mode="markers", name="Episode reward", marker=dict(color=ui.SOFT, size=8)),
                         go.Scatter(x=h.episode, y=h.reward.rolling(8, min_periods=1).mean(), mode="lines", name="8-episode average", line=dict(color=ui.LIVE, width=2.5))])
        ui.style(fig, 330, "Reward (closer to 0 is better)", "Episode").update_yaxes(rangemode="normal")
        ui.chart(fig, "bandit_chart")
        x, a, b = r["weights"], r["test_reward_learned"], r["test_reward_default"]
        verdict = "better than" if a > b + 1 else "worse than" if a < b - 1 else "about the same as"
        st.markdown(f"It chose queue weight {x['queue']}, wait weight {x['wait']} and margin {x['margin']}. On 20 unseen seeds its reward was {a:.1f}, "
                    f"{verdict} the default settings at {b:.1f}. The live signal keeps the default settings.")

with ui.section("limits", "Assumptions and limits"):
    st.markdown("""
- All results come from simulation. The one exception is the Camera page, which counts vehicles in a recorded street video. No data from a real signal has been used, and no field trial has been done.
- The corridor is three junctions in a straight row. Each junction is told exactly which vehicles are coming.
- Turning vehicles always give way to people on a crosswalk. Real drivers may not.
- Two simulators can move the traffic: a built-in one, and SUMO through TraCI where it is installed. Both use the same controller.
- Traffic runs in two lanes per approach. Real two-wheelers filter between vehicles, which would change discharge rates.
- An ambulance waits in its queue; other vehicles do not pull aside.
- PCU values are simplified prototype values and can be changed:
""")
    st.dataframe(pd.DataFrame([C.PCU], index=["PCU"]).rename(columns=C.KIND_LABEL), width="stretch")

with ui.section("pilot", "Path to deployment"):
    st.markdown("""
1. **Replay real counts.** Count the vehicles at one junction, from a video or by hand. Upload them on the Evidence page and compare the controllers on that traffic.
2. **Shadow mode.** Run SignalSense beside the existing signal. It only recommends, and controls nothing. Traffic engineers and police review its logged decisions.
3. **Supervised pilot at one junction.** An operator can take over at any time, and a certified signal controller enforces the clearance times independently.

No step has been done on a real junction yet. Linking several junctions, as on the Corridor page, would come after a successful pilot.
""")
