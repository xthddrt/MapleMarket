"""The portal-spot learning paused (owner, 2026-11-30: "is the tallies good enough now we can just pause them"):
record_portal writes nothing unless LEARN_PORTALS (MM_LEARN_PORTALS=1), and portal_dots reads the spots exactly as
before. On a copy of this platform's spots file, no game. Ends with "FAILURES: n"."""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.pop("MM_LEARN_PORTALS", None)
import room_mover as rm  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(f"{'ok  ' if ok else 'FAIL'} {name}{': ' + str(detail) if detail and not ok else ''}")
    if not ok:
        failures.append(name)


real = rm.PORTAL_DOTS
tmp = tempfile.mkdtemp()
copy = os.path.join(tmp, os.path.basename(real))
shutil.copy(real, copy)
rm.PORTAL_DOTS = copy
try:
    check("learning is off by default", rm.LEARN_PORTALS is False, rm.LEARN_PORTALS)

    before_bytes, before_mtime = open(copy, "rb").read(), os.stat(copy).st_mtime_ns
    order = {k: rm.portal_dots(k) for k in (1, 3, 15, 20, "up0", "down1")}
    best_dot = order[1][0]
    for entered in (True, False, False, False):   # (a hit and misses: none of them counted)
        rm.record_portal(1, best_dot, entered)
    rm.record_portal("down1", 122.0, False)
    rm.record_portal(7, 999.0, True)                # (a spot never seen: not added either)
    check("paused: the spots file is byte for byte the same", open(copy, "rb").read() == before_bytes)
    check("paused: the spots file wasn't even rewritten", os.stat(copy).st_mtime_ns == before_mtime)
    check("paused: no temp file left", sorted(os.listdir(tmp)) == [os.path.basename(copy)], os.listdir(tmp))
    check("paused: the spots read the same after", {k: rm.portal_dots(k) for k in order} == order,
          {k: rm.portal_dots(k) for k in order})

    # (the spots read as before: the best-scoring spot first, then the map data's, then a step either side)
    data = json.load(open(copy))
    best1 = max(((a - 3 * b, -float(x), float(x)) for x, (a, b) in data["1"].items() if a > 0))[2]
    check("room 1's best learned spot first", order[1][0] == best1, (order[1], best1))
    check("room 1: best, map data and a step either side all offered", {best1 + 1.0, best1 - 1.0} <= set(order[1]),
          order[1])

    rm.LEARN_PORTALS = True
    try:
        n0 = data["1"][f"{best_dot:.1f}"]
        rm.record_portal(1, best_dot, True)
        rm.record_portal(1, best_dot, False)
        n1 = json.load(open(copy))["1"][f"{best_dot:.1f}"]
        check("turned back on: a hit and a miss counted", n1 == [n0[0] + 1, n0[1] + 1], (n0, n1))
    finally:
        rm.LEARN_PORTALS = False

    env = dict(os.environ, MM_LEARN_PORTALS="1")
    on = subprocess.run([sys.executable, "-c", "import room_mover as rm; print(rm.LEARN_PORTALS)"], cwd=ROOT,
                        env=env, capture_output=True, text=True)
    check("MM_LEARN_PORTALS=1 turns it on", on.stdout.strip().endswith("True"), (on.stdout[-200:], on.stderr[-300:]))
finally:
    rm.PORTAL_DOTS = real
    shutil.rmtree(tmp, ignore_errors=True)

print(f"FAILURES: {len(failures)}")
sys.exit(1 if failures else 0)
