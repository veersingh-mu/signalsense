# SignalSense

An adaptive traffic signal for Indian junctions, by team BYTEFORCE for Incursion 2027 (Sector 5: Survival City).

Fixed signals give the same green time whether a road is empty or full. SignalSense measures queues and waiting time, predicts arrivals, and decides every second which approach should go next. The app runs it beside a fixed signal facing exactly the same traffic.

**Website:** [signalsense-byteforce.streamlit.app](https://signalsense-byteforce.streamlit.app/)

**Video (3:46, with sound):** [watch the demo](https://cdn.jsdelivr.net/gh/veersingh-mu/signalsense@282e5c5/docs/signalsense-demo.mp4)

[![A normal signal and SignalSense, side by side with the same traffic](docs/signalsense-demo.jpg)](https://cdn.jsdelivr.net/gh/veersingh-mu/signalsense@282e5c5/docs/signalsense-demo.mp4)

All results in the video come from simulation. The street clip is recorded, not live.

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

The fan of glass cards on the first screen is drawn with [Three.js](https://github.com/mrdoob/three.js) (MIT). Its source is `frontend/hero.js`, and the pictures on the cards are screenshots of this app.

## Test it

```bash
pytest
```

## Regenerate the data

```bash
python scripts/train_model.py     # demand model and its test error
python scripts/run_evidence.py    # every scenario, controller and corridor mode x 20 seeds
python scripts/run_prediction_check.py     # the same traffic with the forecast on and off
python scripts/train_bandit.py    # learning lab
python scripts/run_evidence.py --sumo      # optional: the same experiment in SUMO, 10 seeds
python scripts/build_sumo_network.py       # optional: rebuild the SUMO junction
python scripts/build_sumo_corridor.py      # optional: rebuild the SUMO corridor
python scripts/make_sample_counts.py       # optional: rebuild the sample count file
```

Run them in this order: the evidence uses whichever forecast the first script finds better.

## Architecture

| Folder | Purpose |
|---|---|
| `engine/` | Simulation, controllers, prediction and metrics. No Streamlit code. |
| `engine/sumo_adapter.py`, `engine/sumo/` | SUMO connection through TraCI, and the junction network |
| `engine/sensing.py` | Sensor noise, and the data-quality score of each approach |
| `engine/explain.py` | The rule behind each decision, the counterfactual, the log and the operator check |
| `engine/corridor.py`, `engine/sumo_corridor.py` | Three linked junctions, in the built-in simulator and in SUMO |
| `engine/replay.py` | Reads uploaded counts and replays them |
| `engine/camera.py` | Replays the vehicle counts from the recorded video |
| `views/` | The seven pages and the live-run state |
| `components/junction/` | Animated canvas in plain JavaScript |
| `components/live_chart/` | Plotly charts that update in place during a live run |
| `services/` | Weather, air quality and road speed (context only)|
| `data/` | Trained model, saved results and `sample_counts_not_real.csv` |
| `docs/` | Demo video and its preview picture |

The loop is Sense, Guard, Score, Actuate, repeated every simulated second.

```text
vehicle score    = 0.5 x min((queue + predicted 15 s arrivals) / 40, 1) + 0.3 x min(longest wait / 90, 1)
pedestrian score = 0.3 x min(0.5 x count / 20 + 0.5 x longest wait / 60, 1)
```

Guards come before the score: sensor failure, ambulance, pedestrian wait (60 s), then starved approaches (180 s). Amber (3 s) and all-red (2 s) are never shortened. All constants are in `engine/config.py`.

## Five research gaps

Our literature review of the papers below pointed to five gaps. This is how the prototype handles each one. Every number is a mean from our own simulation runs (20 seeds, or 10 in SUMO), saved in `data/`.

| Gap | What SignalSense does | What we measured |
|---|---|---|
| **1. Poor sensing without a fallback.** Bapodara et al. report 65% accuracy for vehicle classification and PCU counting. | Scores each approach's data from 0 to 1. Below 0.7 it blends the count with the recent average. Below 0.4 that road gets fixed timing, and healthy roads stay adaptive. | When a sensor fails, average wait is 50.0 s with the fallback and 58.0 s without. **With 35% noise the fallback made it worse:** 49.9 s with it, 45.1 s without, 82.4 s with fixed timing. |
| **2. Can operators understand the controller?** | Shows every score, the rule that fired and what fixed timing would have done. Adds an operator override, a CSV decision log and a 3-question operator check. | Not measured. No operators have taken the check yet. |
| **3. Pedestrians barely handled.** Liu et al. include pedestrian access. | A queue at each crosswalk, a 60 s wait limit, and turning vehicles that give way. | Average wait fell for vehicles and pedestrians in 7 of 7 scenarios against fixed timing. The longest pedestrian wait was longer in 5 of 7. |
| **4. Mostly one junction.** Agrahari et al. review single and multiple junction methods; Arteaga et al. test one isolated junction. | A 3-junction corridor. Each junction tells the next what is coming, and the wait limits stay active. | Corridor travel time is 434.9 s all fixed, 145.1 s independent and 130.7 s coordinated. In SUMO: 459.8, 172.3 and 159.7 s. |
| **5. Mostly simulation.** Mishra et al. use real congestion data from Delhi, but test their control in simulation. Agarwal et al. note that fixed and actuated signals still dominate in countries such as India. | Upload real counts on the Evidence page and replay them. How It Works sets out the path: replay, shadow mode, supervised pilot. | Not measured. The included sample file is not real data. |

**Sources**

- S. Bapodara, S. Mesvani, M. Chaturvedi, P. Rajput (2023). Traffic Congestion and Emergency Vehicle Responsive Traffic Signal Control in Resource Constrained Environment. ESDC 2023. [doi:10.1109/esdc56251.2023.10149873](https://doi.org/10.1109/esdc56251.2023.10149873)
- S. Mishra, V. Singh, A. Gupta, D. Bhattacharya, A. Mudgal (2022). Adaptive traffic signal control for developing countries using fused parameters derived from crowd-source data. Transportation Letters 15(4). [doi:10.1080/19427867.2022.2050493](https://doi.org/10.1080/19427867.2022.2050493)
- L.-J. Liu, H. Si, H. R. Karimi (2024). Intelligent emergency traffic signal control system with pedestrian access. Information Sciences 679, 120805. [doi:10.1016/j.ins.2024.120805](https://doi.org/10.1016/j.ins.2024.120805)
- A. Agrahari, M. M. Dhabu, P. S. Deshpande, A. Tiwari, M. A. Baig, A. D. Sawarkar (2024). Artificial Intelligence-Based Adaptive Traffic Signal Control System: A Comprehensive Review. Electronics 13(19), 3875. [doi:10.3390/electronics13193875](https://doi.org/10.3390/electronics13193875)
- V. M. Madrigal Arteaga, J. R. Pérez Cruz, A. Hurtado-Beltrán, J. Trumpold (2022). Efficient Intersection Management Based on an Adaptive Fuzzy-Logic Traffic Signal. Applied Sciences 12(12), 6024. [doi:10.3390/app12126024](https://doi.org/10.3390/app12126024)
- A. Agarwal, D. Sahu, R. Mohata, K. Jeengar, A. Nautiyal, D. K. Saxena (2024). Dynamic traffic signal control for heterogeneous traffic conditions using Max Pressure and Reinforcement Learning. Expert Systems with Applications 254, 124416. [doi:10.1016/j.eswa.2024.124416](https://doi.org/10.1016/j.eswa.2024.124416)

## Limitations

- **All results come from simulation.** Traffic, sensors and junction layout are simulated. The one exception is the Camera page, which counts vehicles in a recorded street video. Results need calibration with real junction data.
- **The corridor is only 3 junctions**, in a straight row, and each junction is told exactly which vehicles are coming.
- **No field trial has been done.**
- The operator check has not been tried with real operators. It shows how understanding could be tested.
- Turning vehicles always give way to people on a crosswalk. Real drivers may not.
- PCU values, idle fuel rates and CO2 factors are simplified and configurable.
- Two lanes per approach; two-wheelers do not filter between vehicles.
- Ambulances wait in their queue, and automatic priority is off on a road whose sensor has failed.
- The wait limits trigger a change; they do not guarantee a maximum wait.
- In SUMO runs, vehicles move in SUMO, while pedestrians and sensors are still SignalSense's own models.

## 90-second demo

1. Open **Live Junction** and press **Run guided demo**. Both signals get the same traffic.
2. At 3:00, compare the queues.
3. At 5:00, an ambulance arrives from the South at both junctions. Point out the red outline and the stated reason.
4. At 6:30, the East sensor fails. East gets fixed timing, the other roads stay adaptive, then East recovers.
5. At 8:00 the run pauses with the comparison. Open **Evidence** for all seven scenarios, and **Corridor** for three junctions in a row.
