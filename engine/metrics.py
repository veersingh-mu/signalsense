from __future__ import annotations

from dataclasses import asdict, dataclass

from . import config as C


@dataclass(frozen=True)
class MetricSnapshot:
    t: int
    avg_wait: float
    queue_pcu: float          # mean queue over the run so far
    max_wait: int
    throughput: int
    ped_wait: float
    ped_max_wait: int
    yield_s: int              # seconds a turning vehicle held its lane to let people cross
    idle_fuel_l: float
    co2_kg: float
    ambulance_wait: float | None = None

    def as_dict(self) -> dict:
        return asdict(self)


def compute(j) -> MetricSnapshot:
    """Counts everyone generated so far, including those still queued."""
    waits = [v.waited for v in j.vehicles]
    litres = [(v.kind, v.waited / 3600 * C.IDLE_L_PER_H[v.kind]) for v in j.vehicles]
    peds = [(p.served_at if p.served_at is not None else j.t) - p.arrived_at for p in j.pedestrians]
    ambulances = [v.waited for v in j.vehicles if v.kind == "ambulance"]
    return MetricSnapshot(
        t=j.t,
        avg_wait=sum(waits) / len(waits) if waits else 0.0,
        queue_pcu=j.queue_sum / j.t if j.t else 0.0,
        max_wait=max(waits, default=0),
        throughput=j.released,
        ped_wait=sum(peds) / len(peds) if peds else 0.0,
        ped_max_wait=max(peds, default=0),
        yield_s=j.yield_s,
        idle_fuel_l=sum(x for _, x in litres),
        co2_kg=sum(x * C.CO2_KG_PER_L[k] for k, x in litres),
        ambulance_wait=sum(ambulances) / len(ambulances) if ambulances else None,
    )
