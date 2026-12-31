"""Every constant used by SignalSense lives here."""
from __future__ import annotations

from dataclasses import dataclass

APPROACHES = ["North", "East", "South", "West"]
PHASES = APPROACHES + ["Pedestrians"]
PED = 4

DEFAULT_DURATION = 900
DEFAULT_SEED = 101
DEFAULT_SCENARIO = "unbalanced"

# Simplified, configurable prototype values (not field-calibrated).
PCU = {"two_wheeler": 0.5, "auto": 1.0, "car": 1.0, "bus": 2.2, "truck": 2.2, "ambulance": 1.2}
LENGTH_M = {"two_wheeler": 2.5, "auto": 3.2, "car": 4.5, "bus": 10.5, "truck": 8.5, "ambulance": 5.5}
KIND_LABEL = {"two_wheeler": "Two-wheeler", "auto": "Auto", "car": "Car", "bus": "Bus",
              "truck": "Truck", "ambulance": "Ambulance"}
STANDARD_MIX = {"two_wheeler": 0.45, "auto": 0.15, "car": 0.30, "bus": 0.05, "truck": 0.05}
TWO_WHEELER_MIX = {"two_wheeler": 0.60, "auto": 0.18, "car": 0.12, "bus": 0.06, "truck": 0.04}
MIXES = {"Standard": STANDARD_MIX, "Two-wheeler-heavy": TWO_WHEELER_MIX}
TURN_SHARE = {"left": 0.2, "straight": 0.6, "right": 0.2}
EXIT_AFTER = {"left": 1, "straight": 2, "right": 3}   # arms clockwise from the approach a vehicle came in on

# Road and vehicle movement
LANES = 2
STORAGE_M = 200.0
SPEED_MPS = 10.0
GAP_M = 2.0
STOP_LINE_TOLERANCE_M = 1.0
START_LOSS_S = 2
HEADWAY_S_PER_PCU = 2.0
CROSSING_S = 4
NEAR_STOP_LINE_M = 20.0

# Signal safety timings
AMBER_S = 3
ALL_RED_S = 2
PED_PHASE_S = 20
PED_WALK_S = 8
PED_CROSS_S = 12          # time to reach the far kerb
TURN_YIELD_S = 6          # turning vehicles wait until people have cleared the lanes they turn into

# Adaptive controller
A_QUEUE = 0.5
B_WAIT = 0.3
C_PED = 0.3
SWITCH_MARGIN = 0.45
MIN_GREEN = 7
MAX_GREEN = 60
GUARD_MIN_GREEN = 20
STARVATION_LIMIT = 180
PED_WAIT_LIMIT = 60
PREDICT_HORIZON = 15
SENSOR_RECOVERY = 10
MIN_SWITCH_SCORE = 0.02
QUEUE_NORM_PCU = 40
WAIT_NORM_S = 90
PED_COUNT_NORM = 20
PED_WAIT_NORM_S = 60
EWMA_KEEP = 0.95
PREDICT_EVERY_S = 5

# Data quality (engine/sensing.py)
QUALITY_NORMAL = 0.7
QUALITY_FALLBACK = 0.4
QUALITY_WINDOW_S = 20
STALE_AFTER_S = 5
STUCK_AFTER_S = int(STORAGE_M / SPEED_MPS) + 5      # longer than any vehicle needs to reach the stop line
JUMP_LIMIT_PCU = LANES * max(PCU.values())     # one of the largest vehicles joining or leaving in every lane, each second
NOISE_DRIFT_KEEP = 0.98
NOISE_DROP_SHARE = 0.2                         # a sensor with 35% count error also loses 7% of its readings
DEGRADED_MIN_GREEN = 12
DEGRADED_MAX_GREEN = 50

# Baselines
FIXED_GREEN_S = 30
FIXED_RED_S = 3 * (FIXED_GREEN_S + AMBER_S + ALL_RED_S) + PED_PHASE_S + ALL_RED_S     # red a road gets in the fixed plan
LOST_TIME_S = 50
MANUAL_SENSOR_FAIL_S = 60

