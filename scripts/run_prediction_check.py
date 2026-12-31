"""Does the 15 s forecast help? The same traffic, with the forecast on and off. Writes data/prediction.csv."""
from concurrent.futures import ProcessPoolExecutor

import _path  # noqa: F401
import pandas as pd

from engine import config as C
from engine.predictor import best_control
from engine.runner import PREDICTION_PATH, run


def pair(job):
    scenario, seed = job
    return [{"scenario": scenario, "seed": seed, "prediction": name,
             **{m: getattr(run(C.SCENARIOS[scenario], "adaptive", seed, forecast=forecast).metrics, m) for m in ("avg_wait", "queue_pcu", "max_wait")}}
            for name, forecast in (("on", best_control()), ("off", "none"))]


if __name__ == "__main__":
    jobs = [(s, seed) for s in C.SCENARIOS for seed in C.EVIDENCE_SEEDS]
    with ProcessPoolExecutor(4) as pool:
        rows = [row for two in pool.map(pair, jobs, chunksize=5) for row in two]
    pd.DataFrame(rows).to_csv(PREDICTION_PATH, index=False)
    print(pd.DataFrame(rows).groupby("prediction")[["avg_wait", "queue_pcu", "max_wait"]].mean())
