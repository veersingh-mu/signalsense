"""Replay counted traffic: a CSV of time, approach, vehicle_type and count becomes demand for every controller."""
from __future__ import annotations

import csv
import random
import re
from collections import Counter
from dataclasses import dataclass

from . import config as C
from .demand import Arrival, Demand
from .predictor import DATA, best_control
from .runner import run_demand

SAMPLE_PATH = DATA / "sample_counts_not_real.csv"
COLUMNS = ("time", "approach", "vehicle_type", "count")
KINDS = ("two_wheeler", "auto", "car", "bus", "truck")
ALIASES = {"motorcycle": "two_wheeler", "motorbike": "two_wheeler", "bike": "two_wheeler", "scooter": "two_wheeler",
           "auto_rickshaw": "auto", "autorickshaw": "auto", "rickshaw": "auto", "pedestrians": "pedestrian"}
MIN_S, MAX_S, MAX_VEHICLES = 60, 2 * 3600, 10_000
PLACEMENTS = 3


class CountError(ValueError):
    """A problem with the file, worded for the person who made it."""


@dataclass(frozen=True)
class Counts:
    scenario: C.Scenario
    rows: tuple[tuple[int, int, str, int], ...]      # start second, approach, type, count
    interval: int
    note: str

    def place(self, seed: int) -> Demand:
        """Put every counted vehicle at a random second of its period. Turns were not counted, so they are drawn."""
        rng = random.Random(f"replay-{seed}")
        vehicles, people = [], []
        for start, a, kind, n in self.rows:
            for _ in range(n):
                t = start + rng.randrange(self.interval)
                if kind == "pedestrian":
                    people.append((t, a))
                else:
                    vehicles.append(Arrival(t, a, kind, rng.choices(list(C.TURN_SHARE), list(C.TURN_SHARE.values()))[0]))
        vehicles.sort(key=lambda v: v.t)
        people.sort()
        end = max(start for start, *_ in self.rows) + self.interval
        return Demand(tuple(vehicles), tuple(t for t, _ in people), end, seed, tuple(a for _, a in people))

    @property
    def demand(self) -> Demand:
        return self.place(0)


def decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise CountError("This file is not plain CSV text. Save it as CSV (UTF-8) and try again.") from None


def seconds(text: str, line: int) -> int:
    if re.fullmatch(r"\d{1,6}(\.0+)?", text):
        return int(float(text))
    clock = re.fullmatch(r"(\d{1,2}):([0-5]\d)(?::([0-5]\d))?", text)
    if not clock:
        raise CountError(f"Line {line}: the time '{text[:20]}' is not seconds, HH:MM or HH:MM:SS.")
    h, m, s = (int(x or 0) for x in clock.groups())
    return h * 3600 + m * 60 + s


def parse(text: str) -> Counts:
    lines = [(i, x) for i, x in enumerate(text.splitlines(), 1) if x.strip()]
    note = " ".join(x for _, x in lines if x.startswith("#"))
    lines = [(i, x) for i, x in lines if not x.startswith("#")]
    if not lines:
        raise CountError("The file is empty.")
    table = list(csv.reader(x for _, x in lines))
    head = [h.strip().lower().replace(" ", "_") for h in table[0]]
    missing = [c for c in COLUMNS if c not in head]
    if missing:
        raise CountError(f"Missing column: {', '.join(missing)}. The file needs {', '.join(COLUMNS)}.")
    where = [head.index(c) for c in COLUMNS]
    totals = Counter()
    for (line, _), cells in zip(lines[1:], table[1:]):
        if len(cells) <= max(where):
            raise CountError(f"Line {line}: it has fewer columns than the first line.")
        time, road, kind, count = (cells[i].strip() for i in where)
        name = kind.lower().replace(" ", "_").replace("-", "_")
        kind_id = ALIASES.get(name, name)
        roads = [i for i, a in enumerate(C.APPROACHES) if road.lower() in (a.lower(), a[0].lower())]
        if not roads:
            raise CountError(f"Line {line}: the approach '{road[:20]}' is not North, East, South or West.")
        if kind_id not in (*KINDS, "pedestrian"):
            raise CountError(f"Line {line}: the vehicle type '{kind[:20]}' is not one of {', '.join(KINDS)} or pedestrian.")
        if not re.fullmatch(r"\d{1,6}(\.0+)?", count):
            raise CountError(f"Line {line}: the count '{count[:20]}' is not a whole number of 0 or more.")
        totals[seconds(time, line), roads[0], kind_id] += int(float(count))
    if not sum(n for (_, _, kind), n in totals.items() if kind != "pedestrian"):
        raise CountError("The file has no vehicles in it.")
    starts = sorted({t for t, *_ in totals})
    if len(starts) < 2:
        raise CountError("The file needs at least two different times, so the length of a counting period is known.")
    interval = min(b - a for a, b in zip(starts, starts[1:]))
    length = starts[-1] - starts[0] + interval
    if not MIN_S <= length <= MAX_S:
        raise CountError(f"The counts cover {length} s. They must cover between 1 minute and {MAX_S // 3600} hours.")
    vehicles = Counter()
    pcu = [0.0] * 4
    for (_, a, kind), n in totals.items():
        if kind != "pedestrian":
            vehicles[kind] += n
            pcu[a] += n * C.PCU[kind]
    total, people = sum(vehicles.values()), sum(n for (_, _, kind), n in totals.items() if kind == "pedestrian")
    if total > MAX_VEHICLES or people > MAX_VEHICLES:
        raise CountError(f"The file has {max(total, people):,} vehicles or pedestrians. The limit is {MAX_VEHICLES:,} of each.")
    scenario = C.Scenario("replay", "Uploaded counts", "Counted traffic, replayed.", tuple(round(x * 3600 / length) for x in pcu),
                          {k: vehicles[k] / total for k in KINDS}, round(people * 3600 / length))
    rows = tuple((t - starts[0], a, kind, n) for (t, a, kind), n in sorted(totals.items()) if n)
    # An empty first or last period is still part of the count
    return Counts(scenario, rows + ((starts[-1] - starts[0], 0, "car", 0),), interval, note.lower())


def compare(counts: Counts) -> dict[str, dict]:
    """Mean results of each controller on the same counted traffic."""
    out = {}
    for kind in C.CONTROLLERS:
        rows = [run_demand(counts.scenario, counts.place(seed), kind, forecast=best_control()).metrics.as_dict() for seed in range(PLACEMENTS)]
        out[kind] = {k: sum(r[k] for r in rows) / PLACEMENTS for k in rows[0] if isinstance(rows[0][k], (int, float))}
    return out
