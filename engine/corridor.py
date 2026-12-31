"""Three linked junctions, 300 m apart, each with its own controller. Vehicles leaving one arrive at the next."""
from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import dataclass, field

from . import config as C
from .controllers import AdaptiveController, CoordinatedController, FixedController
from .demand import Demand, average_pcu, profile
from .predictor import Forecaster, best_control
from .simulator import Junction, Vehicle

N, E, S, W = range(4)
BASE = C.Scenario("corridor", "Corridor", "Three junctions in a row.", (0, 0, 0, 0), C.STANDARD_MIX, C.CORRIDOR_PED_PER_H)


@dataclass
class Trip:
    id: int
    start: int
    junction: int
    approach: int
    kind: str
    turns: tuple[str, ...]
    through: bool = False
    stops: int = 0                 # junctions where it had to stop
    waited: int = 0
    end: int | None = None
    passed: list[tuple[int, int, int]] = field(default_factory=list)     # junction, second it crossed, seconds it waited

    def legs(self) -> list[tuple[int, int, str]]:
        """Every (junction, approach, turn) from entry to exit."""
        out, k, a = [], self.junction, self.approach
        for turn in self.turns:
            out.append((k, a, turn))
            step = next_stop(k, a, turn)
            if step is None:
                break
            k, a = step
        return out


def next_stop(k: int, a: int, turn: str) -> tuple[int, int] | None:
    """The junction and approach reached after leaving junction k, or None outside the corridor."""
    arm = (a + C.EXIT_AFTER[turn]) % 4
    if arm == E and k + 1 < C.CORRIDOR_N:
        return k + 1, W
    if arm == W and k > 0:
        return k - 1, E
    return None


def make_trips(seed: int, duration: int = C.DEFAULT_DURATION) -> list[Trip]:
    rng = random.Random(f"corridor-{seed}")
    kinds, shares = list(C.STANDARD_MIX), list(C.STANDARD_MIX.values())
    entries = [(0, W, C.CORRIDOR_MAIN_PCU_H[0]), (C.CORRIDOR_N - 1, E, C.CORRIDOR_MAIN_PCU_H[1])]
    entries += [(k, a, C.CORRIDOR_SIDE_PCU_H) for k in range(C.CORRIDOR_N) for a in (N, S)]
    avg, trips = average_pcu(C.STANDARD_MIX), []
    for t in range(duration):
        for k, a, rate in entries:
            if rng.random() < rate * profile(t, duration) / avg / 3600:
                through = a in (E, W) and rng.random() < C.CORRIDOR_THROUGH
                turns = ("straight",) * C.CORRIDOR_N if through else tuple(
                    rng.choices(list(C.TURN_SHARE), list(C.TURN_SHARE.values()), k=C.CORRIDOR_N))
                trip = Trip(len(trips), t, k, a, rng.choices(kinds, shares)[0], turns)
                trip.through = a in (E, W) and turns == ("straight",) * C.CORRIDOR_N
                trips.append(trip)
    return trips


def make_controller(mode: str):
    if mode == "fixed":
        return FixedController()
    kind = CoordinatedController if mode == "adaptive_coordinated" else AdaptiveController
    return kind(Forecaster(best_control(), use_model=best_control() == "ml"))


class CorridorJunction(Junction):
    what_if = False         # arrivals depend on the neighbouring signals, so they are not known in advance

    def __init__(self, k: int, seed: int, duration: int, controller):
        rng = random.Random(f"corridor-peds-{seed}-{k}")
        peds = tuple(t for t in range(duration) if rng.random() < C.CORRIDOR_PED_PER_H / 3600)
        walks = tuple(rng.randrange(4) for _ in peds)
        super().__init__(BASE, Demand((), peds, duration + C.CORRIDOR_DRAIN_S, seed * 10 + k, walks), controller)
        self.k, self.inbox = k, defaultdict(list)       # second: [(approach, turn, trip)]
        self.greens: list[tuple[int, int, int]] = []    # phase, start, end

    def _arrivals(self) -> None:
        super()._arrivals()
        for a, turn, trip in self.inbox.pop(self.t, []):
            self._spawn(a, trip.kind, turn)
            self.vehicles[-1].trip = trip

    def _signals(self) -> None:
        if self.light == "green":
            if self.greens and self.greens[-1][:2] == (self.phase, self.since):
                self.greens.pop()
            self.greens.append((self.phase, self.since, self.t + 1))
        super()._signals()


