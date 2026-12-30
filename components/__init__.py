import shutil
from pathlib import Path

import plotly
import streamlit.components.v1 as components

HERE = Path(__file__).parent
junction_view = components.declare_component("junction", path=str(HERE / "junction"))

# st.plotly_chart rebuilds a chart whenever its data changes. Live charts use the plotly.js
# file bundled with the Python package and update in place, which also works offline.
_library = HERE / "live_chart" / "plotly.min.js"
_source = Path(plotly.__file__).parent / "package_data" / "plotly.min.js"
if not _library.exists() or _library.stat().st_size != _source.stat().st_size:
    shutil.copyfile(_source, _library)
_live_chart = components.declare_component("live_chart", path=str(HERE / "live_chart"))


def live_chart(fig, key: str) -> None:
    _live_chart(figure=fig.to_json(), key=key, default=None)
