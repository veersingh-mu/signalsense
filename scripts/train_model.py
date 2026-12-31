"""Train the demand model, score it on unseen seeds, then pick the forecast used for control."""
import _path  # noqa: F401
import json
from concurrent.futures import ProcessPoolExecutor

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error

from engine import config as C
from engine.predictor import DATA, FEATURES, METRICS_PATH, MODEL_PATH, training_rows
from engine.runner import run

CONTROL_SEEDS = range(1, 9)   # separate from the evidence seeds


def control_job(args):
    scenario, forecast, seed = args
    return run(C.SCENARIOS[scenario], "adaptive", seed, forecast=forecast).metrics.avg_wait


if __name__ == "__main__":
    DATA.mkdir(exist_ok=True)
    X, y = training_rows(range(1000, 1048))
    Xt, yt = training_rows(range(1048, 1060))
    model = HistGradientBoostingRegressor(max_iter=150, max_depth=4, random_state=42).fit(X, y)
    pred = np.clip(model.predict(Xt), 0, None)
    joblib.dump(model, MODEL_PATH)

    pick = np.random.default_rng(42).choice(len(yt), 400, replace=False)
    waits = {}
    with ProcessPoolExecutor(max_workers=8) as pool:
        for forecast in ("ewma", "ml"):
            jobs = [(s, forecast, seed) for s in C.SCENARIOS for seed in CONTROL_SEEDS]
            waits[forecast] = float(np.mean(list(pool.map(control_job, jobs, chunksize=5))))
    result = {
        "features": FEATURES, "train_rows": len(y), "test_rows": len(yt),
        "mae_model": float(mean_absolute_error(yt, pred)),
        "mae_repeat_last_window": float(mean_absolute_error(yt, Xt[:, 0])),
        "control_wait_s": waits,
        "control_forecast": "ml" if waits["ml"] <= waits["ewma"] else "ewma",
        "sample_actual": [round(float(v), 2) for v in yt[pick]],
        "sample_predicted": [round(float(v), 2) for v in pred[pick]],
    }
    METRICS_PATH.write_text(json.dumps(result, indent=1))
    print({k: v for k, v in result.items() if not k.startswith("sample")})
