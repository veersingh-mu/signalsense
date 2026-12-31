"""Every decision can be explained, checked and overridden."""
import pytest

from engine import config as C
from engine.demand import generate
from engine.explain import AMBULANCE, FALLBACK, OPERATOR, RULES, fixed_phase, log_rows, questions
from engine.runner import make_controller
from engine.simulator import Junction


def build(scenario="peak", kind="adaptive", seed=101):
    s = C.SCENARIOS[scenario]
    return Junction(s, generate(s, seed), make_controller(kind, s))


def finish(j, until=None):
    while j.t < (until or j.duration):
        j.step()
    return j


def test_every_decision_has_scores_a_rule_and_a_counterfactual():
    j = finish(build("sensor_failure"))
    assert len(j.decisions) > 10
    for d in j.decisions:
        assert d.rule in RULES and len(d.scores) == 5 and len(d.quality) == 4
        for (name, s), terms in zip(d.scores.items(), d.terms):
            assert s == pytest.approx(sum(terms), abs=0.002), name
        if d.from_phase != d.to_phase:
            assert d.counterfactual.startswith("Fixed timing would")


def test_fixed_phase_matches_the_real_fixed_controller():
    j = build(kind="fixed")
    while j.t < j.duration:
        if j.light == "green":
            assert fixed_phase(j.t)[0] == j.phase
        j.step()


def test_counterfactual_queue_growth_is_what_the_demand_really_brings():
    j = finish(build("unbalanced"))
    d = next(d for d in j.decisions if "queue would have grown" in d.counterfactual)
    a, seconds = C.PHASES.index(d.to_phase), int(d.counterfactual.split(" next ")[1].split()[0])
    truth = sum(C.PCU[v.kind] for v in j.vehicles if v.approach == a and d.t <= v.arrived_at < d.t + seconds)
    assert f"grown by {truth:.1f} PCU" in d.counterfactual


@pytest.mark.parametrize("phase", range(5))
def test_override_forces_a_phase_with_full_clearance(phase):
    j = finish(build(), 100)
    j.override(phase, 40)
    lights, held = [], 0
    while j.t < 260:
        now = (j.phase, j.light)
        if not lights or lights[-1][0] != now:
            lights.append([now, 0])
        lights[-1][1] += 1
        held += j.forced is not None and now == (phase, "green")
        j.step()
    assert held >= 40 and j.forced is None
    for ((p, light), n), ((_, after), _) in zip(lights[1:-1], lights[2:]):
        assert (light, after) != ("green", "green")
        assert light != "amber" or (n == C.AMBER_S and after == "all_red")
        assert light != "all_red" or n == C.ALL_RED_S
    d = next(d for d in j.decisions if d.trigger == "operator")
    assert d.rule == OPERATOR and d.reason.startswith("Operator override")


def test_override_can_be_released():
    j = finish(build(), 50)
    j.override(2, 120)
    finish(j, 80)
    j.release()
    finish(j, 200)
    assert j.phase != 2 or j.decisions[-1].trigger != "operator"


def test_log_has_the_columns_an_operator_needs():
    rows = log_rows(finish(build()))
    assert {"time_s", "phase", "green_s", "rule", "score_North", "score_Pedestrians", "quality_East", "counterfactual"} <= set(rows[0])
    starts = [r for r in rows if r["phase"] != r["from_phase"]]
    for r, after in zip(starts, starts[1:]):
        clearance = C.ALL_RED_S + (C.AMBER_S if r["from_phase"] != "Pedestrians" else 0)
        assert r["green_s"] == after["time_s"] - r["time_s"] - clearance


def test_questions_cover_three_different_rules():
    j = build("sensor_failure")
    finish(j, 700)
    j.add_ambulance(3)
    q = questions(finish(j))
    assert len(q) == 3 and {AMBULANCE, FALLBACK} < {d.rule for d in q}
