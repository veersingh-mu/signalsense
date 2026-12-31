"""Matched-seed experiments."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import config as C
from .controllers import AdaptiveController, FixedController, TunedFixedController
from .demand import Demand, generate
from .metrics import MetricSnapshot
from .predictor import DATA, Forecaster
from .simulator import Junction

EVIDENCE_PATH: Path = DATA / "evidence.csv"
SUMO_EVIDENCE_PATH: Path = DATA / "evidence_sumo.csv"
PREDICTION_PATH: Path = DATA / "prediction.csv"


@dataclass(frozen=True)
class RunResult:
    scenario: str
    controller: str
    seed: int
    metrics: MetricSnapshot

    def row(self) -> dict:
        return {"scenario": self.scenario, "controller": self.controller, "seed": self.seed, **self.metrics.as_dict()}


def kinds(scenario: C.Scenario) -> list[str]:
    """Controllers to compare: scenarios with bad sensors also run without the fallback."""
    return list(C.CONTROLLERS) + ([C.NO_FALLBACK] if scenario.sensor_noise or scenario.sensor_fail else [])


def make_controller(kind: str, scenario: C.Scenario, weights: C.Weights = C.Weights(),
                    forecast: str = "ewma", use_model: bool = False):
    if kind == "fixed":
        return FixedController()
    if kind == "tuned":
        return TunedFixedController(scenario)
    return AdaptiveController(Forecaster(forecast, use_model or forecast == "ml"), weights, fallback=kind != C.NO_FALLBACK)


def make_junction(simulator: str, scenario, demand, controller, seed: int):
    if simulator == "sumo":
        from .sumo_adapter import SumoJunction
        return SumoJunction(scenario, demand, controller, seed)
    return Junction(scenario, demand, controller)


def run(scenario: C.Scenario, kind: str, seed: int, duration: int = C.DEFAULT_DURATION, ambulance=None,
        simulator: str = "builtin", **options) -> RunResult:
    """ambulance: optional (time, approach). simulator: 'builtin' or 'sumo'."""
    return run_demand(scenario, generate(scenario, seed, duration), kind, ambulance, simulator, **options)


def run_demand(scenario: C.Scenario, demand: Demand, kind: str, ambulance=None, simulator: str = "builtin", **options) -> RunResult:
    seed, duration = demand.seed, demand.duration
    j = make_junction(simulator, scenario, demand, make_controller(kind, scenario, **options), seed)
    while j.t < duration:
        if ambulance and j.t == ambulance[0]:
            j.add_ambulance(ambulance[1])
        j.step()
    return RunResult(scenario.id, kind, seed, j.metrics())
