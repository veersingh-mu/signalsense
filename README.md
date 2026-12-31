# SignalSense

An adaptive traffic signal for Indian junctions, by team BYTEFORCE for Incursion 2027 (Sector 5: Survival City).

Fixed signals give the same green time whether a road is empty or full. SignalSense measures queues and waiting time, predicts arrivals, and decides every second which approach should go next. The app runs it beside a fixed signal facing exactly the same traffic.

**Website:** [signalsense-byteforce.streamlit.app](https://signalsense-byteforce.streamlit.app/)

**Video (2:39, with sound):** [watch the demo](https://cdn.jsdelivr.net/gh/veersingh-mu/signalsense@0a735e2/docs/signalsense-demo.mp4)

[![The same ambulance under fixed timing and under SignalSense](docs/signalsense-demo.jpg)](https://cdn.jsdelivr.net/gh/veersingh-mu/signalsense@0a735e2/docs/signalsense-demo.mp4)

All results in the video come from simulation.

## Run it

Python 3.11 is recommended.

```bash
git clone https://github.com/veersingh-mu/signalsense.git
cd signalsense
pip install -r requirements.txt
streamlit run app.py --server.port 5000 --server.address 0.0.0.0 --server.headless true
```

No login, API key or SUMO installation is needed. For live road speed, set `TOMTOM_API_KEY` as an environment variable.

## Use SUMO (optional)

On Linux, and in the [live app](https://signalsense-byteforce.streamlit.app/), SUMO is already included. On Windows or macOS, install it with:

```bash
pip install -r requirements-sumo.txt
```

Restart the app and choose **SUMO via TraCI** under Simulator on the Live Junction page. SUMO then moves every vehicle, and SignalSense reads the queues and sets the signals through TraCI. Without SUMO, or if it stops responding, the app uses its built-in simulator.

## Change the interface (optional)

The status row, metric cards, score bars, alerts and tables use [Astryx](https://github.com/meta/astryx), an open source design system (MIT). Their source is in `frontend/`, and the built files in `components/panels/` are included, so Node.js is needed only to change them:

```bash
cd frontend
npm install
npm run build
```

The line drawing on How It Works is made with [Hairline](https://github.com/lucasmarkes/hairline) (MIT). Its source is `components/crossroads/crossroads.js` and needs no build step.

The split-flap digits on the clock and the results board are adapted from [Split Flap Text](https://21st.dev/@kokonutd/components/kokonut-split-flap-text) by Kokonut UI (MIT), found on [21st.dev](https://21st.dev). Their source is `frontend/flap.jsx`.

## Test it

```bash
pytest
```

## Regenerate the data

```bash
python scripts/train_model.py     # demand model and its test error
python scripts/run_evidence.py    # every scenario and controller x 20 seeds
python scripts/train_bandit.py    # learning lab
python scripts/run_evidence.py --sumo      # optional: the same experiment in SUMO, 10 seeds
python scripts/build_sumo_network.py       # optional: rebuild the SUMO junction
```

Run them in this order: the evidence uses whichever forecast the first script finds better.

## Architecture

| Folder | Purpose |
|---|---|
| `engine/` | Simulation, controllers, prediction and metrics. No Streamlit code. |
| `engine/sumo_adapter.py`, `engine/sumo/` | SUMO connection through TraCI, and the junction network |
| `views/` | The four pages and the live-run state |
| `components/junction/` | Animated canvas in plain JavaScript |
| `components/live_chart/` | Plotly charts that update in place during a live run |
| `services/` | Weather, air quality and road speed (context only)|
| `data/` | Trained model and saved results |
| `docs/` | Demo video and its preview picture |

The loop is Sense, Guard, Score, Actuate, repeated every simulated second.

```text
vehicle score    = 0.5 x min((queue + predicted 15 s arrivals) / 40, 1) + 0.3 x min(longest wait / 90, 1)
pedestrian score = 0.3 x min(0.5 x count / 20 + 0.5 x longest wait / 60, 1)
```

Guards come before the score: sensor failure, ambulance, pedestrian wait (120 s), then starved approaches (180 s). Amber (3 s) and all-red (2 s) are never shortened. All constants are in `engine/config.py`.

## Assumptions and limits

- Traffic, sensors and junction layout are simulated. The one exception is the Camera page, which counts vehicles in a recorded street video. Results need calibration with real junction data.
- PCU values, idle fuel rates and CO2 factors are simplified and configurable.
- Two lanes per approach; two-wheelers do not filter between vehicles.
- Ambulances wait in their queue, and automatic priority is off during sensor fallback.
- The wait limits trigger a change; they do not guarantee a maximum wait.
- One junction only. Green waves across junctions are future work.
- In SUMO runs, vehicles move in SUMO, while pedestrians and sensors are still SignalSense's own models.

## 90-second demo

1. Open **Live Junction** and press **Run guided demo**. Both signals get the same traffic.
2. At 3:00, compare the queues.
3. At 5:00, an ambulance arrives from the South at both junctions. Point out the red outline and the stated reason.
4. At 6:30, the East sensor fails. SignalSense returns to fixed timing, then recovers.
5. At 8:00 the run pauses with the comparison. Open **Evidence** for all five scenarios.
