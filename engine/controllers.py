"""Fixed, tuned-fixed and adaptive signal controllers."""
from __future__ import annotations

from dataclasses import dataclass

from . import config as C
from .sensing import DEGRADED, FALLBACK, NORMAL, QualityMonitor


@dataclass(frozen=True)
class Choice:
    phase: int
    trigger: str
    reason: str


def vehicle_terms(queue_pcu: float, predicted: float, wait: float, w: C.Weights = C.Weights()) -> tuple[float, float]:
    """a x Q and b x W."""
    return w.queue * min((queue_pcu + predicted) / C.QUEUE_NORM_PCU, 1), w.wait * min(wait / C.WAIT_NORM_S, 1)


def vehicle_score(queue_pcu: float, predicted: float, wait: float, w: C.Weights = C.Weights()) -> float:
    return sum(vehicle_terms(queue_pcu, predicted, wait, w))


def ped_score(count: int, wait: float, w: C.Weights = C.Weights()) -> float:
    return w.ped * min(0.5 * count / C.PED_COUNT_NORM + 0.5 * wait / C.PED_WAIT_NORM_S, 1)


def tuned_plan(demand_pcu_h) -> list[int]:
    y = [d / 3600 for d in demand_pcu_h]
    total = sum(y)
    cycle = min(180, max(80, (1.5 * C.LOST_TIME_S + 5) / (1 - min(total, 0.9))))
    return [max(C.MIN_GREEN, round((cycle - C.LOST_TIME_S) * yi / total) + 2) for yi in y]


class FixedController:
    label = "Fixed"

    def __init__(self, plan=None):
        self.plan = list(plan or [C.FIXED_GREEN_S] * 4) + [C.PED_PHASE_S]
        self.scores = [0.0] * 5
        self.mode = "fixed"
        self.emergency_approach = None
        self.predicted = [0.0] * 4
        self.terms = [(0.0, 0.0, 0.0)] * 5       # a x Q, b x W and c x P of every phase
        self.modes: list[str] = []

    def observe(self, j) -> None:
        pass

    def decide(self, j) -> Choice | None:
        return self.plan_choice(j, "fixed_plan", "Fixed plan")

    def plan_choice(self, j, trigger: str, prefix: str) -> Choice | None:
        if j.elapsed < self.plan[j.phase]:
            return None
        nxt = (j.phase + 1) % 5
        return Choice(nxt, trigger, f"{prefix}: {C.PHASES[nxt]} is next, for {self.plan[nxt]} s.")

    def remaining(self, j) -> int | None:
        if j.light != "green":
            return None
        return max(0, self.plan[j.phase] - max(0, j.t - j.since))


class TunedFixedController(FixedController):
    label = "Tuned fixed"

    def __init__(self, scenario: C.Scenario):
        super().__init__(tuned_plan(scenario.demand_pcu_h))


