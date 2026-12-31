"""Seeded arrivals. Generated once, then handed unchanged to every controller."""
from __future__ import annotations

import random
from dataclasses import dataclass

from . import config as C


@dataclass(frozen=True)
class Arrival:
    t: int
    approach: int
    kind: str
    turn: str


@dataclass(frozen=True)
class Demand:
    vehicles: tuple[Arrival, ...]
    pedestrians: tuple[int, ...]
    duration: int
    seed: int = 0
    crosswalks: tuple[int, ...] = ()      # which arm each pedestrian wants to cross


def average_pcu(mix: dict[str, float]) -> float:
    return sum(C.PCU[k] * share for k, share in mix.items())


def profile(t: float, duration: int) -> float:
    half = duration / 2
    return 0.7 + 0.6 * max(0.0, 1 - abs(t - half) / half)


def generate(scenario: C.Scenario, seed: int, duration: int = C.DEFAULT_DURATION) -> Demand:
    rng, turn_rng = random.Random(seed), random.Random(f"turns-{seed}")
    kinds, shares = list(scenario.mix), list(scenario.mix.values())
    turns, turn_shares = list(C.TURN_SHARE), list(C.TURN_SHARE.values())
    avg = average_pcu(scenario.mix)
    vehicles, pedestrians = [], []
    for t in range(duration):
        f = profile(t, duration)
        for a, demand in enumerate(scenario.demand_pcu_h):
            if rng.random() < demand * f / avg / 3600:
                kind = rng.choices(kinds, shares)[0]
                vehicles.append(Arrival(t, a, kind, turn_rng.choices(turns, turn_shares)[0]))
        if rng.random() < scenario.ped_per_h / 3600:
            pedestrians.append(t)
    walk_rng = random.Random(f"crosswalks-{seed}")
    crosswalks = walk_rng.choices(range(4), scenario.ped_share, k=len(pedestrians))
    return Demand(tuple(vehicles), tuple(pedestrians), duration, seed, tuple(crosswalks))
