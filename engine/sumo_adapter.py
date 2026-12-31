"""Optional SUMO back end. SUMO moves the vehicles; SignalSense sets every signal through TraCI.

SumoJunction keeps Junction's interface, controllers, pedestrian model, safety timings and
metrics. Only arrivals, queues and vehicle movement come from SUMO.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import uuid
import weakref
from functools import lru_cache
from pathlib import Path

from . import config as C
from .simulator import Junction, Vehicle

NET = Path(__file__).parent / "sumo" / "junction.net.xml"
ARMS = "NESW"
LIGHT = {"green": "G", "amber": "y", "all_red": "r"}
ACCEL = {"two_wheeler": 3.0, "auto": 1.8, "car": 2.6, "bus": 1.2, "truck": 1.1, "ambulance": 2.6}


class SumoError(RuntimeError):
    """SUMO could not start or stopped responding."""


def sumo_binary(name: str = "sumo") -> str | None:
    try:
        import sumo
        found = shutil.which(name, path=os.path.join(sumo.SUMO_HOME, "bin"))
    except ImportError:
        found = None
    if not found and os.environ.get("SUMO_HOME"):
        found = shutil.which(name, path=os.path.join(os.environ["SUMO_HOME"], "bin"))
    return found or shutil.which(name)


@lru_cache(maxsize=1)
def available() -> bool:
    try:
        import traci  # noqa: F401
    except ImportError:
        return False
    binary = sumo_binary()
    if not NET.exists() or not binary:
        return False
    try:        # an installed SUMO can still fail to start, for example when a system library is missing
        return subprocess.run([binary, "--version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _shutdown(connection, process) -> None:
    try:
        connection.close(False)
    except Exception:       # already gone; the process check below still applies
        pass
    if process and process.poll() is None:
        process.kill()


def connect(net: Path, seed: int):
    """Start SUMO on a network. Returns the connection, the values to watch, its errors, and how to shut it down."""
    if not available():
        raise SumoError("SUMO is not installed.")
    import traci
    import traci.constants as tc
    errors = (traci.TraCIException, traci.FatalTraCIError, OSError)
    label = uuid.uuid4().hex
    command = [sumo_binary(), "-n", str(net), "--step-length", "1", "--seed", str(seed),
               "--time-to-teleport", "-1", "--no-step-log", "true", "--no-warnings", "true",
               "--collision.action", "warn", "--collision.check-junctions", "true"]
    try:
        traci.start(command, label=label, numRetries=20, stdout=subprocess.DEVNULL)
        sumo = traci.getConnection(label)
    except errors as e:
        raise SumoError(f"SUMO did not start: {e}") from e
    return sumo, [tc.VAR_ROAD_ID, tc.VAR_LANE_INDEX, tc.VAR_LANEPOSITION], errors, (_shutdown, sumo, getattr(sumo, "_process", None))


def add_vehicle_types(s) -> None:
    for kind, length in C.LENGTH_M.items():
        s.vehicletype.copy("DEFAULT_VEHTYPE", kind)
        s.vehicletype.setLength(kind, length)
        s.vehicletype.setMinGap(kind, C.GAP_M)
        s.vehicletype.setMaxSpeed(kind, C.SPEED_MPS)
        s.vehicletype.setAccel(kind, ACCEL[kind])


def light_state(j, links) -> str:
    """One letter per link (from arm, to arm). A turn across people who are crossing stays red until it is clear."""
    light = LIGHT[j.light]
    return "".join(light if a == j.phase and not ((to - a) % 4 != 2 and j.t < j.yield_until[to]) else "r" for a, to in links)


def v_at_line(v: Vehicle, phase: int) -> bool:
    return v.approach == phase and v.x < C.NEAR_STOP_LINE_M / 4


class SumoJunction(Junction):
    def __init__(self, scenario, demand, controller, seed: int = C.DEFAULT_SEED):
        super().__init__(scenario, demand, controller)
        self.sumo, self._vars, self._errors, close = connect(NET, seed)
        self.close = weakref.finalize(self, *close)
        self._moving: dict[str, Vehicle] = {}
        self.collisions = 0
        try:
            self._prepare()
        except self._errors as e:
            self.close()
            raise SumoError(f"SUMO setup failed: {e}") from e

    def _prepare(self) -> None:
        s = self.sumo
        self.arm_length = [s.lane.getLength(f"{n}_in_0") for n in ARMS]
        self.links = [(ARMS.index(link[0][0][0]), ARMS.index(link[0][1][0])) for link in s.trafficlight.getControlledLinks("C")]
        add_vehicle_types(s)
        for i, n in enumerate(ARMS):
            for turn, k in C.EXIT_AFTER.items():
                s.route.add(f"{n}_{turn}", [f"{n}_in", f"{ARMS[(i + k) % 4]}_out"])

    def step(self) -> None:
        if not self.close.alive:
            raise SumoError("This SUMO run has ended.")
        try:
            super().step()
        except self._errors as e:
            self.close()
            raise SumoError(f"SUMO stopped: {e}") from e
        if self.t >= self.duration:
            self.close()

    def _spawn(self, approach: int, kind: str, turn: str) -> None:
        super()._spawn(approach, kind, turn)
        v = self.vehicles[-1]
        self.sumo.vehicle.add(str(v.id), f"{ARMS[approach]}_{turn}", kind, departLane="best", departSpeed="max")

    def _move(self) -> None:
        s = self.sumo
        s.trafficlight.setRedYellowGreenState("C", light_state(self, self.links))
        s.simulationStep()
        self.collisions += s.simulation.getCollidingVehiclesNumber()

        for v in self.crossing:
            if self.t - v.released_at >= C.CROSSING_S:
                v.state = "exited"
        self.crossing = [v for v in self.crossing if v.state == "crossing"]

        for name in s.simulation.getDepartedIDList():
            v = self.vehicles[int(name)]
            self.backlog[v.approach].remove(v)
            v.state, v.x = "queued", self.arm_length[v.approach]
            self._moving[name] = v
            s.vehicle.subscribe(name, self._vars)
        for waiting in self.backlog:
            for v in waiting:
                v.waited += 1

        self.released_now = []
        self.lanes = [[[] for _ in range(C.LANES)] for _ in C.APPROACHES]
        for name, v in list(self._moving.items()):
            road, lane, position = (s.vehicle.getSubscriptionResults(name).get(k) for k in self._vars)
            if road != f"{ARMS[v.approach]}_in":
                del self._moving[name]
                s.vehicle.unsubscribe(name)
                v.state, v.released_at = "crossing", self.t
                self.crossing.append(v)
                self.released_now.append(v)
                self.released += 1
                continue
            x = max(0.0, self.arm_length[v.approach] - position)
            if v.x - x < 1:
                v.waited += 1
            v.x, v.lane = x, lane
            self.lanes[v.approach][lane].append(v)
        for arm in self.lanes:
            for row in arm:
                row.sort(key=lambda v: v.x)
                self.yield_s += bool(row) and self.light == "green" and v_at_line(row[0], self.phase) and self.must_yield(row[0])
