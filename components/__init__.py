import shutil
from pathlib import Path

import plotly
import streamlit.components.v1 as components

HERE = Path(__file__).parent
junction_view = components.declare_component("junction", path=str(HERE / "junction"))

# A line drawing of a junction made with Hairline: the road under the pointer gets the green.
crossroads = components.declare_component("crossroads", path=str(HERE / "crossroads"))

# A street video with counted vehicles boxed, and the signal decision for each second of it.
camera_view = components.declare_component("camera", path=str(HERE / "camera"))

# The first screen's fan of glass cards, drawn with Three.js. The source is frontend/hero.js.
hero_fan = components.declare_component("hero", path=str(HERE / "hero"))

# Panels made with the Astryx design system. The source is in frontend/.
_panels = components.declare_component("panels", path=str(HERE / "panels"))
TOKENS = (HERE / "panels" / "tokens.css").read_text(encoding="utf-8")
GRID = (HERE / "panels" / "grid.css").read_text(encoding="utf-8")
GRID_OVERLAY = (HERE / "grid_overlay.js").read_text(encoding="utf-8")


def script(name: str) -> str:
    """Read when a page opens, not once at import: a running server notices changed Python files, but not changed scripts."""
    return (HERE / name).read_text(encoding="utf-8")


def panel(kind: str, key: str, **props) -> None:
    _panels(kind=kind, key=key, default=None, **props)


# st.plotly_chart rebuilds a chart whenever its data changes. Live charts use the plotly.js
# file bundled with the Python package and update in place, which also works offline.
_library = HERE / "live_chart" / "plotly.min.js"
_source = Path(plotly.__file__).parent / "package_data" / "plotly.min.js"
if not _library.exists() or _library.stat().st_size != _source.stat().st_size:
    shutil.copyfile(_source, _library)
_live_chart = components.declare_component("live_chart", path=str(HERE / "live_chart"))


def live_chart(fig, key: str) -> None:
    _live_chart(figure=fig.to_json(), key=key, default=None)
