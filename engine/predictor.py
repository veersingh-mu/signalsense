"""15-second demand forecast: gradient boosting with a moving-average fallback."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import config as C
from .demand import generate

DATA = Path(__file__).resolve().parent.parent / "data"
MODEL_PATH = DATA / "demand_model.joblib"
METRICS_PATH = DATA / "model_metrics.json"
FEATURES = ["pcu_0_15s_ago", "pcu_15_30s_ago", "pcu_30_45s_ago", "pcu_45_60s_ago",
            "mean_60s", "approach", "seconds_since_start"]
H = C.PREDICT_HORIZON


@lru_cache(maxsize=1)
def load_model():
    if not MODEL_PATH.exists():
        return None
    import joblib
    return joblib.load(MODEL_PATH)


def model_metrics() -> dict | None:
    return json.loads(METRICS_PATH.read_text()) if METRICS_PATH.exists() else None


def best_control() -> str:
    """The forecast that gave less waiting in training; moving average if untrained."""
    return (model_metrics() or {}).get("control_forecast", "ewma")


def features(history: np.ndarray, t: int) -> np.ndarray:
    """history: shape (4 approaches, 60 s), oldest first, ending at second t."""
    windows = history.reshape(4, 4, H).sum(axis=2)[:, ::-1]
    return np.column_stack([windows, windows.sum(axis=1) / 4, np.arange(4), np.full(4, t)])


class Forecaster:
    """`control` picks which forecast drives the signal: 'ewma', 'ml' or, to measure what forecasting adds, 'none'."""

    def __init__(self, control: str = "ewma", use_model: bool = True):
        self.model = load_model() if use_model else None
        self.control = control if self.model is not None or control == "none" else "ewma"
        self.ewma = np.zeros(4)
        self.history = np.zeros((4, 60))
        self.ml = np.zeros(4)

    def update(self, t: int, arrived) -> None:
        arrived = np.asarray(arrived, dtype=float)
        self.ewma = C.EWMA_KEEP * self.ewma + (1 - C.EWMA_KEEP) * arrived
        self.history = np.column_stack([self.history[:, 1:], arrived])
        if self.model is not None and t % C.PREDICT_EVERY_S == 0:
            self.ml = np.clip(self.model.predict(features(self.history, t)), 0, None)

    def moving_average(self) -> list[float]:
        return [float(x) for x in H * self.ewma]

    def control_forecast(self) -> list[float]:
        if self.control == "none":
            return [0.0] * 4
        return [float(x) for x in self.ml] if self.control == "ml" else self.moving_average()

    def display_forecast(self) -> list[float]:
        return [float(x) for x in self.ml] if self.model is not None else self.moving_average()


def replay_forecast(scenario: C.Scenario, seed: int = C.DEFAULT_SEED):
    """One run in steps of the horizon: what was predicted for each step, and what then arrived. Both are (steps, 4 roads) in PCU."""
    demand = generate(scenario, seed)
    arrived = np.zeros((demand.duration, 4))
    for v in demand.vehicles:
        arrived[v.t, v.approach] += C.PCU[v.kind]
    forecaster, predicted, actual = Forecaster(best_control()), [], []
    for t in range(demand.duration - H):
        forecaster.update(t, arrived[t])
        if t % H == 0 and t:
            predicted.append(forecaster.control_forecast())
            actual.append(arrived[t + 1:t + 1 + H].sum(axis=0))
    return np.array(predicted), np.array(actual)


def training_rows(seeds):
    X, y = [], []
    for scenario in C.SCENARIOS.values():
        for seed in seeds:
            demand = generate(scenario, seed)
            series = np.zeros((4, demand.duration))
            for v in demand.vehicles:
                series[v.approach, v.t] += C.PCU[v.kind]
            padded = np.column_stack([np.zeros((4, 60)), series])
            for t in range(0, demand.duration - H, C.PREDICT_EVERY_S):
                X.append(features(padded[:, t + 1:t + 61], t))
                y.append(series[:, t + 1:t + 1 + H].sum(axis=1))
    return np.vstack(X), np.concatenate(y)
