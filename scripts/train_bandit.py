"""Train the weight-tuning bandit on seeds 1-40, then evaluate on seeds 101-120."""
import _path  # noqa: F401
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict

from engine import config as C
from engine.bandit import ARMS, BANDIT_FILE, reward, train
from engine.predictor import DATA

if __name__ == "__main__":
    result = train()
    chosen, default = ARMS[result["best"]], C.Weights()
    with ProcessPoolExecutor(max_workers=8) as pool:
        scores = [list(pool.map(reward, [w] * 20, C.EVIDENCE_SEEDS)) for w in (chosen, default)]
    result |= {"weights": asdict(chosen), "arms": [asdict(a) for a in ARMS],
               "test_reward_learned": sum(scores[0]) / 20, "test_reward_default": sum(scores[1]) / 20}
    (DATA / BANDIT_FILE).write_text(json.dumps(result, indent=1))
    print({k: result[k] for k in ("best", "weights", "counts", "test_reward_learned", "test_reward_default")})