class Corridor:
    simulator = "builtin"

    def __init__(self, mode: str, seed: int, duration: int = C.DEFAULT_DURATION):
        self.mode, self.seed, self.demand_s, self.t = mode, seed, duration, 0
        self.trips = make_trips(seed, duration)
        self.entering = defaultdict(list)
        for trip in self.trips:
            self.entering[trip.start].append(trip)
        self.junctions = [CorridorJunction(k, seed, duration, make_controller(mode)) for k in range(C.CORRIDOR_N)]

    @property
    def finished(self) -> bool:
        """Runs on after the last arrival until every vehicle that entered has left."""
        return self.t >= self.demand_s and (all(x.end is not None for x in self.trips) or self.t >= self.demand_s + C.CORRIDOR_DRAIN_S)

    def step(self) -> None:
        for trip in self.entering[self.t]:
            self.junctions[trip.junction].inbox[self.t].append((trip.approach, trip.turns[0], trip))
        for j in self.junctions:
            j.step()
        for j in self.junctions:
            for v in j.released_now:
                step = self._leave(j, v)
                if step:
                    k, a = step
                    gap = int((C.CORRIDOR_SPACING_M - C.STORAGE_M) / C.SPEED_MPS)
                    self.junctions[k].inbox[self.t + gap].append((a, v.trip.turns[len(v.trip.passed)], v.trip))
        self.t += 1

    def _leave(self, j: CorridorJunction, v: Vehicle) -> tuple[int, int] | None:
        """Record one junction passed, and tell the next one what is coming."""
        trip = v.trip
        trip.passed.append((j.k, self.t, v.waited))
        trip.waited += v.waited
        trip.stops += v.waited > 0
        step = next_stop(j.k, v.approach, v.turn)
        if step is None:
            trip.end = self.t + C.CROSSING_S
        elif isinstance(self.junctions[step[0]].controller, CoordinatedController):
            self.junctions[step[0]].controller.announce(step[1], self.t + C.CORRIDOR_TRAVEL_S, v.pcu)
        return step

    def run(self) -> "Corridor":
        while not self.finished:
            self.step()
        return self

    def row(self) -> dict:
        """Results in the columns of evidence.csv, plus travel time and stops of vehicles driving the whole corridor."""
        through = [x for x in self.trips if x.through]
        cars = [v for j in self.junctions for v in j.vehicles]
        peds = [(p.served_at if p.served_at is not None else self.t) - p.arrived_at for j in self.junctions for p in j.pedestrians]
        litres = [(v.kind, v.waited / 3600 * C.IDLE_L_PER_H[v.kind]) for v in cars]
        return {
            "scenario": "corridor", "controller": self.mode, "seed": self.seed, "t": self.t,
            "avg_wait": sum(v.waited for v in cars) / len(self.trips), "queue_pcu": sum(j.queue_sum for j in self.junctions) / self.t,
            "max_wait": max(v.waited for v in cars), "throughput": sum(x.end is not None for x in self.trips),
            "ped_wait": sum(peds) / len(peds), "ped_max_wait": max(peds), "yield_s": sum(j.yield_s for j in self.junctions),
            "idle_fuel_l": sum(x for _, x in litres), "co2_kg": sum(x * C.CO2_KG_PER_L[k] for k, x in litres),
            "travel_time_s": sum((self.t if x.end is None else x.end) - x.start for x in through) / len(through),
            "stops": sum(x.stops for x in through) / len(through),
            "side_max_wait": max(v.waited for v in cars if v.approach in (N, S)),
        }


def make_corridor(mode: str, seed: int, simulator: str = "builtin", duration: int = C.DEFAULT_DURATION) -> Corridor:
    if simulator == "sumo":
        from .sumo_corridor import SumoCorridor
        return SumoCorridor(mode, seed, duration)
    return Corridor(mode, seed, duration)
