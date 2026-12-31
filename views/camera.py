import pandas as pd
import streamlit as st

from components import camera_view
from engine import camera
from engine import config as C
from views import ui

SIDE = {"right": "Moving right", "left": "Moving left"}


@st.cache_data
def load():
    recording = camera.load()
    return recording, camera.replay(recording)


recording, rows = load()
st.title("Camera", anchor=False)
st.markdown("Real street traffic, counted, and the signal's decision")
st.markdown(f"**Recorded video, not live.** A {recording['seconds']} s clip that repeats")
camera_view(data={"seconds": recording["seconds"], "in_view": recording["in_view"], "passed": recording["passed"], "rows": rows},
            key="camera", default=None)

with ui.section("real", "What is real here"):
    st.markdown(f"""
- **Real:** the street, the vehicles and their counts. The video is {recording["seconds"]} s long and repeats.
- **Simulated:** the East and West roads, the pedestrians and the signal.
- This street has no signal in view. Each side of it stands in for one road of a junction.
- The recorded vehicles cannot obey our signal, and most are moving. For these two roads, "queued" means every vehicle inside the thin outline, and "wait" means how long that side has been held on red.
""")

passed, frames = recording["check"]["passed"], recording["check"]["in_view"]
with ui.section("accuracy", "How accurate are the counts?"):
    seen, found = (sum(p[k] for p in passed.values()) for k in ("by_eye", "matched"))
    extra = sum(p["computer"] - p["matched"] for p in passed.values())
    wrong = sum(p["matched"] - p["right_type"] for p in passed.values())
    st.markdown(f"An AI assistant made a separate count from still pictures, before looking at the detector's answer. No person has checked it yet. Of {seen} vehicles "
                f"that crossed a line on the road, the detector found {found}. It missed {seen - found}, added {extra} that should "
                f"not count, and gave {wrong} the wrong type.")
    ui.table(pd.DataFrame([{"Side": SIDE[k], "In the pictures": p["by_eye"], "Found by detector": p["matched"],
                            "Missed": p["by_eye"] - p["matched"], "Added": p["computer"] - p["matched"]} for k, p in passed.items()]), "passed")
    gaps = [abs(camera.pcu(f["computer"]) - camera.pcu(f["by_eye"])) for f in frames]
    st.markdown(f"Of the 15 misses, 14 are two-wheelers, often hidden behind larger vehicles. The traffic in view was also checked in "
                f"{len(frames) // 2} pictures: the average gap was {sum(gaps) / len(gaps):.1f} PCU, on an average of "
                f"{sum(camera.pcu(f['by_eye']) for f in frames) / len(frames):.1f} PCU.")
    ui.table(pd.DataFrame([{"Second": str(f["t"]), "Side": SIDE[f["side"]], "Vehicles in picture": sum(f["by_eye"].values()),
                            "Vehicles detected": sum(f["computer"].values()), "PCU in picture": camera.pcu(f["by_eye"]),
                            "PCU detected": camera.pcu(f["computer"])} for f in frames]), "in_view")
    st.caption("One rule was changed after this check: a vehicle that stands still for more than 8 s while others pass is treated as parked. "
               "That brought the average gap down from 1.2 to 0.9 PCU. "
               "One daytime video from one street cannot show how well this works at night, in rain or from another camera.")

with ui.section("sources", "Video and model"):
    st.markdown("""
- Video: [Karthick s on Pexels](https://www.pexels.com/video/28925595/), shortened to 28 s, with boxes added
- Vehicle detector: [UVH-26 RT-DETRv2-S](https://huggingface.co/iisc-aim/UVH-26) from the Indian Institute of Science, trained on Indian traffic
- The counting was done once, ahead of time. This page replays the saved counts and runs the same signal rules as the Live Junction page.
""")
