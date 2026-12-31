"""One-second-step junction model shared by every controller."""
from __future__ import annotations

from dataclasses import dataclass

from . import config as C
from . import metrics
from .demand import Demand
from .sensing import Sensors


@dataclass
class Vehicle:
    id: int
    kind: str
    approach: int
    turn: str
    arrived_at: int
    lane: int = -1
    x: float = C.STORAGE_M
    waited: int = 0
    state: str = "backlog"           # backlog, queued, crossing, exited
    released_at: int | None = None

    @property
    def pcu(self) -> float:
        return C.PCU[self.kind]

    @property
    def spacing(self) -> float:
        return C.LENGTH_M[self.kind] + C.GAP_M


@dataclass
class Pedestrian:
    id: int
    arrived_at: int
    served_at: int | None = None


@dataclass
class Decision:
    t: int
    from_phase: str
    to_phase: str
    trigger: str
    scores: dict[str, float]
    reason: str


class Junction:
    """`t` is the next second to simulate; it equals the number of completed steps."""

    def __init__(self, scenario: C.Scenario, demand: Demand, controller):
        self.scenario, self.demand, self.controller = scenario, demand, controller
        self.duration = demand.duration
        self.t = 0
        self.vehicles: list[Vehicle] = []
        self.pedestrians: list[Pedestrian] = []
        self.waiting_peds: list[Pedestrian] = []
        self.lanes = [[[] for _ in range(C.LANES)] for _ in C.APPROACHES]
        self.backlog: list[list[Vehicle]] = [[] for _ in C.APPROACHES]
        self.crossing: list[Vehicle] = []
        self.next_release = [[0.0] * C.LANES for _ in C.APPROACHES]
        self.phase, self.light, self.since = 0, "green", 0   # light: green, amber, all_red
        self.next_phase = 0
        self.last_green_end = [0] * len(C.PHASES)
        self.sensor_ok = [True] * 4
        self.manual_fail_until = [0] * 4
        self.sensors = Sensors(demand.seed, scenario.sensor_noise)
        self.readings = [None] * 4
        self.arrived_pcu = [0.0] * 4
        self.released = 0
        self.queue_sum = 0.0
        self.queue_history: list[float] = []
        self.decisions: list[Decision] = []
        self.released_now: list[Vehicle] = []
        self.served_now = 0
        self._ai = self._pi = 0
        self._pending: list[tuple[int, str]] = []

    # ---- external events -------------------------------------------------
    def add_ambulance(self, approach: int, turn: str = "straight") -> None:
        self._pending.append((approach, turn))

    def set_sensor_ok(self, approach: int, ok: bool) -> None:
        self.manual_fail_until[approach] = 0 if ok else 10 ** 9

    def fail_sensor(self, approach: int, seconds: int = C.MANUAL_SENSOR_FAIL_S) -> None:
        self.manual_fail_until[approach] = self.t + seconds

    # ---- measurements ----------------------------------------------------
    def lane_vehicles(self, a: int) -> list[Vehicle]:
        return [v for lane in self.lanes[a] for v in lane]

    def queue_pcu(self, a: int) -> float:
        return (sum(v.pcu for v in self.lane_vehicles(a) if v.waited > 0)
                + sum(v.pcu for v in self.backlog[a]))

    def longest_wait(self, a: int) -> int:
        return max((v.waited for v in self.lane_vehicles(a) + self.backlog[a]), default=0)

    def vehicle_near(self, a: int) -> bool:
        return any(v.x < C.NEAR_STOP_LINE_M for v in self.lane_vehicles(a))

    def ambulances(self) -> list[Vehicle]:
        found = [v for a in range(4) for v in self.lane_vehicles(a) + self.backlog[a] if v.kind == "ambulance"]
        return sorted(found, key=lambda v: (v.arrived_at, v.id))

    def longest_ped_wait(self) -> int:
        return self.t - self.waiting_peds[0].arrived_at if self.waiting_peds else 0

    @property
    def elapsed(self) -> int:
        """Seconds the current light has shown, counting the current one."""
        return self.t - self.since + 1

    # ---- simulation ------------------------------------------------------
    def step(self) -> None:
        if self.t >= self.duration:
            return
        self._arrivals()
        self._move()
        self._serve_pedestrians()
        self._sense()
        self._signals()
        total = sum(self.queue_pcu(a) for a in range(4))
        self.queue_sum += total
        self.queue_history.append(total)
        self.t += 1

    def _spawn(self, approach: int, kind: str, turn: str) -> None:
        v = Vehicle(len(self.vehicles), kind, approach, turn, self.t)
        self.vehicles.append(v)
        self.backlog[approach].append(v)
        self.arrived_pcu[approach] += v.pcu

    def _arrivals(self) -> None:
        self.arrived_pcu = [0.0] * 4
        cars, peds = self.demand.vehicles, self.demand.pedestrians
        while self._ai < len(cars) and cars[self._ai].t == self.t:
            a = cars[self._ai]
            self._spawn(a.approach, a.kind, a.turn)
            self._ai += 1
        for approach, turn in self._pending:
            self._spawn(approach, "ambulance", turn)
        self._pending = []
        while self._pi < len(peds) and peds[self._pi] == self.t:
            p = Pedestrian(len(self.pedestrians), self.t)
            self.pedestrians.append(p)
            self.waiting_peds.append(p)
            self._pi += 1

    def _move(self) -> None:
        self.released_now = []
        for v in self.crossing:
            if self.t - v.released_at >= C.CROSSING_S:
                v.state = "exited"
        self.crossing = [v for v in self.crossing if v.state == "crossing"]
        for a in range(4):
            self._join_lanes(a)
            for v in self.backlog[a]:
                v.waited += 1
            for i, lane in enumerate(self.lanes[a]):
                if self._can_release(a, i, lane):
                    v = lane.pop(0)
                    v.state, v.released_at = "crossing", self.t
                    self.next_release[a][i] = self.t + C.HEADWAY_S_PER_PCU * v.pcu
                    self.crossing.append(v)
                    self.released_now.append(v)
                    self.released += 1
                stop_at = 0.0
                for v in lane:
                    new_x = max(stop_at, v.x - C.SPEED_MPS)
                    if v.x - new_x < 1:
                        v.waited += 1
                    v.x = new_x
                    stop_at = new_x + v.spacing

    def _join_lanes(self, a: int) -> None:
        while self.backlog[a]:
            i = min(range(C.LANES), key=lambda n: sum(v.spacing for v in self.lanes[a][n]))
            lane = self.lanes[a][i]
            if lane and lane[-1].x + lane[-1].spacing > C.STORAGE_M:
                return
            v = self.backlog[a].pop(0)
            v.lane, v.state = i, "queued"
            lane.append(v)

    def _can_release(self, a: int, i: int, lane: list[Vehicle]) -> bool:
        return (self.light == "green" and self.phase == a and bool(lane)
                and lane[0].x <= C.STOP_LINE_TOLERANCE_M
                and self.t - self.since >= C.START_LOSS_S
                and self.t >= self.next_release[a][i])

    def _serve_pedestrians(self) -> None:
        self.served_now = 0
        if self.phase == C.PED and self.light == "green" and self.t - self.since < C.PED_WALK_S:
            for p in self.waiting_peds:
                p.served_at = self.t
            self.served_now = len(self.waiting_peds)
            self.waiting_peds = []

    def _sense(self) -> None:
        window, failed = self.scenario.sensor_fail, self.scenario.sensor_fail_approach
        for a in range(4):
            scheduled = window is not None and a == failed and window[0] <= self.t < window[1]
            self.sensor_ok[a] = not scheduled and self.t >= self.manual_fail_until[a]
        self.readings = self.sensors.read(self)
        self.controller.observe(self)

    def _signals(self) -> None:
        if self.light == "green":
            choice = self.controller.decide(self)
            if choice is None or choice.phase == self.phase:
                return
            self.log(choice.phase, choice.trigger, choice.reason)
            self.next_phase = choice.phase
            self.last_green_end[self.phase] = self.t
            self.light = "all_red" if self.phase == C.PED else "amber"
            self.since = self.t + 1
        elif self.light == "amber" and self.elapsed >= C.AMBER_S:
            self.light, self.since = "all_red", self.t + 1
        elif self.light == "all_red" and self.elapsed >= C.ALL_RED_S:
            self.light, self.phase, self.since = "green", self.next_phase, self.t + 1

    def log(self, to_phase: int, trigger: str, reason: str) -> None:
        scores = {p: round(s, 3) for p, s in zip(C.PHASES, self.controller.scores)}
        self.decisions.append(Decision(self.t, C.PHASES[self.phase], C.PHASES[to_phase], trigger, scores, reason))

    # ---- output ----------------------------------------------------------
    def metrics(self) -> metrics.MetricSnapshot:
        return metrics.compute(self)

    def snapshot(self) -> dict:
        """JSON-safe state for the canvas. Vehicle rows: id, kind, approach, lane, distance."""
        shown = max(0, self.t - self.since)
        return {
            "t": self.t,
            "phase": self.phase,
            "light": self.light,
            "elapsed": shown,
            "remaining": self.controller.remaining(self),
            "walk": self.phase == C.PED and self.light == "green" and self.t - self.since < C.PED_WALK_S,
            "queue": [round(self.queue_pcu(a), 1) for a in range(4)],
            "peds": len(self.waiting_peds),
            "served": self.served_now,
            "vehicles": [[v.id, v.kind, a, v.lane, round(v.x, 1)] for a in range(4) for v in self.lane_vehicles(a)],
            "released": [[v.id, v.kind, v.approach, v.lane, v.turn, v.released_at] for v in self.released_now],
            "sensor_ok": [m != "fallback" for m in getattr(self.controller, "modes", [])] or list(self.sensor_ok),
            "mode": self.controller.mode,
            "emergency": self.controller.emergency_approach,
        }
