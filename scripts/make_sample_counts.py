"""Write data/sample_counts_not_real.csv: one-minute counts of our own simulated Mixed scenario, to show the upload format."""
import _path  # noqa: F401
from collections import Counter

from engine import config as C
from engine.demand import generate
from engine.replay import KINDS, SAMPLE_PATH

demand = generate(C.SCENARIOS["mixed"], 7)
counts = Counter((v.t // 60, v.approach, v.kind) for v in demand.vehicles)
counts.update((t // 60, a, "pedestrian") for t, a in zip(demand.pedestrians, demand.crosswalks))
with SAMPLE_PATH.open("w", encoding="utf-8", newline="\n") as f:
    f.write("# sample, not real data: made by the SignalSense simulator to show the file format\ntime,approach,vehicle_type,count\n")
    for minute in range(demand.duration // 60):
        for a, road in enumerate(C.APPROACHES):
            for kind in (*KINDS, "pedestrian"):
                f.write(f"08:{minute:02d},{road},{kind},{counts[minute, a, kind]}\n")
print("Wrote", SAMPLE_PATH)
