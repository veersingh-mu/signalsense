"""Build engine/sumo/junction.net.xml: four arms, two lanes each way, driving on the left."""
import _path  # noqa: F401
import subprocess
import tempfile
from pathlib import Path

from engine import config as C
from engine.sumo_adapter import NET, sumo_binary

ARMS = [("N", 0, 1), ("E", 1, 0), ("S", 0, -1), ("W", -1, 0)]
FAR = C.STORAGE_M + 16    # leaves about 200 m of approach after the junction area is cut out

nodes = ['<node id="C" x="0" y="0" type="traffic_light"/>'] + [
    f'<node id="{n}" x="{x * FAR}" y="{y * FAR}" type="priority"/>' for n, x, y in ARMS]
edges = [f'<edge id="{n}_in" from="{n}" to="C" numLanes="2" speed="{C.SPEED_MPS}"/>'
         f'<edge id="{n}_out" from="C" to="{n}" numLanes="2" speed="{C.SPEED_MPS}"/>' for n, *_ in ARMS]
# Lane 0 is the kerb lane: left and straight. Lane 1: straight and right.
order, links = [n for n, *_ in ARMS], []
for i, n in enumerate(order):
    left, ahead, right = order[(i + 1) % 4], order[(i + 2) % 4], order[(i + 3) % 4]
    links += [f'<connection from="{n}_in" to="{to}_out" fromLane="{a}" toLane="{a}"/>'
              for to, a in ((left, 0), (ahead, 0), (ahead, 1), (right, 1))]

with tempfile.TemporaryDirectory() as tmp:
    files = {"nodes": nodes, "edges": edges, "connections": links}
    for name, rows in files.items():
        Path(tmp, name).write_text(f"<{name}>{''.join(rows)}</{name}>")
    NET.parent.mkdir(exist_ok=True)
    subprocess.run([sumo_binary("netconvert"), "-n", f"{tmp}/nodes", "-e", f"{tmp}/edges", "-x", f"{tmp}/connections",
                    "--lefthand", "--no-turnarounds", "--output.street-names", "false", "-o", str(NET)], check=True)
text = NET.read_text(encoding="utf-8")
start, end = text.find("<!--"), text.find("-->")
if start >= 0:                       # drop the header comment, which holds local file paths
    NET.write_text(text[:start] + text[end + 3:].lstrip(), encoding="utf-8")
print("Wrote", NET)
