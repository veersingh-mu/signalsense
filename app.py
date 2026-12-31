import streamlit as st

from views import state, ui

st.set_page_config(page_title="SignalSense", page_icon=":material/traffic:", layout="wide")
ui.global_css()

PAGES = {
    "live": st.Page("views/live.py", title="Live Junction", icon=":material/traffic:", default=True),
    "camera": st.Page("views/camera.py", title="Camera", icon=":material/videocam:"),
    "evidence": st.Page("views/evidence.py", title="Evidence", icon=":material/query_stats:"),
    "corridor": st.Page("views/corridor.py", title="Corridor", icon=":material/linear_scale:"),
    "scenarios": st.Page("views/scenarios.py", title="Scenarios", icon=":material/tune:"),
    "how": st.Page("views/how_it_works.py", title="How It Works", icon=":material/account_tree:"),
    "report": st.Page("views/report.py", title="Report", icon=":material/summarize:"),
}
st.session_state.pages = PAGES
page = st.navigation(list(PAGES.values()), position="top")
if page.title != "Live Junction":
    state.pause()
page.run()
st.caption(("The vehicle counts come from a real video. The signal is simulated. " if page.title == "Camera" else "Results are simulated. ") + "The controller needs calibration with real junction data before any deployment. "
           "Team BYTEFORCE, Incursion 2027.")
