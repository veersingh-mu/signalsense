"""Regenerate data/evidence.csv: every scenario, controller and seed."""
import _path  # noqa: F401
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from engine import config as C
from engine.runner import EVIDENCE_PATH, run
from engine.predictor import best_control


def job(args):
    scenario, kind, seed = args
    return run(C.SCENARIOS[scenario], kind, seed, forecast=best_control()).row()


if __name__ == "__main__":
    jobs = [(s, k, seed) for s in C.SCENARIOS for k in C.CONTROLLERS for seed in C.EVIDENCE_SEEDS]
    with ProcessPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(job, jobs, chunksize=10))
    df = pd.DataFrame(rows).drop(columns="ambulance_wait")
    df.to_csv(EVIDENCE_PATH, index=False)
    print(df.pivot_table(index="scenario", columns="controller", values="avg_wait").round(1))
