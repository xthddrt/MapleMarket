"""The Fair and Variants tabs' "Equip slot" column (owner, 2026-12-22: "add another column which is the equipment slot the
item is for. so say weapon, or cape, or nx ... and if its none, just have -"): review/chart.js's slotOf names every
equipment type as build_game_items does, every weapon type is "Weapon", and both pages have the column. Offline."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import build_game_items as B  # noqa: E402

checks = []
read = lambda name: open(os.path.join(ROOT, "review", name), encoding="utf-8").read()  # noqa: E731
js = read("chart.js")

slots = {int(k): v for k, v in re.findall(r'(\d+): "([^"]+)"', re.search(r"const EQUIP_SLOTS = \{(.*?)\};", js, re.S).group(1))}
checks.append(("the slots are the game's own names (build_game_items.EQUIP_TYPES)", slots, B.EQUIP_TYPES))

lo, hi, nx = map(int, re.search(r"const slotOf = .*?k >= (\d+) && k < (\d+)\) \|\| k === (\d+) \? \"Weapon\"", js).groups())
weapon = lambda k: lo <= k < hi or k == nx  # noqa: E731
checks.append(("every weapon type is a Weapon, the NX ones (170) too", [k for k in [*B.WEAPON_TYPES, 170] if not weapon(k)], []))
checks.append(("no other equipment is a Weapon", [k for k in B.EQUIP_TYPES if weapon(k)], []))

for page, fill in (("fair.html", "withSlots(d.items)"), ("variants.html", "addStats(r); addSlot(r); addText(r);")):
    src = read(page)
    checks.append((f"{page}: one Equip slot column, a dash without a slot",
                   src.count('["slot", "Equip slot", r => r.slot ? esc(r.slot) : "–", "", 1]'), 1))
    checks.append((f"{page}: the rows get their slot", fill in src, True))
checks.append(("fair.html: the slot is filled in at the first load and at a reload", read("fair.html").count("S.items = withSlots(d.items)"), 2))

bad = [(n, got, want) for n, got, want in checks if got != want]
for n, got, want in bad:
    print(f"FAIL {n}: got {got!r}, want {want!r}")
print(f"{len(checks)} checks, FAILURES: {len(bad)}")
sys.exit(1 if bad else 0)
