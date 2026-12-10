"""After a failed listing the opener reads the failed item's tab again and finds the rest of its listings there
(tests/store_open_live.py): by name and units, an equipment copy by its stats too, each slot once, a listing's own
slot first. By name alone two copies of one item could swap prices (a rolled Work Gloves listed at a plain copy's
price), and two stacks of one scroll both went to the first stack. Runs the opener with the game faked: no game.

    python tests/test_store_reslot.py      ends with FAILURES: n
"""
import contextlib
import io
import os
import runpy
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shop_reader as sr  # noqa: E402
import store  # noqa: E402
import store_policy  # noqa: E402
import sync_client  # noqa: E402

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "store_open_live.py")
time.sleep = lambda s: None
sr.find_game_window = lambda: 1
sr.bring_to_front = lambda hwnd: None
sr.grab = lambda hwnd: "frame"
sr.find_anchor = lambda frame: None   # (no store window up: the usual opening)
store.store_all_rows = lambda hwnd: ([], None)
store._copy_key = lambda c: (c or {}).get("k")
sync_client.get = lambda *a, **k: {"items": []}
sync_client.load_config = lambda: {}
store.partner_held_ids = lambda: set()
store_policy._buys = lambda: []
for name in ("note_plan", "record_inventory", "close_inventory", "store_box", "clear_cursor"):
    setattr(store, name, lambda *a, **k: None)
store.ensure_open = lambda hwnd: None
store.store_name = lambda: "Items"
store.store_location = lambda: None
store.open_somewhere = lambda hwnd, *a, **k: True
store.stop_now = lambda: False
store.MIN_LISTINGS = None
store.taken_out = lambda *a, **k: []
store.verify_listings = lambda *a, **k: (True, [])
store.open_store = lambda *a, **k: False
checks = []


def listing(tab, slot, name, iid, count, price, one):
    """A listing as store.plan makes it: an equipment copy's key in "ck", its "one" None (copies alike listed side by
    side since fc8de61; this test's listings still had the key in "one" then, so it passed while the stores skipped
    every equipment listing after a failure: 2026-12-10)."""
    eq = tab == "equip"
    return {"tab": tab, "slot": slot, "name": name, "item_id": iid, "count": count, "price": price, "fair": price,
            "cost_each": 0, "proceeds": price * count, "profit": 0, "kind": "equip" if eq else "scroll",
            "one": None if eq else one, "ck": (one or (None, None))[1] if eq else None, "npc": False}


def run(rows, plan):
    """The opener run with these inventory rows and this plan: [(slot, count, price)] of what went into the store."""
    put = []
    first = [True]
    store.server_tab = lambda tab: rows.get(tab, [])
    store.read_tab = lambda hwnd, tab: list(rows.get(tab, []))
    store.plan = lambda *a, **k: ([dict(e) for e in plan], [])

    def add_listing(hwnd, e):
        here = [s for s in rows[e["tab"]] if s["slot"] == e["slot"]]
        if first[0] or not here:
            first[0] = False
            store.MISS_MOVED[0] = True
            return False, f"{e['tab']} slot {e['slot']} holds 0 of it by the game server, not {e['count']}: skipped"
        store.MISS_MOVED[0] = False
        put.append((e["slot"], e["count"], e["price"]))
        rows[e["tab"]] = [s for s in rows[e["tab"]] if s["slot"] != e["slot"]]
        return True, "ok"
    store.add_listing = add_listing
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try:
            runpy.run_path(SCRIPT, run_name="__main__")
        except SystemExit:
            pass
    return put, out.getvalue()


GLOVES = 1082002
equip = [{"slot": 0, "name": "Other", "count": 1, "item_id": 1, "copy": {"k": "o"}},
         {"slot": 3, "name": "Work Gloves", "count": 1, "item_id": GLOVES, "copy": {"k": "plain"}},
         {"slot": 7, "name": "Work Gloves", "count": 1, "item_id": GLOVES, "copy": {"k": "rolled"}}]
plan = [listing("equip", 0, "Other", 1, 1, 900_000, (1, "o")),
        listing("equip", 7, "Work Gloves", GLOVES, 1, 700_000, (GLOVES, "rolled")),
        listing("equip", 3, "Work Gloves", GLOVES, 1, 100_000, (GLOVES, "plain"))]
