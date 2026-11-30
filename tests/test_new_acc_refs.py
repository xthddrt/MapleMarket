"""new-acc-to-fm without the owner's recordings (owner, 2026-11-29: "can you see if new-to-fm code can run without the
recordings?"): export_refs.py keeps the screens and the route in data/ref; create_character, setup_character and
replay_route read them there with no captures/level15; a step list newer than what was kept goes back to the recording
(or stops when there is none); maple_island's State follows packet_proxy's recording (JSON with spaces). Made-up
recordings in a temp folder: no game, no display."""
import datetime
import json
import os
import sys
import tempfile

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "new-acc-to-fm"))
sys.path.insert(0, ROOT)
import create_character as cc   # noqa: E402
import export_refs as ex        # noqa: E402
import maple_island as mi       # noqa: E402
import replay_route as rr       # noqa: E402
import setup_character as sc    # noqa: E402

checks = []
tmp = tempfile.mkdtemp()
day = datetime.datetime(2026, 11, 27)


def recording(name, start_hms, n_frames, moves=()):
    """A folder like captures/level15/<name>: markers.jsonl (its start), screen.mkv (frame i: grey level i % 250 with
    i written in), input.jsonl (mouse moves)."""
    d = os.path.join(tmp, "captures", "level15", name)
    os.makedirs(d)
    h, m, s = start_hms
    t0 = day.replace(hour=h, minute=m, second=s).timestamp()
    with open(os.path.join(d, "markers.jsonl"), "w") as f:
        f.write(json.dumps({"t": int(t0 * 1e9)}) + "\n")
    w = cv2.VideoWriter(os.path.join(d, "screen.mkv"), cv2.VideoWriter_fourcc(*"FFV1"), 15, (160, 120))
    for i in range(n_frames):
        f = np.full((120, 160, 3), i % 250, np.uint8)
        cv2.putText(f, str(i), (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
        w.write(f)
    w.release()
    with open(os.path.join(d, "input.jsonl"), "w") as f:
        for t, x, y in moves:
            f.write(json.dumps({"kind": "move", "t": int((t0 + t) * 1e9), "x": x, "y": y}) + "\n")
    return d


saved = os.path.join(tmp, "new-acc-to-fm", "data", "ref")
cc.REF_DIR, cc.REF_SAVED, cc.ROOT = recording("seg1b-x", (13, 40, 0), 420), os.path.join(saved, "create"), tmp
sc.REF_DIR, sc.REF_SAVED = recording("seg2a-setup-x", (13, 50, 30), 800, [(1, 474, 460), (20, 958, 257)]), \
    os.path.join(saved, "setup")
ROUTE = [(0, [(0.4, 0.5, "right"), (1.2, 0.1, "shift")], [(0.5, -100, 200), (1.0, -23, 200)], (-189, 200)),
         (10, [(0.2, 1.0, "left")], [], None)]
rr.ROOT, rr.ROUTE_SAVED = tmp, os.path.join(saved, "route.json")
os.makedirs(os.path.join(tmp, "captures", "level15", "seg2c-route-x"))
rr.read_route = lambda rec: ROUTE   # (the route's own reading, from packets, is test_replay_route's)
ex.HERE = os.path.join(tmp, "new-acc-to-fm")
ex.main()

want_create = cc.refs(recording=True)
cc.REF_DIR = None   # (no recording from here on)
got = cc.refs()
checks.append(("create: every screen read back from data/ref, the same pixels as the recording's frame",
               sorted(k for k in got if np.array_equal(got[k], want_create[k])), sorted(cc.REF_AT)))
want_setup = sc.ref_frames(recording=True)
sc.REF_DIR = None
got = sc.ref_frames()
checks.append(("setup: every step's frame and the owner's cursor read back from data/ref",
               [i for i in got if np.array_equal(got[i][0], want_setup[i][0]) and got[i][1] == want_setup[i][1]],
               list(range(len(sc.STEPS)))))
checks.append(("... the cursor before 'Select a character' is the owner's last move before it",
               got[1][1], (958, 257)))
checks.append(("route: data/ref/route.json as read_route gave it (tuples)", rr.saved_route(), ROUTE))

# a step added after the export: back to the recording, and with none, a stop that says how to make them
steps = list(sc.STEPS)
sc.STEPS.append(("a new step", (1, 1), "13:51:30.00", 5, False))
try:
    sc.ref_frames()
    stopped = None
except SystemExit as e:
    stopped = str(e)
sc.STEPS[:] = steps
checks.append(("setup: a step not in data/ref, no recording: stops and names export_refs.py",
               bool(stopped and "export_refs.py" in stopped), True))
cc.REF_AT["new screen"] = "13:40:30.0"
try:
    cc.refs()
    stopped = None
except SystemExit as e:
    stopped = str(e)
del cc.REF_AT["new screen"]
checks.append(("create: REF_AT changed since the export, no recording: stops", bool(stopped), True))

# maple_island's State on packet_proxy's recording (spaces in its JSON), found in the packet folder
pk = os.path.join(tmp, "packets")
os.makedirs(pk)
with open(os.path.join(pk, "proxy-20261129-215401.jsonl"), "w") as f:
    f.write(json.dumps({"kind": "build", "conn": 1}) + "\n")
    f.write(json.dumps({"kind": "message", "direction": "client_to_server", "conn": 4, "time_ns": 1, "opcode": "0x199",
                        "body_hex": "0102"}) + "\n")
saved_setting = mi.ps._setting
mi.ps._setting = lambda key, default: pk if key == "packet_capture_dir" else default
home = os.environ["HOME"]
os.environ["HOME"] = tmp   # (no ~/client-server)
try:
    st = mi.State(":6").poll()
finally:
    os.environ["HOME"] = home
    mi.ps._setting = saved_setting
checks.append(("maple_island State: the packet folder's proxy file, and its message with spaces read (our own C 0x199)",
               (os.path.basename(st.path), [op for _, op, _ in st.mine]), ("proxy-20261129-215401.jsonl", [0x199])))

bad = 0
for name, got, want in checks:
    bad += got != want
    print("ok  " if got == want else "FAIL", name, "" if got == want else f"| got {got} want {want}")
print("FAILURES:", bad)
