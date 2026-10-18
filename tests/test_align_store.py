"""A handover's spot to the pixel (owner, 2026-10-17: "the position you moved to was slightly right by a few pixels
which is too close to the shop next to you. You should have move to the exact location as the original shop owner"):
store.align_under_store matches our sign point to the old store's sign point with short taps. On the real screenshot
of swap 65 it reads AMWF 11 px right of Thrifty's store; on a simulated walk (taps that overshoot a little) it ends
within ALIGN_TOL_PX; no store sign near: not lined up. Offline.

    python tests/test_align_store.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2  # noqa: E402
import room_crawler as rc  # noqa: E402
import room_mover as rm  # noqa: E402
import shop_reader as sr  # noqa: E402
import store  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
shot = os.path.join(ROOT, "captures", "inventory_misses", "185419_slot03_try8.png")
if os.path.exists(shot):   # (desk2's capture of swap 65, AMWF under Thrifty's store; skipped elsewhere)
    f = cv2.imread(shot)
    me = store.name_tag(f)
    ox, oy = me[0] + store.SIGN_FROM_TAG[0], me[1] + store.SIGN_FROM_TAG[1]
    near = [(x - ox, y - oy) for x, y in rc.find_shops(f) if abs(y - oy) <= store.ALIGN_MAX_DY
            and abs(x - ox) <= store.ALIGN_MAX_DX]
    check("swap 65's screenshot: Thrifty's store 11 px left of where AMWF stood", min(near, key=lambda d: abs(d[0]))[0],
          -11)

saved = (sr.grab, store.name_tag, rc.find_shops, sr.hold_key, store.time.sleep)
state = {"off": 0.0, "taps": 0}   # our position minus the old owner's (screen px)


def run(start, momentum=3.0, signs=True):
    state.update(off=float(start), taps=0)
    sr.grab = lambda hwnd: None
    store.name_tag = lambda frame: (700, 500)

    def shops(frame):
        ox, oy = 700 + store.SIGN_FROM_TAG[0], 500 + store.SIGN_FROM_TAG[1]
        out = [(ox + 130, oy - 5)]   # a neighbour, too far aside to be taken
        if signs:
            out.append((round(ox - state["off"]), oy - 5))
        return out
    rc.find_shops = shops

    def hold(key, dur):
        state["taps"] += 1
        step = dur * rm.WALK_SPEED + momentum   # (a tap goes a little past what its length says)
        state["off"] += step if key == "right" else -step
    sr.hold_key = hold
    store.time.sleep = lambda s: None
    return store.align_under_store(None, lambda m: None)


ok, dx = run(11)
check("11 px right: lined up within the tolerance", (ok, abs(dx) <= store.ALIGN_TOL_PX), (True, True))
ok, dx = run(-37)
check("37 px left: lined up within the tolerance", (ok, abs(dx) <= store.ALIGN_TOL_PX), (True, True))
ok, dx = run(1)
check("already within it: no tap", (ok, state["taps"]), (True, 0))
ok, dx = run(11, signs=False)
check("no store sign near: not lined up, nothing pressed", (ok, dx, state["taps"]), (False, None, 0))
(sr.grab, store.name_tag, rc.find_shops, sr.hold_key, store.time.sleep) = saved

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
