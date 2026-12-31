"""The recorded street counts and the signal that reads them."""
import pytest

from engine import camera
from engine import config as C


@pytest.fixture(scope="module")
def recording():
    return camera.load()


@pytest.fixture(scope="module")
def rows(recording):
    return camera.replay(recording)


def test_recording_is_complete(recording):
    assert len(recording["in_view"]) == len(recording["entered"]) == recording["seconds"]
    for second in recording["in_view"]:
        for side in camera.SIDES.values():
            assert set(second[side]) <= set(C.PCU)


def test_camera_roads_use_the_recorded_counts(recording, rows):
    for row in rows:
        for road, side in camera.SIDES.items():
            assert row["queue"][road] == round(camera.pcu(recording["in_view"][row["t"] % recording["seconds"]][side]), 1)


def test_signal_keeps_its_safety_limits(rows):
    assert len({r["phase"] for r in rows}) == 5, "every road and the pedestrians get a turn"
    start = 0
    for i, row in enumerate(rows[1:], 1):
        if (row["phase"], row["light"]) != (rows[i - 1]["phase"], rows[i - 1]["light"]):
            if rows[i - 1]["light"] == "green":
                assert C.MIN_GREEN <= i - start <= C.MAX_GREEN
            start = i


def test_counts_change_the_decision(recording, rows):
    empty = {**recording, "in_view": [{"right": {}, "left": {}}] * recording["seconds"],
             "entered": [{"right": {}, "left": {}}] * recording["seconds"]}
    assert [r["changed"] for r in camera.replay(empty)] != [r["changed"] for r in rows]


def test_accuracy_figures_add_up(recording):
    for side, p in recording["check"]["passed"].items():
        assert p["right_type"] <= p["matched"] <= min(p["by_eye"], p["computer"])
        assert len(recording["passed"][side]) == p["computer"]
