"""Every buy trigger recorded, and an offer that moved found again (owner, 2026-10-17: "fully record each buy trigger and
screenshot and log every action we do with a corresponding screenshot ... missing actionable trigger buys is completely
unacceptable"): buyer.Trace writes captures/<date>/triggers/<time>_<kind>_<item>/ (trigger.json, actions.jsonl, the
screenshots); _buy_row_rush, when the row no longer shows the offer read, looks for it on the other rows shown and
buys it there (2026-10-17 AMWF's Wand MA 44,444 and Overall STR 10,000 were refused as 'row isn't the offer read');
with no row showing it, it refuses and records what every row read. Offline: the game stubbed.

    python tests/test_trigger_trace.py      ends with FAILURES: n
"""
import json
import os
import shutil
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np  # noqa: E402
import buyer  # noqa: E402
import room_crawler as rc  # noqa: E402
import shop_reader as sr  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


tmp = tempfile.mkdtemp()
saved = {n: getattr(sr, n) for n in ("grab", "find_anchor", "row_images", "row_is_sold", "click", "exact_lines",
                                      "CAPTURE_DIR")}
saved_rc = {"popup_ok_button": rc.popup_ok_button}
saved_b = {n: getattr(buyer, n) for n in ("row_matches", "POPUP_WAIT_S")}
sr.CAPTURE_DIR = tmp
sr.grab = lambda hwnd: np.zeros((20, 20, 3), np.uint8)
sr.find_anchor = lambda f: (100, 100)
sr.row_is_sold = lambda row: False
sr.exact_lines = lambda row: (row, "1 for 44,444 mesos")
rc.popup_ok_button = lambda f: None   # (no confirmation box: the try ends after the click)
buyer.POPUP_WAIT_S = 0.05
buyer.row_matches = lambda row, it: row == it["item_name"]
clicks = []
sr.click = lambda hwnd, x, y, **k: clicks.append(y)
WAND = {"item_name": "Wand Magic Attack Scroll: Greater", "price": 44444, "bundle_size": 1}


def run(rows, row):
    clicks.clear()
    sr.row_images = lambda f, a: list(rows)
    t = buyer.Trace("trigger", {"name": WAND["item_name"], "price_each": 44444})
    buyer._TRACE[0] = t
    try:
        out = buyer._buy_row_rush(None, (100, 100), row, 1, 44444, 0, expect=WAND, frames=[])
    finally:
        buyer._TRACE[0] = None
    buyer._end_trace(t, out)
    time.sleep(0.2)   # (the pictures are written in the background)
    steps = [json.loads(line) for line in open(os.path.join(t.dir, "actions.jsonl"), encoding="utf-8")]
    return out, list(clicks), steps, t


# 1. the list moved: the offer read on row 5 is on row 3 now -> bought there
rows = ["Lionheart", "Mokbi", "Cape LUK", WAND["item_name"], "Dankke", "Old Raggedy Cape"]
out, cl, steps, t = run(rows, 5)
row3_y = 100 + sr.ROW_TOP + 3 * sr.ROW_H + sr.ROW_H // 2
check("moved offer: clicked the row that shows it (row 3)", cl, [row3_y])
check("moved offer: the try went on to the boxes", out, "no confirmation box")
moved = [s for s in steps if "found on another row" in s["step"]]
check("moved offer: recorded, with every row's reading", bool(moved) and moved[0]["found_rows"] == [3]
      and len(moved[0]["reads"]) == 6, True)
check("trigger.json written", os.path.exists(os.path.join(t.dir, "trigger.json")), True)
check("every step with a picture has its png", all(os.path.exists(os.path.join(t.dir, s["png"])) for s in steps
                                                     if s["png"]), True)
check("the outcome is the last step", steps[-1]["step"].startswith("OUTCOME: no confirmation box"), True)

# 2. no row shows it -> refused, nothing clicked, every row's reading recorded
rows = ["Lionheart", "Mokbi", "Cape LUK", "Sap", "Dankke", "Old Raggedy Cape"]
out, cl, steps, t = run(rows, 5)
check("gone: refused", out, "row isn't the offer read (changed, or not readable now): not clicked")
check("gone: nothing clicked", cl, [])
ref = [s for s in steps if s["step"].startswith("row isn't the offer read: refused")]
check("gone: the refusal recorded with the reads and a picture", bool(ref) and len(ref[0]["reads"]) == 6
      and ref[0]["png"] is not None and ref[0]["expect"]["price"] == 44444, True)

# 3. the row still shows it -> clicked on it, no search
rows = ["Lionheart", "Mokbi", "Cape LUK", "Sap", "Dankke", WAND["item_name"]]
out, cl, steps, t = run(rows, 5)
check("unchanged: clicked its own row", cl, [100 + sr.ROW_TOP + 5 * sr.ROW_H + sr.ROW_H // 2])
check("unchanged: 'row checked' recorded, no search", any(s["step"] == "row checked: the offer, not sold" for s in steps)
      and not any("another row" in s["step"] for s in steps), True)

# 4. a record can't be made: the buy still runs
buyer._TRACE[0] = None
sr.row_images = lambda f, a: ["x"] * 5 + [WAND["item_name"]]
clicks.clear()
check("no record: the buy still runs", buyer._buy_row_rush(None, (100, 100), 5, 1, 44444, 0, expect=WAND, frames=[]),
      "no confirmation box")

for n, v in saved.items():
    setattr(sr, n, v)
for n, v in saved_rc.items():
    setattr(rc, n, v)
for n, v in saved_b.items():
    setattr(buyer, n, v)
shutil.rmtree(tmp, ignore_errors=True)
bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
