import streamlit as st

from engine import config as C
from views import state, ui

st.title("Scenarios", anchor=False)
st.markdown("Pick a ready-made situation, or set the traffic yourself")


def show(s):
    with st.container(key=f"row_{s.id}"):
        name, text, demand, go = ui.grid(s.id, 3, 3, 3, 3, vertical_alignment="center")
    name.header(s.name, anchor=False)
    text.markdown(s.description.rstrip("."))
    n, e, so, w = s.demand_pcu_h
    demand.caption(f"North {n:,}, East {e:,}, South {so:,}, West {w:,} PCU/h  \n{s.ped_per_h} pedestrians/h")
    with go:
        if st.button("Open in Live Junction", key=f"open_{s.id}", width="stretch"):
            state.new_run(s)
            st.switch_page(st.session_state.pages["live"])


with st.container(gap=None):
    for s in C.SCENARIOS.values():
        show(s)

with st.container(key="panel_custom"):
    st.subheader("Custom scenario", anchor=False)
    with st.form("custom_form", border=False):
        demand = [col.slider(f"{a} (PCU/h)", 100, 1200, d, 50) for col, a, d in zip(ui.grid("inset_demand", 3, 3, 3, 3), C.APPROACHES, (700, 400, 300, 300))]
        c = ui.grid("inset_rest", 3, 3, 3, 3)
        peds = c[0].slider("Pedestrians per hour", 0, 900, 300, 50)
        mix = c[1].selectbox("Vehicle mix", list(C.MIXES))
        minutes = c[2].select_slider("Duration (minutes)", [5, 10, 15, 20, 30], 15)
        seed = c[3].number_input("Seed", 1, 99999, C.DEFAULT_SEED)
        if st.form_submit_button("Run this scenario", type="primary"):
            scenario = C.Scenario("custom", "Custom", "Your own traffic.", tuple(demand), C.MIXES[mix], peds)
            st.session_state.custom = dict(scenario=scenario, seed=int(seed), duration=minutes * 60)
            state.new_run(**st.session_state.custom, running=True)
            st.switch_page(st.session_state.pages["live"])
    st.caption("Total demand above roughly 2,500 PCU/h is more than this junction can clear, whichever controller runs it.")
