"""Regenerate data/evidence.csv, or data/evidence_sumo.csv with --sumo (10 seeds). --corridor refreshes only the corridor rows."""
import _path  # noqa: F401
import sys
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from engine import config as C
from engine.corridor import make_corridor
from engine.predictor import best_control
from engine.runner import EVIDENCE_PATH, SUMO_EVIDENCE_PATH, kinds, run


def job(args):
    scenario, kind, seed, simulator = args
    if scenario == "corridor":
        return make_corridor(kind, seed, simulator).run().row()
    return run(C.SCENARIOS[scenario], kind, seed, forecast=best_control(), simulator=simulator).row()


if __name__ == "__main__":
    simulator, path = ("sumo", SUMO_EVIDENCE_PATH) if "--sumo" in sys.argv else ("builtin", EVIDENCE_PATH)
    seeds = C.EVIDENCE_SEEDS[:10] if simulator == "sumo" else C.EVIDENCE_SEEDS
    jobs = [("corridor", k, seed, simulator) for k in C.CORRIDOR_MODES for seed in seeds]
    kept = pd.DataFrame()
    if "--corridor" in sys.argv:
        kept = pd.read_csv(path).query("scenario != 'corridor'")
    else:
        jobs += [(s, k, seed, simulator) for s in C.SCENARIOS for k in kinds(C.SCENARIOS[s]) for seed in seeds]
    with ProcessPoolExecutor(max_workers=8) as pool:
        rows = list(pool.map(job, jobs, chunksize=2))
    new = pd.DataFrame(rows).drop(columns="ambulance_wait", errors="ignore")
    corridor = new.scenario == "corridor"
    df = pd.concat([kept, new[~corridor], new[corridor]], ignore_index=True)
    df.to_csv(path, index=False)
    print(df.pivot_table(index="scenario", columns="controller", values="avg_wait").round(1).to_string())
    print(df[df.scenario == "corridor"].groupby("controller")[["travel_time_s", "stops", "side_max_wait"]].mean().round(1).to_string())
