"""Page-level checks with Streamlit's own test runner."""
from pathlib import Path

import pytest
import requests
from streamlit.testing.v1 import AppTest

from engine import config as C
from engine.runner import kinds
from views import state

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def blocked(*_, **__):
        raise requests.ConnectionError("blocked")
    monkeypatch.setattr(requests, "get", blocked)


def open_app():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    assert not app.exception
    return app


def press(app, label):
    next(b for b in app.button if b.label == label).click().run()
    assert not app.exception


def test_live_page_works_offline_and_buttons_act():
    app = open_app()
    press(app, "Start")
    assert app.session_state.run["running"]
    press(app, "Dispatch ambulance")
    press(app, "Fail sensor")
    run = app.session_state.run
    run["last"] = 0
    app.run()
    for j in (run["fixed"], run["adaptive"]):
        assert sum(v.kind == "ambulance" for v in j.vehicles) + len(j._pending) == 1
    press(app, "Pause")
    assert not app.session_state.run["running"]
    press(app, "Reset")
    assert app.session_state.run["fixed"].t == 0


def test_run_can_be_started_beside_the_settings():
    """Choosing a scenario or failing a sensor should not need a scroll back to the top."""
    app = open_app()
    def below(name):
        next(b for b in app.button if b.key == f"{name}_settings").click().run()
        assert not app.exception
    app.selectbox(key="live_scenario").select("unbalanced").run()
    press(app, "Fail sensor")
    below("go_start")
    run = app.session_state.run
    assert run["running"] and run["scenario"].id == "unbalanced"
    run["last"] = 0
    app.run()
    assert run["adaptive"].controller.modes.count("fallback") == 1      # only the failed road, and only it
    below("go_pause")
    assert not app.session_state.run["running"]


@pytest.mark.parametrize("page", ["camera", "corridor", "evidence", "scenarios", "how_it_works", "report"])
def test_other_pages_render(page):
    app = open_app()
    app.switch_page(f"views/{page}.py").run()
    assert not app.exception


def test_report_shows_the_latest_run():
    app = open_app()
    press(app, "Start")
    run = app.session_state.run
    while run["fixed"].t < 65:
        run["last"] = -10 ** 9
        state.advance(run)
    app.switch_page("views/report.py").run()
    assert not app.exception
    assert any("first 1 min 5 s of traffic" in m.value for m in app.markdown)


def test_evidence_can_be_regenerated():
    app = open_app()
    app.switch_page("views/evidence.py").run()
    next(b for b in app.button if b.label == "Run again").click().run(timeout=150)
    assert not app.exception
    assert len(app.session_state.evidence) == 5 * (sum(len(kinds(s)) for s in C.SCENARIOS.values()) + len(C.CORRIDOR_MODES))


def test_sensor_noise_slider_and_badges():
    app = open_app()
    next(s for s in app.slider if "noise" in s.label).set_value(35).run()
    assert not app.exception and app.session_state.run["adaptive"].sensors.noise == 0.35
    assert app.session_state.run["fixed"].sensors.noise == 0
    press(app, "Fail sensor")
    press(app, "Start")
    text = " ".join(m.value for m in app.markdown)
    assert "Fallback" in text and "Normal" in text


def test_operator_can_take_and_return_the_signal():
    app = open_app()
    press(app, "Start")
    app.selectbox(key="force_phase").set_value(2).run()
    press(app, "Force phase")
    assert app.session_state.run["adaptive"].forced["phase"] == 2
    press(app, "Release")
    assert app.session_state.run["adaptive"].forced is None


def test_operator_check_reveals_the_logged_answer():
    app = open_app()
    app.switch_page("views/how_it_works.py").run()
    for i in (1, 2, 3):
        app.radio(key=f"check_phase_{i}").set_value(app.radio(key=f"check_phase_{i}").options[0])
        app.radio(key=f"check_rule_{i}").set_value("Highest score")
        [b for b in app.button if b.label == "Show the answer"][i - 1].click().run()
        assert not app.exception
    text = " ".join(m.value for m in app.markdown)
    assert text.count("From the log:") == 3 and "of 6 answers right" in text


def test_operator_check_asks_for_both_answers():
    app = open_app()
    app.switch_page("views/how_it_works.py").run()
    prompt = "Choose an answer to both questions first"
    assert prompt not in [c.value for c in app.caption]
    [b for b in app.button if b.label == "Show the answer"][0].click().run()
    assert [c.value for c in app.caption].count(prompt) == 1
    app.radio(key="check_rule_1").set_value("Highest score")
    [b for b in app.button if b.label == "Show the answer"][0].click().run()
    assert [c.value for c in app.caption].count(prompt) == 1 and not app.exception


def test_guided_demo_reaches_its_end(monkeypatch):
    app = open_app()
    press(app, "Run guided demo")
    run, captions = app.session_state.run, []
    while run["running"]:
        run["last"] = -10 ** 9
        state.advance(run)
        if run["demo"]["caption"] not in captions[-1:]:
            captions.append(run["demo"]["caption"])
    print("\n".join(captions))
    assert run["fixed"].t == 480 and run["demo"]["done"]
    assert run["adaptive"].controller.mode == "adaptive"
    assert len(captions) >= 6


def test_sample_counts_can_be_replayed():
    app = open_app()
    app.switch_page("views/evidence.py").run()
    app.button(key="use_sample").click().run(timeout=60)
    assert not app.exception and not app.error
    assert any("Sample, not real data" in m.value for m in app.markdown)
