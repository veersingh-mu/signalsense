"""One-second-step junction model shared by every controller."""
from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass, field

from . import config as C
from . import metrics
from .controllers import Choice
from .demand import Demand
from .explain import RULE_OF, counterfactual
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
    trip: object = None              # the whole journey, when junctions are linked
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
    crosswalk: int = 0
    served_at: int | None = None


@dataclass
class Decision:
    t: int
    from_phase: str
    to_phase: str
    trigger: str
    scores: dict[str, float]
    reason: str
    rule: str = ""
    counterfactual: str = ""
    held_s: int = 0                       # how long the outgoing phase had been green
    green_s: int | None = None            # how long the chosen phase then stayed green
    quality: list[str] = field(default_factory=list)
    terms: list[tuple[float, float, float]] = field(default_factory=list)
    seen: list[tuple[float, int]] = field(default_factory=list)      # queue and longest wait the controller used
    ambulance: int | None = None


class Junction:
    what_if = True          # log what fixed timing would have done; needs arrivals that are known in advance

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
        # People may cross two arms beside through traffic; turning vehicles then give way
        self.walk_beside: list[int] = []
        self.yield_until, self.crosswalk_clear = [0] * 4, [0] * 4
        self.yield_s = 0
        self.stepped_off = [0] * 4
        self.queue_sum = 0.0
        self.queue_history: list[float] = []
        self.decisions: list[Decision] = []
        self.forced: dict | None = None      # operator override: phase, seconds, start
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

    def override(self, phase: int, seconds: int) -> None:
        """An operator holds one phase green. The change still waits for minimum green, amber and all-red."""
        least = C.PED_PHASE_S if phase == C.PED else C.MIN_GREEN
        here = self.phase == phase and self.light == "green"
        self.forced = {"phase": phase, "seconds": max(seconds, least), "start": self.t if here else None}
        if here:
            self.log(phase, "operator", f"Operator override: {C.PHASES[phase]} stays green for {self.forced['seconds']} s.")

    def release(self) -> None:
        self.forced = None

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

    def pcu_arriving(self, a: int, start: int, end: int) -> float:
        """PCU that this run's demand brings to an approach in [start, end)."""
        cars = self.demand.vehicles
        lo, hi = (bisect_left(cars, t, key=lambda v: v.t) for t in (start, end))
        return sum(C.PCU[v.kind] for v in cars[lo:hi] if v.approach == a)

    def peds_arriving(self, start: int, end: int) -> int:
        return bisect_left(self.demand.pedestrians, end) - bisect_left(self.demand.pedestrians, start)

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
        self.finish_step()

    def finish_step(self) -> None:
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
            walks = self.demand.crosswalks
            p = Pedestrian(len(self.pedestrians), self.t, walks[self._pi] if walks else self._pi % 4)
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
        ready = (self.light == "green" and self.phase == a and bool(lane)
                 and lane[0].x <= C.STOP_LINE_TOLERANCE_M
                 and self.t - self.since >= C.START_LOSS_S
                 and self.t >= self.next_release[a][i])
        if ready and self.must_yield(lane[0]):
            self.yield_s += 1
            return False
        return ready

    def must_yield(self, v: Vehicle) -> bool:
        """Turning vehicles give way to people on the crosswalk they turn into."""
        return v.turn != "straight" and self.t < self.yield_until[(v.approach + C.EXIT_AFTER[v.turn]) % 4]

    def crosswalk_queue(self, c: int) -> int:
        return sum(p.crosswalk == c for p in self.waiting_peds)

    def _serve_pedestrians(self) -> None:
        self.served_now, self.stepped_off = 0, [0] * 4
        into = self.t - self.since
        if self.light != "green" or into >= C.PED_WALK_S:
            return
        if self.phase == C.PED:
            self.served_now = len(self.waiting_peds)
            self._step_off(range(4))
            return
        if into == 0:       # the crosswalks beside this traffic, unless an ambulance is about to need the junction
            beside = ((self.phase + 1) % 4, (self.phase + 3) % 4)
            clear = self.controller.emergency_approach is None
            self.walk_beside = [c for c in beside if clear and self.crosswalk_queue(c)]
            self._step_off(self.walk_beside)
        else:               # latecomers join only while the vehicles are still held
            self._step_off([c for c in self.walk_beside if self.t < self.yield_until[c]])

    def _step_off(self, crosswalks) -> None:
        going = [p for p in self.waiting_peds if p.crosswalk in crosswalks]
        for p in going:
            p.served_at = self.t
            self.stepped_off[p.crosswalk] += 1
            self.crosswalk_clear[p.crosswalk] = self.t + C.PED_CROSS_S
            if self.phase != C.PED:
                self.yield_until[p.crosswalk] = self.t + C.TURN_YIELD_S
        self.waiting_peds = [p for p in self.waiting_peds if p.crosswalk not in crosswalks]

    def _sense(self) -> None:
        window, failed = self.scenario.sensor_fail, self.scenario.sensor_fail_approach
        for a in range(4):
            scheduled = window is not None and a == failed and window[0] <= self.t < window[1]
            self.sensor_ok[a] = not scheduled and self.t >= self.manual_fail_until[a]
        self.readings = self.sensors.read(self)
        self.controller.observe(self)

    def _signals(self) -> None:
        if self.light == "green":
            # Nobody is caught on a crosswalk: the next green waits until the last person has reached the kerb
            if self.phase != C.PED and self.t + 1 + C.AMBER_S + C.ALL_RED_S < max(self.crosswalk_clear):
                return
            choice = self._operator() if self.forced else self.controller.decide(self)
            if choice is None or choice.phase == self.phase:
                return
            last = next((d for d in reversed(self.decisions) if d.from_phase != d.to_phase), None)
            if last:
                last.green_s = self.elapsed
            self.log(choice.phase, choice.trigger, choice.reason)
            self.next_phase = choice.phase
            self.last_green_end[self.phase] = self.t
            self.light = "all_red" if self.phase == C.PED else "amber"
            self.since = self.t + 1
        elif self.light == "amber" and self.elapsed >= C.AMBER_S:
            self.light, self.since = "all_red", self.t + 1
        elif self.light == "all_red" and self.elapsed >= C.ALL_RED_S:
            self.light, self.phase, self.since = "green", self.next_phase, self.t + 1

    def _operator(self) -> Choice | None:
        phase, seconds, start = self.forced.values()
        if self.phase != phase:
            least = C.PED_PHASE_S if self.phase == C.PED else C.MIN_GREEN
            return (Choice(phase, "operator", f"Operator override: {C.PHASES[phase]} gets green for {seconds} s.")
                    if self.elapsed >= least else None)
        if start is None:
            start = self.forced["start"] = self.since
        if self.t - start < seconds:
            return None
        self.forced = None
        return self.controller.decide(self)

    def log(self, to_phase: int, trigger: str, reason: str) -> None:
        scores = {p: round(s, 3) for p, s in zip(C.PHASES, self.controller.scores)}
        c = self.controller
        what_if = counterfactual(self, self.t, to_phase) if to_phase != self.phase and trigger != "fixed_plan" and self.what_if else ""
        seen = list(zip([round(q, 1) for q in getattr(c, "queue", [])], getattr(c, "wait", [])))
        self.decisions.append(Decision(
            self.t, C.PHASES[self.phase], C.PHASES[to_phase], trigger, scores, reason, RULE_OF[trigger], what_if, self.elapsed,
            quality=list(c.modes), terms=[tuple(round(x, 3) for x in row) for row in c.terms],
            seen=[*seen, (len(self.waiting_peds), self.longest_ped_wait())], ambulance=c.emergency_approach))

    def hold_left(self) -> int | None:
        """Seconds of operator override still to run, once its phase is green."""
        start = self.forced["start"]
        return None if start is None else max(0, self.forced["seconds"] - (self.t - start))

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
            "remaining": self.hold_left() if self.forced else self.controller.remaining(self),
            "walk": self.phase == C.PED and self.light == "green" and self.t - self.since < C.PED_WALK_S,
            "queue": [round(self.queue_pcu(a), 1) for a in range(4)],
            "peds": len(self.waiting_peds),
            "served": self.served_now,
            "beside": [0] * 4 if self.phase == C.PED else list(self.stepped_off),
            "vehicles": [[v.id, v.kind, a, v.lane, round(v.x, 1)] for a in range(4) for v in self.lane_vehicles(a)],
            "released": [[v.id, v.kind, v.approach, v.lane, v.turn, v.released_at] for v in self.released_now],
            "sensor_ok": [m != "fallback" for m in getattr(self.controller, "modes", [])] or list(self.sensor_ok),
            "mode": self.controller.mode,
            "emergency": self.controller.emergency_approach,
        }
