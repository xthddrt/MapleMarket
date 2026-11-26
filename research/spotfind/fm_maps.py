"""The Free Market rooms as the game's own map file has them: each room's floors (where a character can stand), its
portals and the map's left and right limits, for room_space.py.

    python research/spotfind/fm_maps.py [Map0_000.wz] > research/spotfind/results/fm_maps.json

Read only, from the installed game (Data/Map/Map/Map0/Map0_000.wz: 080002001.img .. 080002020.img). A floor: the flat
footholds at one height that touch, joined. A portal: every one but the spawn points (type 0: nothing keeps away from
those), the arrows' landing spots too. The door: the portal "out00", where a visitor arrives, and its floor.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
from wz_reader import WzFile  # noqa: E402

WZ = "~/.wine-nexon/drive_c/Nexon/Library/maplestorycw/appdata/Data/Map/Map/Map0/Map0_000.wz"


def room(tree):
    flat = sorted((s["y1"], min(s["x1"], s["x2"]), max(s["x1"], s["x2"])) for layer in (tree.get("foothold") or {}).values()
                  for group in layer.values() for s in group.values() if s["y1"] == s["y2"])
    floors = []
    for y, a, b in flat:
        if floors and floors[-1][0] == y and a <= floors[-1][2] + 1:
            floors[-1][2] = max(floors[-1][2], b)
        else:
            floors.append([y, a, b])
    door = next(p for p in tree["portal"].values() if p.get("pn") == "out00")   # (where a visitor comes in, and leaves)
    return {"floors": floors, "portals": sorted([p["x"], p["y"]] for p in (tree.get("portal") or {}).values() if p.get("pt")),
            "limits": [tree["info"]["VRLeft"], tree["info"]["VRRight"]],
            "door": [door["x"], min((f[0] for f in floors), key=lambda y: abs(y - door["y"]))]}


if __name__ == "__main__":
    wz = WzFile(os.path.expanduser(sys.argv[1] if len(sys.argv) > 1 else WZ))
    out = {}
    for n in range(1, 31):
        name = f"0800020{n:02d}.img"
        if name in wz.images:
            tree = wz.read_image(name)
            out[str(n)] = room(tree.get(name, tree))
    print(json.dumps(out, separators=(",", ":")))
