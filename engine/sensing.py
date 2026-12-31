"""Imperfect sensors, and the monitor that decides how far each approach's data can be trusted."""
from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass

from . import config as C

NORMAL, DEGRADED, FALLBACK = "normal", "degraded", "fallback"


@dataclass(frozen=True)
class Reading:
    t: int
    queue: float
    arrived: float


class Sensors:
    """Turns the true counts into what a sensor would report. `noise` is the mean relative count error.

    Half of the error changes every second and half drifts slowly, so averaging cannot remove it all.
    A noisy sensor also drops some readings. Random numbers depend only on the seed, never on the controller.
    """

    def __init__(self, seed: int, noise: float = 0.0):
        self.rng, self.noise = random.Random(f"sensors-{seed}"), noise
        self.drift = [self.rng.gauss(0, 1) for _ in range(4)]
        self.frozen: dict[int, Reading] = {}

    def read(self, j) -> list[Reading | None]:
        out: list[Reading | None] = []
        for a in range(4):
            fast, step, drop = self.rng.gauss(0, 1), self.rng.gauss(0, 1), self.rng.random()
            keep = C.NOISE_DRIFT_KEEP
            self.drift[a] = keep * self.drift[a] + (1 - keep * keep) ** 0.5 * step
            if not j.sensor_ok[a] or drop < self.noise * C.NOISE_DROP_SHARE:
                out.append(None)
                continue
            # A normal error with this spread has a mean absolute size equal to `noise`
            factor = max(0.0, 1 + self.noise * 1.2533 * (fast + self.drift[a]) / 2 ** 0.5)
            reading = Reading(j.t, j.queue_pcu(a) * factor, j.arrived_pcu[a] * factor)
            if a in self.frozen:
                reading = Reading(j.t, self.frozen[a].queue, 0.0)
            out.append(reading)
        return out

    def freeze(self, a: int, queue: float) -> None:
        """Make a sensor repeat one value, as a jammed detector does."""
        self.frozen[a] = Reading(0, queue, 0.0)


class QualityMonitor:
    """Scores one approach's data from 0 (unusable) to 1 (healthy) every second.

    score = (1 - share missing) x (1 - share of impossible jumps), over the last QUALITY_WINDOW_S seconds.
    A reported fault, a stuck value, or no reading for STALE_AFTER_S seconds sets it to 0.
    """

    def __init__(self, jump_limit: float = C.JUMP_LIMIT_PCU):
        self.jump_limit = jump_limit
        self.window: deque[tuple[bool, bool]] = deque(maxlen=C.QUALITY_WINDOW_S)     # missing, jumped
        self.recent: deque[float] = deque(maxlen=C.QUALITY_WINDOW_S)
        self.last: Reading | None = None
        self.last_time = 0
        self.same = 0
        self.last_bad: int | None = None
        self.score, self.mode = 1.0, NORMAL

    def update(self, t: int, reading: Reading | None, ok: bool, green_for: int) -> None:
        if not ok:
            self.window.clear()
            self.recent.clear()
            self.last, self.same, self.last_time = None, 0, t
        elif reading is None:
            self.window.append((True, False))
        else:
            jumped = (self.last is not None
                      and abs(reading.queue - self.last.queue) > self.jump_limit * (reading.t - self.last.t))
            self.window.append((False, jumped))
            # A queue has to move once its light is green, so an unchanged count then means a stuck sensor
            moving = green_for > C.START_LOSS_S and reading.queue > 0
            self.same = self.same + 1 if moving and self.last and reading.queue == self.last.queue else 0
            self.last, self.last_time = reading, reading.t
            self.recent.append(reading.queue)
        n = len(self.window) or 1
        missing, jumps = (sum(x[i] for x in self.window) / n for i in (0, 1))
        dead = not ok or self.same >= C.STUCK_AFTER_S or t - self.last_time > C.STALE_AFTER_S
        # Judge a short record as if the unseen part were healthy, so one bad reading is not a failure
        weight = n / C.QUALITY_WINDOW_S
        self.score = 0.0 if dead else (1 - missing * weight) * (1 - jumps * weight)
        if self.score < C.QUALITY_FALLBACK:
            self.last_bad = t
        held = self.last_bad is not None and t - self.last_bad <= C.SENSOR_RECOVERY
        self.mode = FALLBACK if held else DEGRADED if self.score < C.QUALITY_NORMAL else NORMAL

    def average(self) -> float:
        return sum(self.recent) / len(self.recent) if self.recent else 0.0
