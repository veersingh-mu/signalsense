"""Build engine/sumo/corridor.net.xml: three junctions 300 m apart, two lanes each way, driving on the left."""
import _path  # noqa: F401
import subprocess
import tempfile
from pathlib import Path

from engine import config as C
from engine.sumo_adapter import ARMS, sumo_binary
from engine.sumo_corridor import NET, edge_in, edge_out

FAR = C.STORAGE_M + 16
STEP = {"N": (0, 1), "E": (1, 0), "S": (0, -1), "W": (-1, 0)}
last = C.CORRIDOR_N - 1


def neighbour(k, arm):
    if arm == "E" and k < last:
        return f"J{k + 1}"
    if arm == "W" and k > 0:
        return f"J{k - 1}"
    return f"{arm}{k}"


nodes = [f'<node id="J{k}" x="{k * C.CORRIDOR_SPACING_M}" y="0" type="traffic_light"/>' for k in range(C.CORRIDOR_N)]
edges, links = [], []
for k in range(C.CORRIDOR_N):
    for i, arm in enumerate(ARMS):
        n = neighbour(k, arm)
        if not n.startswith("J"):
            x, y = STEP[arm]
            nodes.append(f'<node id="{n}" x="{k * C.CORRIDOR_SPACING_M + x * FAR}" y="{y * FAR}" type="priority"/>')
            edges.append(f'<edge id="{edge_out(k, i)}" from="J{k}" to="{n}" numLanes="2" speed="{C.SPEED_MPS}"/>')
        edges.append(f'<edge id="{edge_in(k, i)}" from="{n}" to="J{k}" numLanes="2" speed="{C.SPEED_MPS}"/>')
        # Lane 0 is the kerb lane: left and straight. Lane 1: straight and right.
        links += [f'<connection from="{edge_in(k, i)}" to="{edge_out(k, (i + turn) % 4)}" fromLane="{a}" toLane="{a}"/>'
                  for turn, a in ((1, 0), (2, 0), (2, 1), (3, 1))]

with tempfile.TemporaryDirectory() as tmp:
    for name, rows in {"nodes": nodes, "edges": edges, "connections": links}.items():
        Path(tmp, name).write_text(f"<{name}>{''.join(rows)}</{name}>")
    subprocess.run([sumo_binary("netconvert"), "-n", f"{tmp}/nodes", "-e", f"{tmp}/edges", "-x", f"{tmp}/connections",
                    "--lefthand", "--no-turnarounds", "--output.street-names", "false", "-o", str(NET)], check=True)
text = NET.read_text(encoding="utf-8")
start, end = text.find("<!--"), text.find("-->")
if start >= 0:                       # drop the header comment, which holds local file paths
    NET.write_text(text[:start] + text[end + 3:].lstrip(), encoding="utf-8")
print("Wrote", NET)
