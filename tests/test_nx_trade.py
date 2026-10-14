"""nx_trade: an NX item's tooltip read once for "Untradable after transaction" (owner, 2026-10-13), on real tooltips seen
live (tests/fixtures/nx: Safety Charm and Founder's Mystery Fashion Crate in a shop, the crate's over the chat; Hearts
Tights and Red Trainer Jacket from our inventory, traded between our accounts since). Ends with "FAILURES: n"."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import nx_trade as N
import shop_reader as sr
import buyer

F = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "nx")
N.FILE = os.path.join(tempfile.mkdtemp(), "nx_trade.json")   # (not this PC's record)
N._data.clear()
checks = []
for f, want in (("safety_charm_untradable.png", True), ("founders_crate_untradable.png", True),
                ("hearts_tights_tradable.png", False), ("red_trainer_jacket_tradable.png", False)):
    box = cv2.imread(os.path.join(F, f))
    checks.append((f"{f}: tag line {N.tag_line(box)!r}", N.says_untradable(N.tag_line(box)), want))
checks.append(("the text check: OCR slips still count", [N.says_untradable(t) for t in
               ("Untradable after transaction", "Untradable atter transactione", "Untradeable", "One-of-a-kind Item", None)],
               [True, True, True, False, False]))
checks.append(("not read yet: unknown", N.status(5130000), None))
checks.append(("...and the buyer doesn't buy it (fail closed)", buyer.nx_blocked(5130000), True))
checks.append(("...and the scan will hover it", sr.nx_unknown({"item_name": "Safety Charm"}), True))
N.learn([5130000], "Safety Charm", cv2.imread(os.path.join(F, "safety_charm_untradable.png")), "test")
N.learn([1067081], "Hearts Tights", cv2.imread(os.path.join(F, "hearts_tights_tradable.png")), "test")
checks.append(("read once: Safety Charm untradable, never bought; not hovered again",
               (N.status(5130000), buyer.nx_blocked(5130000), sr.nx_unknown({"item_name": "Safety Charm"})), (True, True, False)))
checks.append(("read once: Hearts Tights tradable, bought", (N.status(1067081), buyer.nx_blocked(1067081)), (False, False)))
checks.append(("a stat scroll isn't NX: not affected", buyer.nx_blocked(2040002), False))
checks.append(("a buy order for an untradable NX item is declined", buyer.order_units({"item_id": 5130000})[0], 0))
checks.append(("a buy order for an NX item not read yet isn't declined for it (the trip reads its tooltip first)",
               "NX" in str(buyer.order_units({"item_id": 1702004, "price": 1, "bundle_size": 1})[1]), False))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