# Estimate assumptions
IDLE_L_PER_H = {"two_wheeler": 0.2, "auto": 0.3, "car": 0.6, "bus": 2.5, "truck": 2.5, "ambulance": 0.8}
CO2_KG_PER_L = {"two_wheeler": 2.31, "auto": 2.31, "car": 2.31, "bus": 2.68, "truck": 2.68, "ambulance": 2.68}

# Corridor: three junctions in a row, west to east
CORRIDOR_N = 3
CORRIDOR_SPACING_M = 300.0
CORRIDOR_TRAVEL_S = int(CORRIDOR_SPACING_M / SPEED_MPS)
CORRIDOR_MAIN_PCU_H = (600, 450)               # entering from the west end, and from the east end
CORRIDOR_SIDE_PCU_H = 250                      # on every side road
CORRIDOR_PED_PER_H = 300                       # at every junction
CORRIDOR_THROUGH = 0.5                         # of main-road vehicles drive the whole corridor
CORRIDOR_DRAIN_S = 900                         # extra time for the last vehicles to get through
PLATOON_MIN_PCU = 3
PLATOON_NORM_PCU = 10
PLATOON_WINDOW_S = (-4, 12)                    # around the expected arrival, wide enough for amber, all-red and moving off
G_PLATOON = 0.3
CORRIDOR_MODES = {"fixed": "All fixed", "adaptive_independent": "Independent adaptive", "adaptive_coordinated": "Coordinated adaptive"}

EVIDENCE_SEEDS = list(range(101, 121))
CONTROLLERS = {"fixed": "Fixed", "tuned": "Tuned fixed", "adaptive": "Adaptive"}
NO_FALLBACK = "adaptive_no_fallback"           # the same controller, but it believes every reading

JUNCTIONS = {
    "Silk Board, Bengaluru": (12.9177, 77.6238),
    "Swargate, Pune": (18.5018, 73.8636),
    "Vasai West, Maharashtra": (19.3800, 72.8300),
}


@dataclass(frozen=True)
class Weights:
    """Tunable part of the controller. Safety guards are deliberately not here."""
    queue: float = A_QUEUE
    wait: float = B_WAIT
    ped: float = C_PED
    margin: float = SWITCH_MARGIN


@dataclass(frozen=True)
class Scenario:
    id: str
    name: str
    description: str
    demand_pcu_h: tuple[int, ...]
    mix: dict[str, float]
    ped_per_h: int
    sensor_fail: tuple[int, int] | None = None
    sensor_fail_approach: int = 1
    sensor_noise: float = 0.0
    ped_share: tuple[float, ...] = (0.25, 0.25, 0.25, 0.25)      # of pedestrians, by crosswalk


SCENARIOS = {s.id: s for s in [
    Scenario("low", "Low", "Quiet roads on every approach.", (200, 180, 150, 120), STANDARD_MIX, 150),
    Scenario("peak", "Peak", "Heavy traffic from all four sides.", (600, 550, 450, 400), STANDARD_MIX, 400),
    Scenario("unbalanced", "Unbalanced", "North carries most of the traffic.", (1000, 350, 250, 200), STANDARD_MIX, 250),
    Scenario("mixed", "Mixed", "Two-wheeler-heavy traffic with many pedestrians.", (550, 500, 400, 400), TWO_WHEELER_MIX, 700),
    Scenario("sensor_failure", "Sensor failure", "Peak traffic; the East sensor fails from 300 to 600 s.",
             (600, 550, 450, 400), STANDARD_MIX, 400, (300, 600)),
    Scenario("noisy", "Noisy sensors (35% error)", "Peak traffic, but every count is wrong by 35% on average.",
             (600, 550, 450, 400), STANDARD_MIX, 400, sensor_noise=0.35),
    Scenario("school", "School crossing peak", "Busy roads and 1,500 pedestrians an hour, over half of them at the East crosswalk.",
             (500, 400, 400, 300), STANDARD_MIX, 1500, ped_share=(0.10, 0.55, 0.10, 0.25)),
]}