class AdaptiveController(FixedController):
    """Sense, guard, score, actuate. Each approach is trusted only as far as its own data deserves.

    Normal: the count is used as it is. Degraded: the count is blended with its recent average, and its green may
    neither end as early nor last as long. Fallback: that approach gets fixed timing while the others stay adaptive.
    With `fallback=False` it believes every reading, for comparison.
    """
    label = "Adaptive"

    def __init__(self, forecaster, weights: C.Weights = C.Weights(), fallback: bool = True, jump_limit: float = C.JUMP_LIMIT_PCU):
        super().__init__()
        self.forecaster, self.weights, self.fallback = forecaster, weights, fallback
        self.mode = "adaptive"
        self.quality = [QualityMonitor(jump_limit) for _ in range(4)]
        self.modes = [NORMAL] * 4
        self.queue, self.wait = [0.0] * 4, [0] * 4

    # ---- sense -----------------------------------------------------------
    def observe(self, j) -> None:
        arrived = []
        for a, (q, r) in enumerate(zip(self.quality, j.readings)):
            q.update(j.t, r, j.sensor_ok[a] or not self.fallback, j.elapsed if j.light == "green" and j.phase == a else 0)
            arrived.append(r.arrived if r else float(self.forecaster.ewma[a]))
        self.forecaster.update(j.t, arrived)
        self.predicted = self.forecaster.control_forecast()
        before, self.modes = self.modes, [q.mode if self.fallback else NORMAL for q in self.quality]
        for a, q in enumerate(self.quality):
            if self.modes[a] == FALLBACK:           # no usable count: only the time since its last green is known
                self.queue[a], self.predicted[a] = 0.0, 0.0
                self.wait[a] = 0 if j.phase == a and j.light == "green" else j.t - j.last_green_end[a]
                continue
            count = q.last.queue if q.last else 0.0
            self.queue[a] = (count + q.average()) / 2 if self.modes[a] == DEGRADED else count
            self.wait[a] = j.longest_wait(a)
        self.terms = [(*vehicle_terms(self.queue[a], self.predicted[a], self.wait[a], self.weights), 0.0) for a in range(4)]
        self.terms.append((0.0, 0.0, ped_score(len(j.waiting_peds), j.longest_ped_wait(), self.weights)))
        self.scores = [sum(x) for x in self.terms]

        lost = [C.APPROACHES[a] for a in range(4) if self.modes[a] == FALLBACK != before[a]]
        back = [C.APPROACHES[a] for a in range(4) if before[a] == FALLBACK != self.modes[a]]
        if lost:
            others = "All approaches use" if self.all_failed else f"{' and '.join(lost)} {'use' if len(lost) > 1 else 'uses'}"
            j.log(j.phase, "fallback", f"{' and '.join(lost)} sensor data is not reliable. {others} fixed timing.")
        if back:
            j.log(j.phase, "fallback", f"{' and '.join(back)} data healthy for {C.SENSOR_RECOVERY} s. Adaptive control resumed there.")
        waiting = [v for v in j.ambulances() if self.modes[v.approach] != FALLBACK]
        self.emergency_approach = waiting[0].approach if waiting else None
        self.mode = "emergency" if waiting else "fallback" if FALLBACK in self.modes else "adaptive"

    @property
    def all_failed(self) -> bool:
        return all(m == FALLBACK for m in self.modes)

    def _describe(self, j, a: int) -> str:
        if a == C.PED:
            return f"{len(j.waiting_peds)} waiting, longest wait {j.longest_ped_wait()} s"
        if self.modes[a] == FALLBACK:
            return f"no reliable count, {j.t - j.last_green_end[a]} s since its last green"
        return f"{self.queue[a]:.1f} PCU queued, longest wait {self.wait[a]} s"

    # ---- guard and score -------------------------------------------------
    def decide(self, j) -> Choice | None:
        if self.all_failed:
            return self.plan_choice(j, "fallback", "Sensor fallback, fixed plan")
        green, target = j.elapsed, self.emergency_approach
        if j.phase == C.PED:
            if green < C.PED_PHASE_S:
                return None
            if target is not None:
                return self._emergency(target)
            best = max(range(4), key=lambda a: self.scores[a])
            return Choice(best, "score", f"Pedestrian phase complete. {C.PHASES[best]} has the highest score: "
                                         f"{self._describe(j, best)}.")
        mode = self.modes[j.phase]
        shortest = C.DEGRADED_MIN_GREEN if mode == DEGRADED else C.MIN_GREEN
        longest = C.DEGRADED_MAX_GREEN if mode == DEGRADED else C.MAX_GREEN
        if target is not None:
            if target == j.phase or green < C.MIN_GREEN:
                return None
            return self._emergency(target)
        if mode == FALLBACK and green < C.FIXED_GREEN_S:
            return None
        if green >= C.GUARD_MIN_GREEN:
            if j.waiting_peds and j.longest_ped_wait() >= C.PED_WAIT_LIMIT:
                return Choice(C.PED, "pedestrian", f"Pedestrian wait limit reached: {self._describe(j, C.PED)}.")
            red = [(j.t - j.last_green_end[a], a) for a in range(4) if a != j.phase]
            due = [(since, a) for since, a in red if self.modes[a] == FALLBACK and since >= C.FIXED_RED_S]
            if due:
                a = max(due)[1]
                return Choice(a, "fallback", f"{C.PHASES[a]} is due its fixed {C.FIXED_GREEN_S} s: {self._describe(j, a)}.")
            starved = [(since, a) for since, a in red if self.queue[a] > 0 and since >= C.STARVATION_LIMIT]
            if starved:
                since, a = max(starved)
                return Choice(a, "fairness", f"{C.PHASES[a]} has had no green for {since} s: {self._describe(j, a)}.")
        if green < shortest:
            return None
        best = max((p for p in range(5) if p != j.phase), key=lambda p: self.scores[p])
        if self.scores[best] <= C.MIN_SWITCH_SCORE:
            return None
        here, to, detail = C.PHASES[j.phase], C.PHASES[best], self._describe(j, best)
        if mode == FALLBACK:
            return Choice(best, "fallback", f"{here} had its fixed {C.FIXED_GREEN_S} s. Switched to {to}: {detail}.")
        if self.queue[j.phase] == 0 and not j.vehicle_near(j.phase) and not self.expecting(j.phase):
            return Choice(best, "gap_out", f"{here} is clear. Switched to {to}: {detail}.")
        if green >= longest:
            return Choice(best, "max_green", f"{here} reached {longest} s of green. Switched to {to}: {detail}.")
        if self.scores[best] > self.scores[j.phase] + self.weights.margin:
            return Choice(best, "score", f"Switched to {to}: {detail}.")
        return None

    def expecting(self, a: int) -> bool:
        """Whether a group of vehicles is known to be about to arrive. A junction on its own never knows."""
        return False

    @staticmethod
    def _emergency(a: int) -> Choice:
        return Choice(a, "emergency", f"Ambulance on {C.PHASES[a]}. Switching after minimum green and clearance.")

    def remaining(self, j) -> int | None:
        if self.all_failed or j.phase == C.PED or self.modes[j.phase] == FALLBACK:
            return super().remaining(j)
        return None


class CoordinatedController(AdaptiveController):
    """Adaptive, plus a score boost for an approach while a platoon from the next junction is due at its stop line.

    The boost only changes scores. Every guard is checked first, so side roads and pedestrians keep their wait limits.
    """
    label = "Coordinated adaptive"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.incoming: list[list[tuple[int, float]]] = [[] for _ in range(4)]     # expected second, PCU
        self.boost = [0.0] * 4

    def announce(self, a: int, eta: int, pcu: float) -> None:
        self.incoming[a].append((eta, pcu))

    def observe(self, j) -> None:
        early, late = C.PLATOON_WINDOW_S
        for a in range(4):
            self.incoming[a] = [x for x in self.incoming[a] if x[0] >= j.t + early]
            due = sum(pcu for eta, pcu in self.incoming[a] if eta <= j.t + late)
            self.boost[a] = C.G_PLATOON * min(due / C.PLATOON_NORM_PCU, 1) if due >= C.PLATOON_MIN_PCU else 0.0
        super().observe(j)
        for a in range(4):
            self.scores[a] += self.boost[a]

    def expecting(self, a: int) -> bool:
        return self.boost[a] > 0
