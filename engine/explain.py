"""Turns logged decisions into something an operator can check: the rule, the scores and what fixed timing would do."""
from __future__ import annotations

from . import config as C

SCORE, MAX_WAIT, AMBULANCE, FALLBACK, OPERATOR, PLAN = RULES = (
    "Highest score", "Max-wait safeguard", "Ambulance priority", "Sensor fallback", "Operator override", "Fixed plan")
RULE_OF = {"score": SCORE, "gap_out": SCORE, "max_green": SCORE, "fairness": MAX_WAIT, "pedestrian": MAX_WAIT,
           "emergency": AMBULANCE, "fallback": FALLBACK, "operator": OPERATOR, "fixed_plan": PLAN}


def fixed_phase(t: int) -> tuple[int, int]:
    """The phase the fixed plan serves at second t (clearance counts as the next phase), and when it starts."""
    starts, clock = [], 0
    for p in range(5):
        starts.append(clock)
        clock += C.PED_PHASE_S + C.ALL_RED_S if p == C.PED else C.FIXED_GREEN_S + C.AMBER_S + C.ALL_RED_S
    into = t % clock
    for p in range(5):
        green = C.PED_PHASE_S if p == C.PED else C.FIXED_GREEN_S
        if into < starts[p] + green:
            return p, t - into + starts[p]
    return 0, t - into + clock


def counterfactual(j, t: int, chosen: int) -> str:
    """What fixed timing would have done instead, using the arrivals this run really contains."""
    planned, _ = fixed_phase(t)
    if planned == chosen:
        return f"Fixed timing would also have given green to {C.PHASES[chosen]}."
    ahead = next((s for s in range(1, C.FIXED_GREEN_S) if fixed_phase(t + s)[0] == chosen), C.FIXED_GREEN_S)
    start = f"Fixed timing would have given green to {C.PHASES[planned]}; "
    if chosen == C.PED:
        n = j.peds_arriving(t, t + ahead)
        return start + f"{n} more {'person' if n == 1 else 'people'} would have joined the wait to cross in the next {ahead} s."
    return start + f"{C.PHASES[chosen]} queue would have grown by {j.pcu_arriving(chosen, t, t + ahead):.1f} PCU in the next {ahead} s."


def log_rows(j) -> list[dict]:
    """The decision log, one flat row per decision. green_s is how long the phase it chose stayed green."""
    return [{"time_s": d.t, "phase": d.to_phase, "from_phase": d.from_phase, "green_s": d.green_s, "rule": d.rule,
             "trigger": d.trigger, **{f"score_{p}": s for p, s in d.scores.items()},
             **{f"quality_{a}": m for a, m in zip(C.APPROACHES, d.quality)}, "reason": d.reason,
             "counterfactual": d.counterfactual} for d in j.decisions]


def questions(j, count: int = 3) -> list:
    """Decisions that show different rules, earliest first: something to test an operator on."""
    picked = {}
    for d in j.decisions:
        if d.from_phase != d.to_phase and d.t >= 60:
            picked.setdefault(d.rule, d)
    order = [r for r in (AMBULANCE, FALLBACK, SCORE, MAX_WAIT) if r in picked][:count]
    return sorted((picked[r] for r in order), key=lambda d: d.t)
