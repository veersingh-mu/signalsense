"""Epsilon-greedy bandit that tunes score weights. Safety guards are not learnable."""
from __future__ import annotations

import random
from itertools import product

from . import config as C
from .runner import run

ARMS = [C.Weights(queue=q, wait=w, margin=m) for q, w, m in product((0.4, 0.5, 0.6), (0.2, 0.3), (0.35, 0.45))]
SCENARIOS = ["low", "peak", "unbalanced", "mixed"]
BANDIT_FILE = "bandit.json"


def reward(weights: C.Weights, seed: int) -> float:
    runs = [run(C.SCENARIOS[s], "adaptive", seed, weights=weights).metrics for s in SCENARIOS]
    return -sum(m.avg_wait + 0.2 * m.ped_wait for m in runs) / len(runs)


def train(reward_fn=reward, seeds=range(1, 41), start=0.5, end=0.05, rng_seed=42) -> dict:
    rng, seeds = random.Random(rng_seed), list(seeds)
    counts, values, history = [0] * len(ARMS), [0.0] * len(ARMS), []
    for i, seed in enumerate(seeds):
        epsilon = start + (end - start) * i / (len(seeds) - 1)
        tried = [a for a in range(len(ARMS)) if counts[a]]
        explore = not tried or rng.random() < epsilon
        arm = rng.randrange(len(ARMS)) if explore else max(tried, key=values.__getitem__)
        r = reward_fn(ARMS[arm], seed)
        counts[arm] += 1
        values[arm] += (r - values[arm]) / counts[arm]
        history.append({"episode": i + 1, "arm": arm, "reward": round(r, 3), "explored": explore})
    best = max((a for a in range(len(ARMS)) if counts[a]), key=values.__getitem__)
    return {"history": history, "counts": counts, "best": best}
