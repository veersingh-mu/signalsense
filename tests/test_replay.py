"""Uploaded counts: every counted vehicle is replayed, and a bad file gets a clear answer."""
from collections import Counter

import pytest

from engine import config as C
from engine import replay
from engine.replay import CountError, parse

HEAD = "time,approach,vehicle_type,count\n"


def test_every_counted_vehicle_is_replayed_in_its_own_period():
    counts = parse(HEAD + "0,North,car,5\n0,E,Motorcycle,3\n60,south,auto rickshaw,2\n60,West,pedestrian,4\n120,West,bus,1\n")
    for seed in range(5):
        d = counts.place(seed)
        assert Counter((v.t // 60, v.approach, v.kind) for v in d.vehicles) == {(0, 0, "car"): 5, (0, 1, "two_wheeler"): 3, (1, 2, "auto"): 2, (2, 3, "bus"): 1}
        assert len(d.pedestrians) == 4 and set(d.crosswalks) == {3} and all(60 <= t < 120 for t in d.pedestrians)
        assert d.duration == 180 and [v.t for v in d.vehicles] == sorted(v.t for v in d.vehicles)
    assert counts.scenario.demand_pcu_h == (100, 30, 40, 44)


def test_clock_times_and_seconds_mean_the_same():
    a = parse(HEAD + "08:00,North,car,5\n08:01,North,car,2\n")
    b = parse(HEAD + "0,North,car,5\n60,North,car,2\n")
    c = parse(HEAD + "08:00:00,North,car,5\n08:01:00,North,car,2\n")
    assert a == b == c


def test_quiet_periods_count():
    assert parse(HEAD + "0,North,car,0\n60,North,car,5\n120,North,car,0\n").demand.duration == 180


@pytest.mark.parametrize("text, says", [
    ("", "empty"), ("time,approach,count\n0,North,2\n", "vehicle_type"),
    (HEAD + "0,Up,car,2\n60,North,car,1\n", "Line 2"), (HEAD + "0,North,tank,2\n60,North,car,1\n", "tank"),
    (HEAD + "0,North,car,-2\n60,North,car,1\n", "-2"), (HEAD + "0,North,car,2.5\n60,North,car,1\n", "2.5"),
    (HEAD + "soon,North,car,2\n60,North,car,1\n", "soon"), (HEAD + "0,North,car\n", "Line 2"),
    (HEAD + "0,North,car,2\n", "two different times"), (HEAD + "0,North,car,0\n60,North,car,0\n", "no vehicles"),
    (HEAD + "0,North,car,2\n5,North,car,1\n", "between"), (HEAD + "0,North,car,2\n60,North,car,1\n90000,North,car,1\n", "between"),
    (HEAD + "0,North,car,99999\n60,North,car,1\n", "limit")])
def test_bad_files_get_a_clear_answer(text, says):
    with pytest.raises(CountError, match=says):
        parse(text)


def test_binary_file_is_refused():
    with pytest.raises(CountError, match="plain CSV"):
        replay.decode(b"\xff\xfe\x00\x81")


def test_sample_is_labelled_and_runs():
    text = replay.SAMPLE_PATH.read_text(encoding="utf-8")
    assert text.startswith("# sample, not real data") and "not_real" in replay.SAMPLE_PATH.name
    results = replay.compare(parse(text))
    assert set(results) == set(C.CONTROLLERS) and all(r["throughput"] > 0 for r in results.values())
