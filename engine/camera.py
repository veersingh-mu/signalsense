"""Runs the adaptive controller on vehicles counted in a recorded street video.

The video shows one road with traffic in both directions. Each side stands in for one road of the
junction. The other two roads and the pedestrians come from the built-in simulator.
"""
from __future__ import annotations

import json
from dataclasses import replace

from . import config as C
from .controllers import AdaptiveController
from .demand import generate
from .predictor import DATA, Forecaster, best_control
from .simulator import Junction

CAMERA_PATH = DATA / "camera.json"
SIDES = {0: "right", 2: "left"}      # North: traffic moving right in the picture. South: moving left.
SCENARIO = replace(C.SCENARIOS["peak"], demand_pcu_h=(0, 550, 0, 400))
LOOPS = 8


def load() -> dict:
    return json.loads(CAMERA_PATH.read_text(encoding="utf-8"))


def pcu(counts: dict[str, int]) -> float:
    return sum(C.PCU[kind] * n for kind, n in counts.items())


class CameraJunction(Junction):
    """Two roads read from the recording, which repeats. Recorded vehicles cannot react to the lights,
    so a recorded road's wait is the time it has been held on red."""

    def __init__(self, recording: dict, controller, loops: int = LOOPS):
        self.recording, self.length = recording, recording["seconds"]
        super().__init__(SCENARIO, generate(SCENARIO, C.DEFAULT_SEED, self.length * loops), controller)

    def seen(self, a: int) -> dict[str, int]:
        return self.recording["in_view"][self.t % self.length][SIDES[a]]

    def queue_pcu(self, a: int) -> float:
        return pcu(self.seen(a)) if a in SIDES else super().queue_pcu(a)

    def longest_wait(self, a: int) -> int:
        if a not in SIDES:
            return super().longest_wait(a)
        if not self.seen(a) or (a == self.phase and self.light == "green"):
            return 0
        return self.t - self.last_green_end[a]

    def vehicle_near(self, a: int) -> bool:
        return bool(self.seen(a)) if a in SIDES else super().vehicle_near(a)

    def pcu_arriving(self, a: int, start: int, end: int) -> float:
        if a not in SIDES:
            return super().pcu_arriving(a, start, end)
        return sum(pcu(self.recording["entered"][t % self.length][SIDES[a]]) for t in range(start, end))

    def _arrivals(self) -> None:
        super()._arrivals()
        for a, side in SIDES.items():
            self.arrived_pcu[a] = pcu(self.recording["entered"][self.t % self.length][side])


def replay(recording: dict, loops: int = LOOPS) -> list[dict]:
    """One row per second: the lights, the numbers behind them, and why the signal holds or changes."""
    controller = AdaptiveController(Forecaster(best_control()), jump_limit=float("inf"))     # traffic in view is moving, so it may jump
    j, rows = CameraJunction(recording, controller, loops), []
    while j.t < j.duration:
        t, before = j.t, len(j.decisions)
        phase, light = j.phase, j.light
        j.step()
        j.t -= 1                       # read the second that was just simulated
        queue = [round(j.queue_pcu(a), 1) for a in range(4)]
        wait = [j.longest_wait(a) for a in range(4)]
        j.t += 1
        changed = j.decisions[-1] if len(j.decisions) > before else None
        title, why = explain(phase, light, t - j.since if light == "green" else 0, controller, changed, j.next_phase)
        rows.append({"t": t, "phase": phase, "light": light, "queue": queue, "wait": wait, "peds": len(j.waiting_peds),
                     "scores": [round(s, 2) for s in controller.scores], "changed": changed.to_phase if changed else None,
                     "title": title, "why": why})
    return rows


def explain(phase: int, light: str, green_for: int, controller, changed, coming: int) -> tuple[str, str]:
    name = C.PHASES[phase]
    if changed:
        return f"Changing to {changed.to_phase}", changed.reason
    if light != "green":
        return f"Changing to {C.PHASES[coming]}", "The junction is clearing before the next green."
    if phase == C.PED:
        return "Pedestrians are crossing", f"This phase always lasts {C.PED_PHASE_S} s."
    if green_for < C.MIN_GREEN - 1:
        return f"{name} is green", f"Every green lasts at least {C.MIN_GREEN} s."
    best = max((p for p in range(5) if p != phase), key=lambda p: controller.scores[p])
    return f"{name} stays green", (f"Highest score among the others: {C.PHASES[best]}, {controller.scores[best]:.2f} against "
                                   f"{controller.scores[phase]:.2f}. It must lead by more than {C.SWITCH_MARGIN} to interrupt.")
