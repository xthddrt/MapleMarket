"""store.py's reading of an inventory item's tooltip, on hovers over the Free Market (desk1, 2026-10-12; tests/fixtures/
inventory: each hover cut out of the screen with the same part of its reference screenshot, pasted back on a blank
screen). A whole box: the item named right. A box found cut short (something moved behind it since the reference was
taken): never named, so the hover is tried again with a fresh reference, never read as a wrong item. Needs market.db
(the traded names). Prints each check and ends with "FAILURES: n"."""
import json
import os
import sys

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import shop_reader as sr  # noqa: E402
import store  # noqa: E402

FIX = os.path.join(ROOT, "tests", "fixtures", "inventory")
checks = []


def screen(img, x, y):
    f = np.full((768, 1366, 3), 40, np.uint8)
    f[y:y + img.shape[0], x:x + img.shape[1]] = img
    return f


def read(case):
    """What store.hover_name makes of one hover (store.judge_tooltip): "cut", "no tooltip" or the item's name (None: not
    identified). A case without a reference screenshot (the Mac's): the box found by its colours."""
    frame = screen(cv2.imread(os.path.join(FIX, case["case"] + ".png")), case["x"], case["y"])
    rp = os.path.join(FIX, case["case"] + "_ref.png")
    ref = screen(cv2.imread(rp), case["x"], case["y"]) if os.path.exists(rp) else None
    got = sr.find_tooltip(frame, case["cx"], case["cy"], ref)
    if got is None:
        return "no tooltip"
    box, bx, by = got
    line = sr.tooltip_title_line(box, (case["cx"] - bx, case["cy"] - by))
    name, _, why, _ = store.judge_tooltip(frame, line, box, bx, by, case["cx"], case["cy"])
    return "cut" if "cut short" in why else name


CUT_TRUTH = {"use_03_2": "One-Handed Axe Attack Scroll: Intermediate", "use_04_0": "Overall Armor DEF Scroll: Greater",
             "use_02_2": "Pet Equip Speed Scroll: Lesser", "use_09_2": "Pet Equip Speed Scroll: Greater",
             "use_08_0": "One-Handed Axe Attack Scroll: Greater"}


for case in json.load(open(os.path.join(FIX, "index.json"), encoding="utf-8")):
    got = read(case)
    if case["want"] == "cut":
        # (cut short against the reference: named right from the box's colours, never a wrong item)
        checks.append((f"{case['case']}: cut short, then read from its colours: {CUT_TRUTH[case['case']]}", got,
                       CUT_TRUTH[case["case"]]))
    else:
        checks.append((f"{case['case']}: {case['want']}", got, case["want"]))

# the Mac draws the longest titles 1 px from the box's right edge (2026-10-18: refused on all 9 tries, every read): a
# whole box (both ways of finding it agree on its width, where a box opens) is read, its last word whole
for case in json.load(open(os.path.join(FIX, "mac_edge.json"), encoding="utf-8")):
    checks.append((f"{case['case']}: a title at the box's edge, the box whole: {case['want']}", read(case), case["want"]))
checks.append(("a title at the edge with its last word cut ('Pet Equip Speed Scroll: Le') isn't Lesser",
               store.matched_whole("Pet Equip Speed Scroll: Le", "Pet Equip Speed Scroll: Lesser"), False))
checks.append(("... read whole, it is", store.matched_whole("Pet Equip Speed Scroll: Lesser", "Pet Equip Speed Scroll: Lesser"),
               True))

# the store permit on the Cash tab: told by its icon, so a Cash tab read leaves it out (owner, 2026-10-13: Cash items are
# stock too, the permit never)
inv = (36, 39)
f = np.full((768, 1366, 3), 40, np.uint8)
x, y = store.slot_xy(inv, 4)
f[y:y + store.PERMIT_ICON.shape[0], x:x + store.PERMIT_ICON.shape[1]] = store.PERMIT_ICON
tip = cv2.imread(os.path.join(FIX, "use_00_0.png"))   # (another item's picture somewhere else on that tab)
x2, y2 = store.slot_xy(inv, 0)
f[y2:y2 + store.SLOT_SIZE, x2:x2 + store.SLOT_SIZE] = cv2.resize(tip[0:60, 0:60], (store.SLOT_SIZE, store.SLOT_SIZE))
checks.append(("the permit's slot is the permit", store.is_permit(f, inv, 4), True))
checks.append(("another item's slot isn't", store.is_permit(f, inv, 0), False))
checks.append(("an empty slot isn't", store.is_permit(f, inv, 7), False))

# the inventory kept at store.INVENTORY_HOME: dragged there by its title bar when it's elsewhere (owner, 2026-10-13),
# left alone when it's there, and used where it is if it won't move (the game faked: a drag moves it by the drag)
fake = {"at": (952, 154), "down": None, "moves": 0, "stuck": False}
real = (sr.grab, sr.move_mouse, sr.require_game_in_front, sr.gio.mouse_down, sr.gio.mouse_up, sr.client_rect,
        store.find_inventory, store.park)
sr.grab = lambda hwnd: None
sr.client_rect = lambda hwnd: (0, 0, 1366, 768)
sr.require_game_in_front = lambda: None
cursor = [0, 0]
sr.move_mouse = lambda x, y, keep_inside=True: cursor.__setitem__(slice(None), [x, y])
sr.gio.mouse_down = lambda: fake.__setitem__("down", tuple(cursor))
def up():
    if fake["down"] and not fake["stuck"]:
        fake["at"] = (fake["at"][0] + cursor[0] - fake["down"][0], fake["at"][1] + cursor[1] - fake["down"][1])
        fake["moves"] += 1
    fake["down"] = None
sr.gio.mouse_up = up
store.find_inventory = lambda frame: fake["at"]
store.park = lambda hwnd: None
checks.append(("an inventory elsewhere: dragged home", store.ensure_open(None), store.INVENTORY_HOME))
fake["moves"] = 0
checks.append(("at home: left alone", (store.ensure_open(None), fake["moves"]), (store.INVENTORY_HOME, 0)))
fake.update(at=(600, 300), stuck=True)
checks.append(("one that won't move: used where it is", store.ensure_open(None), (600, 300)))
(sr.grab, sr.move_mouse, sr.require_game_in_front, sr.gio.mouse_down, sr.gio.mouse_up, sr.client_rect,
 store.find_inventory, store.park) = real

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got!r} want {want!r}")
print("FAILURES:", bad)
