"""config.local.json's "store_scrolls_equip_first" (owner, 2026-12-05, both buyer/sellers in shop sell only mode: "make
them sell scrolls and equipments only if that can fill out the shop"): store.plan gives the slots to the stat scrolls and
the equipment first (stars and bullets with it), NX, the Etc items and the rest only the slots they leave; without the
key, the most mesos back whatever the kind, as before. Made-up stock, feed and buy log. Ends with "FAILURES: n"."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import store  # noqa: E402

store._live_factors = lambda: None
store.STORE_LOCATION = os.path.join(tempfile.mkdtemp(), "store_location.json")   # (not this PC's store's location)
store.nx_waiting = lambda now=None: None   # (no NX wait: this PC's logs/nx_list_wait.json not read)
SCROLL, SCROLL2, HAT, ETC, STAR, NX_BIG = 2040001, 2040005, 1002000, 4000048, 2070006, 1702000
NAMES = {"Scroll A": SCROLL, "Scroll B": SCROLL2, "Mushmom Spore": ETC, "Subi Throwing-Stars": STAR}
store.traded_names = lambda: NAMES
store.equip_fair = lambda item_id, copy, *_: {"hat": 50_000.0}.get((copy or {}).get("is"))
NX_CHEAP = 1702001
inventory = {
    "use": [{"slot": 0, "name": "Scroll A", "count": 1, "why": "ok"},                      # ~20k back
            {"slot": 1, "name": "Scroll B", "count": 1, "why": "ok"},                      # ~10k back
            {"slot": 2, "name": "Subi Throwing-Stars", "count": 1, "item_id": STAR, "why": "ok"}],   # ~30k back
    "equip": [{"slot": 0, "name": "Red Hat", "count": 1, "item_id": HAT, "why": "ok", "copy": {"is": "hat"}}],   # ~47k
    "etc": [{"slot": 0, "name": "Mushmom Spore", "count": 1, "why": "ok"}],               # ~390k back
    "cash": [{"slot": 0, "name": "Big NX", "count": 1, "item_id": NX_BIG, "why": "ok"}]}  # ~290k back
fair_cheap_nx = {"slot": 1, "name": "Cheap NX", "count": 1, "item_id": NX_CHEAP, "why": "ok"}
fair = {SCROLL: 21_000, SCROLL2: 10_500, STAR: 31_000, HAT: 5, ETC: 400_000, NX_BIG: 300_000}
feed = {i: {"item_id": i, "fair": f} for i, f in fair.items()}
buys = []
cfg = {}
store._local_cfg = lambda: cfg
checks = []

store.SLOTS = 4
chosen, notes = store.plan(inventory, feed, buys)
checks.append(("without the setting too (owner, 2026-12-06: \"in general that is the item listing priority\"): the scrolls, the hat, the stars",
               sorted(e["name"] for e in chosen), sorted(["Scroll A", "Scroll B", "Red Hat", "Subi Throwing-Stars"])))
cfg["store_scrolls_equip_first"] = True
chosen, notes = store.plan(inventory, feed, buys)
checks.append(("on, 4 slots: the scrolls, the hat and the stars fill it; the Spore and the NX left out",
               sorted(e["name"] for e in chosen), sorted(["Scroll A", "Scroll B", "Red Hat", "Subi Throwing-Stars"])))
checks.append(("... each left out says why", sorted(n for n in notes if "the cheapest first" in n),
               ["Big NX: not in the 4 slots (by kind: equipment and stars, scrolls, Etc, NX; the cheapest first)",
                "Mushmom Spore: not in the 4 slots (by kind: equipment and stars, scrolls, Etc, NX; the cheapest first)"]))
store.SLOTS = 5
chosen, _ = store.plan(inventory, feed, buys)
checks.append(("on, 5 slots: the 4 can't fill it, so the slot left goes to the most mesos back of the rest (the Spore)",
               sorted(e["name"] for e in chosen),
               sorted(["Scroll A", "Scroll B", "Red Hat", "Subi Throwing-Stars", "Mushmom Spore"])))
feed[ETC] = {"item_id": ETC, "fair": 100_000}   # (the Spore now brings back less than the NX)
chosen, _ = store.plan(inventory, feed, buys)
checks.append(("on, 5 slots, the Spore under the NX: the Etc item still before the NX (owner, 2026-12-06: \"then etc and only then nx\")",
               sorted(e["name"] for e in chosen),
               sorted(["Scroll A", "Scroll B", "Red Hat", "Subi Throwing-Stars", "Mushmom Spore"])))
feed[ETC] = {"item_id": ETC, "fair": fair[ETC]}
store.SLOTS = 3
chosen, _ = store.plan(inventory, feed, buys)
checks.append(("on, 3 slots: equipment and stars first, then the scrolls (owner, 2026-12-09 22:20: \"its now always "
               "equipment first\"; the fullest tab first gone): the hat, the stars and the cheaper scroll",
               sorted(e["name"] for e in chosen), sorted(["Red Hat", "Subi Throwing-Stars", "Scroll B"])))
checks.append(("scroll_or_gear: a stat scroll, a piece, a star set yes; an Etc item, an NX piece no",
               [store.scroll_or_gear({"kind": k, "item_id": i}) for k, i in
                (("scroll", SCROLL), ("equip", HAT), ("NX", STAR), ("scroll", ETC), ("NX", NX_BIG))],
               [True, True, True, False, False]))

checks.append(("... and anything in the Use or Equip tab (owner, 2026-12-06: \"equips and use tab\"): a Black Sack in the Use tab yes, "
               "the same id in the Etc tab no", [store.scroll_or_gear({"kind": "scroll", "item_id": 2100010, "tab": t}) for t in ("use", "etc")],
               [True, False]))

inventory["cash"].append(fair_cheap_nx)
feed[NX_CHEAP] = {"item_id": NX_CHEAP, "fair": 80_000}
store.SLOTS = 6
chosen, _ = store.plan(inventory, feed, buys)
checks.append(("NX: the cheapest by fair takes the one slot left (owner, 2026-12-06: \"choosing the cheapest items in terms of fair\")",
               [e["name"] for e in chosen if e["tab"] == "cash"], ["Cheap NX"]))
store.SLOTS = 7
chosen, _ = store.plan(inventory, feed, buys)
checks.append(("... and the store still shows the dearest NX first", [e["name"] for e in chosen if e["tab"] == "cash"],
               ["Big NX", "Cheap NX"]))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {got!r}, want {want!r}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
