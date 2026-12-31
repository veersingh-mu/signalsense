"""The forecast shown on the Report page, and the switch that measures what it adds."""
import numpy as np

from engine import config as C
from engine.demand import generate
from engine.predictor import Forecaster, replay_forecast


def test_replayed_arrivals_are_the_real_ones():
    s = C.SCENARIOS["unbalanced"]
    predicted, arrived = replay_forecast(s)
    assert predicted.shape == arrived.shape == (C.DEFAULT_DURATION // C.PREDICT_HORIZON - 2, 4)
    H = C.PREDICT_HORIZON
    want = sum(C.PCU[v.kind] for v in generate(s, C.DEFAULT_SEED).vehicles if v.approach == 0 and H < v.t <= 2 * H)
    assert np.isclose(arrived[0, 0], want)


def test_forecast_can_be_switched_off():
    f = Forecaster("none", use_model=False)
    f.update(0, [5, 5, 5, 5])
    assert f.control_forecast() == [0.0] * 4 and max(f.moving_average()) > 0
