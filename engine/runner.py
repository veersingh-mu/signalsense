"""Matched-seed experiments."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import config as C
from .controllers import AdaptiveController, FixedController, TunedFixedController
from .demand import generate
from .metrics import MetricSnapshot
from .predictor import DATA, Forecaster
from .simulator import Junction

EVIDENCE_PATH: Path = DATA / "evidence.csv"


@dataclass(frozen=True)
class RunResult:
    scenario: str
    controller: str
    seed: int
    metrics: MetricSnapshot

    def row(self) -> dict:
        return {"scenario": self.scenario, "controller": self.controller, "seed": self.seed, **self.metrics.as_dict()}


def make_controller(kind: str, scenario: C.Scenario, weights: C.Weights = C.Weights(),
                    forecast: str = "ewma", use_model: bool = False):
    if kind == "fixed":
        return FixedController()
    if kind == "tuned":
        return TunedFixedController(scenario)
    return AdaptiveController(Forecaster(forecast, use_model or forecast == "ml"), weights)


def run(scenario: C.Scenario, kind: str, seed: int, duration: int = C.DEFAULT_DURATION, ambulance=None,
        **options) -> RunResult:
    """ambulance: optional (time, approach)."""
    j = Junction(scenario, generate(scenario, seed, duration), make_controller(kind, scenario, **options))
    while j.t < duration:
        if ambulance and j.t == ambulance[0]:
            j.add_ambulance(ambulance[1])
        j.step()
    return RunResult(scenario.id, kind, seed, j.metrics())
