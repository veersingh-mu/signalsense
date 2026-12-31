"""Regenerate data/evidence.csv, or data/evidence_sumo.csv with --sumo (10 seeds)."""
import _path  # noqa: F401
import sys
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from engine import config as C
from engine.runner import EVIDENCE_PATH, SUMO_EVIDENCE_PATH, kinds, run
from engine.predictor import best_control


def job(args):
    scenario, kind, seed, simulator = args
    return run(C.SCENARIOS[scenario], kind, seed, forecast=best_control(), simulator=simulator).row()


if __name__ == "__main__":
    simulator = "sumo" if "--sumo" in sys.argv else "builtin"
    seeds = C.EVIDENCE_SEEDS[:10] if simulator == "sumo" else C.EVIDENCE_SEEDS
    jobs = [(s, k, seed, simulator) for s in C.SCENARIOS for k in kinds(C.SCENARIOS[s]) for seed in seeds]
    with ProcessPoolExecutor(max_workers=8) as pool:
        rows = list(pool.map(job, jobs, chunksize=5))
    df = pd.DataFrame(rows).drop(columns="ambulance_wait")
    df.to_csv(SUMO_EVIDENCE_PATH if simulator == "sumo" else EVIDENCE_PATH, index=False)
    print(df.pivot_table(index="scenario", columns="controller", values="avg_wait").round(1))
