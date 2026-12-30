"""Fixed, tuned-fixed and adaptive signal controllers."""
from __future__ import annotations

from dataclasses import dataclass

from . import config as C


@dataclass(frozen=True)
class Choice:
    phase: int
    trigger: str
    reason: str


def vehicle_score(queue_pcu: float, predicted: float, wait: float, w: C.Weights = C.Weights()) -> float:
    return (w.queue * min((queue_pcu + predicted) / C.QUEUE_NORM_PCU, 1)
            + w.wait * min(wait / C.WAIT_NORM_S, 1))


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
    """Sense, guard, score, actuate. Falls back to the fixed plan on bad sensor data."""
    label = "Adaptive"

    def __init__(self, forecaster, weights: C.Weights = C.Weights()):
        super().__init__()
        self.forecaster, self.weights = forecaster, weights
        self.mode = "adaptive"
        self.last_bad: int | None = None

    def observe(self, j) -> None:
        self.forecaster.update(j.t, j.arrived_pcu)
        self.predicted = self.forecaster.control_forecast()
        self.scores = [vehicle_score(j.queue_pcu(a), self.predicted[a], j.longest_wait(a), self.weights)
                       for a in range(4)]
        self.scores.append(ped_score(len(j.waiting_peds), j.longest_ped_wait(), self.weights))

        bad = [C.APPROACHES[a] for a in range(4) if not j.sensor_ok[a]]
        if bad:
            self.last_bad = j.t
        was_fallback = self.mode == "fallback"
        fallback = self.last_bad is not None and j.t - self.last_bad <= C.SENSOR_RECOVERY
        if fallback and not was_fallback:
            j.log(j.phase, "fallback", f"{' and '.join(bad)} sensor data is unavailable. Using fixed timing.")
        elif was_fallback and not fallback:
            j.log(j.phase, "fallback", f"Sensor data healthy for {C.SENSOR_RECOVERY} s. Adaptive control resumed.")
        waiting = j.ambulances()
        self.emergency_approach = waiting[0].approach if waiting and not fallback else None
        self.mode = "fallback" if fallback else "emergency" if waiting else "adaptive"

    def _describe(self, j, a: int) -> str:
        if a == C.PED:
            return f"{len(j.waiting_peds)} waiting, longest wait {j.longest_ped_wait()} s"
        return f"{j.queue_pcu(a):.1f} PCU queued, longest wait {j.longest_wait(a)} s"

    def decide(self, j) -> Choice | None:
        if self.mode == "fallback":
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
        if target is not None:
            if target == j.phase or green < C.MIN_GREEN:
                return None
            return self._emergency(target)
        if green >= C.GUARD_MIN_GREEN:
            if j.waiting_peds and j.longest_ped_wait() >= C.PED_WAIT_LIMIT:
                return Choice(C.PED, "pedestrian", f"Pedestrian wait limit reached: {self._describe(j, C.PED)}.")
            starved = [(j.t - j.last_green_end[a], a) for a in range(4)
                       if a != j.phase and j.queue_pcu(a) > 0 and j.t - j.last_green_end[a] >= C.STARVATION_LIMIT]
            if starved:
                since, a = max(starved)
                return Choice(a, "fairness", f"{C.PHASES[a]} has had no green for {since} s: {self._describe(j, a)}.")
        if green < C.MIN_GREEN:
            return None
        best = max((p for p in range(5) if p != j.phase), key=lambda p: self.scores[p])
        if self.scores[best] <= C.MIN_SWITCH_SCORE:
            return None
        here, to, detail = C.PHASES[j.phase], C.PHASES[best], self._describe(j, best)
        if j.queue_pcu(j.phase) == 0 and not j.vehicle_near(j.phase):
            return Choice(best, "gap_out", f"{here} is clear. Switched to {to}: {detail}.")
        if green >= C.MAX_GREEN:
            return Choice(best, "max_green", f"{here} reached {C.MAX_GREEN} s of green. Switched to {to}: {detail}.")
        if self.scores[best] > self.scores[j.phase] + self.weights.margin:
            return Choice(best, "score", f"Switched to {to}: {detail}.")
        return None

    @staticmethod
    def _emergency(a: int) -> Choice:
        return Choice(a, "emergency", f"Ambulance on {C.PHASES[a]}. Switching after minimum green and clearance.")

    def remaining(self, j) -> int | None:
        if self.mode == "fallback" or j.phase == C.PED:
            return super().remaining(j)
        return None
