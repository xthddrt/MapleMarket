"""storage.py offline (owner, 2026-12-10: "i put items into the storage and took it out ... so in the future you can do
this"): the cells, the boxes' words, and the owner's own trip on :8 (2026-12-09 20:31-20:32) replayed: the cells the
owner double-clicked give the items the game server moved. No game. Prints each check and ends with "FAILURES: n"."""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import storage  # noqa: E402

checks = []
storage.LEDGER = os.path.join(tempfile.mkdtemp(prefix="mm_storage_"), "storage.json")
storage.STEPS_LOG = storage.LEDGER + "l"

# cells: the owner's clicks (display coordinates, the game window's client area at (4, 30))
win = lambda x, y: (x - 4, y - 30)   # noqa: E731
near = lambda a, b: abs(a[0] - b[0]) <= 14 and abs(a[1] - b[1]) <= 14   # noqa: E731  (inside the 32 px cell)
checks.append(("the inventory's first cell: the owner's 22 double-clicks", near(storage.cell(storage.HELD_CELL0, 0),
                                                                                 win(714, 379)), True))
checks.append(("stored cells 15, 17, 12, 8: the owner's take-out clicks",
               [near(storage.cell(storage.STORED_CELL0, i), win(*xy)) for i, xy in
                ((15, (510, 478)), (17, (575, 471)), (12, (565, 445)), (8, (614, 412)))], [True] * 4))
checks.append(("past the 30 cells in view: none", (storage.cell(storage.STORED_CELL0, 30), storage.cell(storage.HELD_CELL0, -1)),
               (None, None)))
checks.append(("a tab's items drawn in slot order, no gaps", storage.held_index({1: 0, 5: 0, 9: 0, 29: 0}, 9), 2))

# the boxes, as OCR read them on the owner's screenshots
checks.append(("box words", [storage.box_kind(t) for t in (
    "How many will you store? OK CANCEL",
    "It costs 100 mesos to store the item(s). Are you sure you want to store the items(s)? OK CANCEL",
    "Are you sure you want to recover the item(s) from storage? OK CANCEL",
    "Equip Use Set-up")], ["count", "fee", "recover", None]))
checks.append(("tooltip names: OCR's slips allowed, another scroll not",
               (storage.same_name("Earring LUK Scroll: Greater", "Earring LUK Scroll: Greater"),
                storage.same_name("Earring LUK Scroll:Greater", "Earring LUK Scroll: Greater"),
                storage.same_name("Earring INT Scroll: Greater", "Earring LUK Scroll: Lesser")), (True, True, False)))
checks.append(("units held of an item in a tab (stacks summed)",
               storage.held_units({"use": {1: [2040804, 2], 7: [2040804, 3], 9: [2040805, 1]}}, "use", 2040804), 5))

# the owner's trip replayed: 22 stored in slot order (the first cell each time), then 5 taken by cell
deposits = ["Hat Accuracy Scroll: Lesser", "Cape INT Scroll: Lesser", "Earring STR Scroll: Intermediate",
            "Earring DEX Scroll: Lesser", "One-Handed Axe Attack Scroll: Intermediate", "Shoes Speed Scroll: Chaos",
            "Bottomwear DEF Scroll: Intermediate", "Overall Armor DEF Scroll: Intermediate",
            "Wand Magic Attack Scroll: Greater", "Overall Armor STR Scroll: Lesser",
            "One-Handed Sword Attack Scroll: Chaos", "Wand Magic Attack Scroll: Lesser",
            "Two-handed Sword Attack Scroll: Greater", "Pet Equip Speed Scroll: Greater", "Shield DEF Scroll: Lesser",
            "Earring LUK Scroll: Greater", "Shield Accuracy Scroll: Intermediate", "Earring STR Scroll: Lesser",
            "Earring INT Scroll: Greater", "Cape Magic Def. Scroll: Intermediate", "Gloves Attack Scroll: Lesser",
            "Pet Equip Jump Scroll: Intermediate"]
items = [{"item_id": 1000 + k, "name": n, "units": 1, "tab": "use"} for k, n in enumerate(deposits)]
took = []
for c in (15, 17, 12, 12, 8):
    took.append(items.pop(c)["name"])
checks.append(("the cells the owner took out are the items the game server gave back", took,
               ["Earring LUK Scroll: Greater", "Earring INT Scroll: Greater", "Two-handed Sword Attack Scroll: Greater",
                "Pet Equip Speed Scroll: Greater", "Wand Magic Attack Scroll: Greater"]))
storage._save(items)
checks.append(("the ledger kept in order; an item's first stored cell", (len(storage.stored()),
               storage.stored_index(storage.stored(), 1000 + 17), storage.stored_index(storage.stored(), 1000 + 15)),
               (17, 13, None)))

# the pace (owner, 2026-12-10: "use humanized speed ... top 90 percentile fast not unhuman fast"): every step in RUSH
sr = storage.sr
seen = []
with storage.pace():
    seen.append((sr.RUSH, sr.rush()))
checks.append(("pace(): the fastest people's timings inside, the process's own after", (seen, sr.RUSH), ([(True, True)], False)))
checks.append(("every step taken at that pace", [hasattr(f, "__wrapped__") for f in
                                                 (storage.open_window, storage.close_window, storage.put, storage.take)],
               [True] * 4))

storage._TAB[0] = None
checks.append(("the tab clicked only when another is wanted (it stays open between items)",
               [storage.switch_tab(t) for t in ("use", "use", "use", "etc", "etc", "use")],
               [True, False, False, True, False, True]))

fails = 0
for what, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok  " if ok else "FAIL"), what, "" if ok else f": got {got!r}, want {want!r}")
print(f"FAILURES: {fails}")
sys.exit(1 if fails else 0)
