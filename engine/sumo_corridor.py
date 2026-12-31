"""The corridor in SUMO: one SUMO world with three junctions, each signal set by its own SignalSense controller."""
from __future__ import annotations

import weakref
from pathlib import Path

from . import config as C
from .corridor import Corridor, CorridorJunction, next_stop
from .simulator import Vehicle
from .sumo_adapter import ARMS, SumoError, add_vehicle_types, connect, light_state, v_at_line

NET = Path(__file__).parent / "sumo" / "corridor.net.xml"


def edge_in(k: int, a: int) -> str:
    return f"{k}{ARMS[a]}_in"


def edge_out(k: int, arm: int) -> str:
    """Leaving a junction towards a neighbour means entering that neighbour's approach."""
    step = next_stop(k, (arm + 2) % 4, "straight")
    return edge_in(*step) if step else f"{k}{ARMS[arm]}_out"


class SumoCorridor(Corridor):
    simulator = "sumo"

    def __init__(self, mode: str, seed: int, duration: int = C.DEFAULT_DURATION):
        super().__init__(mode, seed, duration)
        self.sumo, self._vars, self._errors, close = connect(NET, seed)
        self.close = weakref.finalize(self, *close)
        self.at: dict[str, tuple[CorridorJunction, Vehicle] | None] = {}     # trip: its junction and queue entry there
        self.collisions = 0
        try:
            add_vehicle_types(self.sumo)
            lights = self.sumo.trafficlight
            self.links = [[(ARMS.index(link[0][0].split("_in")[0][-1]), (ARMS.index(link[0][0].split("_in")[0][-1]) + self._turn(j.k, link[0])) % 4)
                           for link in lights.getControlledLinks(f"J{j.k}")] for j in self.junctions]
            self.length = {edge_in(j.k, a): self.sumo.lane.getLength(edge_in(j.k, a) + "_0") for j in self.junctions for a in range(4)}
        except self._errors as e:
            self.close()
            raise SumoError(f"SUMO setup failed: {e}") from e

    @staticmethod
    def _turn(k: int, link) -> int:
        a, target = ARMS.index(link[0].split("_in")[0][-1]), link[1].rsplit("_", 1)[0]
        return next(turn for turn in (1, 2, 3) if edge_out(k, (a + turn) % 4) == target)

    def step(self) -> None:
        if not self.close.alive:
            raise SumoError("This SUMO run has ended.")
        try:
            self._step()
        except self._errors as e:
            self.close()
            raise SumoError(f"SUMO stopped: {e}") from e

    def run(self):
        super().run()
        self.close()
        return self

    def _step(self) -> None:
        s = self.sumo
        for trip in self.entering[self.t]:
            legs, name = trip.legs(), str(trip.id)
            k, a, turn = legs[-1]
            s.route.add(name, [edge_in(k_, a_) for k_, a_, _ in legs] + [edge_out(k, (a + C.EXIT_AFTER[turn]) % 4)])
            s.vehicle.add(name, name, trip.kind, departLane="best", departSpeed="max")
            self.junctions[trip.junction].inbox[self.t].append((trip.approach, trip.turns[0], trip))
        for j, links in zip(self.junctions, self.links):
            j._arrivals()
            s.trafficlight.setRedYellowGreenState(f"J{j.k}", light_state(j, links))
            j.released_now, j.lanes = [], [[[] for _ in range(C.LANES)] for _ in C.APPROACHES]
        s.simulationStep()
        self.collisions += s.simulation.getCollidingVehiclesNumber()
        for name in s.simulation.getDepartedIDList():
            trip = self.trips[int(name)]
            j = self.junctions[trip.junction]
            v = next(v for v in j.backlog[trip.approach] if v.trip is trip)
            j.backlog[trip.approach].remove(v)
            self._enter(name, j, v)
            s.vehicle.subscribe(name, self._vars)
        for j in self.junctions:
            j.crossing = [v for v in j.crossing if self.t - v.released_at < C.CROSSING_S]
            for v in (v for arm in j.backlog for v in arm):
                v.waited += 1
        for name in list(self.at):
            self._follow(name)
        for j in self.junctions:
            for v in (row[0] for arm in j.lanes for row in arm if row.sort(key=lambda v: v.x) or row):
                j.yield_s += j.light == "green" and v_at_line(v, j.phase) and j.must_yield(v)
            j.finish_step()
        self.t += 1

    def _enter(self, name: str, j: CorridorJunction, v: Vehicle) -> None:
        v.state, v.x = "queued", self.length[edge_in(j.k, v.approach)]
        self.at[name] = (j, v)

    def _follow(self, name: str) -> None:
        road, lane, position = (self.sumo.vehicle.getSubscriptionResults(name).get(k) for k in self._vars)
        here = self.at[name]
        if here and road != edge_in(here[0].k, here[1].approach):       # it has crossed this stop line
            j, v = here
            v.state, v.released_at = "crossing", self.t
            j.crossing.append(v)
            j.released_now.append(v)
            j.released += 1
            here = self.at[name] = None
            if self._leave(j, v) is None:
                del self.at[name]
                self.sumo.vehicle.unsubscribe(name)
                return
        if here is None:
            if road not in self.length:
                return                                                   # still inside the junction
            trip = self.trips[int(name)]
            k, a, turn = trip.legs()[len(trip.passed)]
            j = self.junctions[k]
            v = Vehicle(len(j.vehicles), trip.kind, a, turn, self.t, trip=trip)
            j.vehicles.append(v)
            j.arrived_pcu[a] += v.pcu
            self._enter(name, j, v)
        j, v = self.at[name]
        x = max(0.0, self.length[road] - position)
        if v.x - x < 1:
            v.waited += 1
        v.x, v.lane = x, lane
        j.lanes[v.approach][lane].append(v)