put, said = run({"equip": [dict(r) for r in equip], "use": [], "setup": [], "etc": [], "cash": [], "deco": []}, plan)
checks.append(("after a failure, each Work Gloves copy listed from its own slot at its own price",
               sorted(p for p in put if p[0] in (3, 7)), [(3, 1, 100_000), (7, 1, 700_000)]))
checks.append(("... never the rolled copy at the plain one's price, nor the plain at the rolled one's",
               any(p in put for p in [(3, 1, 700_000), (7, 1, 100_000)]), False))

SCROLL = 2040001
use = [{"slot": 0, "name": "Bad", "count": 1, "item_id": 2},
       {"slot": 2, "name": "Scroll A", "count": 5, "item_id": SCROLL},
       {"slot": 9, "name": "Scroll A", "count": 3, "item_id": SCROLL}]
plan = [listing("use", 0, "Bad", 2, 1, 50_000, None),
        listing("use", 9, "Scroll A", SCROLL, 3, 40_000, None),
        listing("use", 2, "Scroll A", SCROLL, 5, 40_000, None)]
put, said = run({"equip": [], "use": [dict(r) for r in use], "setup": [], "etc": [], "cash": [], "deco": []}, plan)
checks.append(("two stacks of one scroll: each listed from its own slot", sorted(p for p in put if p[0] in (2, 9)),
               [(2, 5, 40_000), (9, 3, 40_000)]))
checks.append(("... none 'not found ... skipped'", "not found in the use tab any more" in said, False))

# A store window up, not opened, with the inventory closed (a runner restarted in the middle of its fill): no I can be
# pressed there, so before, every listing failed "the inventory didn't open" and the store opened with what was in it
# (Illusionists 2026-12-10 09:15: 11 of 18). Now: closed and opened again on the same spot (store.reopen_here, whose
# permit leaves the inventory open), everything planned anew, nothing counted as listed
_saved = (sr.find_anchor, store.is_own_store, store.store_opened, store.store_all_rows, store.store_location,
          store.ensure_open, store.reopen_here, getattr(store, "rows_from_server", None), sr.row_images, sr.parse_rows)
calls, inv_open = [], [False]
sr.find_anchor = lambda frame: (400, 180)
store.is_own_store = lambda frame, anchor: True
store.store_opened = lambda frame, anchor: False
store.store_all_rows = lambda hwnd: ([{"item_name": "Old", "quantity": 1, "price": 5}] * 11, (400, 180))
store.rows_from_server = lambda rows: None
sr.row_images, sr.parse_rows = (lambda *a: []), (lambda *a: [])
store.store_location = lambda: (29, 5)
store.ensure_open = lambda hwnd: (10, 10) if inv_open[0] else None
store.reopen_here = lambda hwnd: calls.append("reopen") or inv_open.__setitem__(0, True) or True
planned_with = []
try:
    _rows = {"equip": [], "use": [{"slot": 4, "name": "Scroll A", "count": 1, "item_id": SCROLL}], "setup": [], "etc": [],
             "cash": [], "deco": []}
    _plan = [listing("use", 4, "Scroll A", SCROLL, 1, 40_000, None)]
    store.server_tab = lambda tab: _rows.get(tab, [])
    store.read_tab = lambda hwnd, tab: list(_rows.get(tab, []))
    store.plan = lambda inv, feed, buys, listed=(), **k: planned_with.append(list(listed)) or ([dict(e) for e in _plan], [])
    put2 = []
    store.add_listing = lambda hwnd, e: put2.append(e["name"]) or (True, "ok")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try:
            _got = runpy.run_path(SCRIPT, run_name="__main__")
        except SystemExit as e:
            _got = {"exit": str(e)}
finally:
    (sr.find_anchor, store.is_own_store, store.store_opened, store.store_all_rows, store.store_location,
     store.ensure_open, store.reopen_here, store.rows_from_server, sr.row_images, sr.parse_rows) = _saved
checks.append(("a store window up with the inventory closed: closed and opened again here, planned with nothing listed, "
               "and filled",
               (calls, planned_with, "the inventory is closed under the store window" in out.getvalue(), put2),
               (["reopen"], [[]], True, ["Scroll A"])))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got!r} want {want!r}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
