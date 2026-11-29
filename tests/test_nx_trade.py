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
N.RECORD_FILE = os.path.join(tempfile.mkdtemp(), "nx_record.json")
N.SHARE = False   # (nothing sent to or read from the server)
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
checks.append(("a buy order for an untradable NX item is declined",
               buyer.order_units({"item_id": 5130000, "price": 1, "bundle_size": 1})[0], 0))
checks.append(("a buy order for an NX item not read yet isn't declined for it (the trip reads its tooltip first)",
               "NX" in str(buyer.order_units({"item_id": 1702004, "price": 1, "bundle_size": 1})[1]), False))

# Shared through the server: another PC's label counts here; untradable if any PC read it so
import time as _t
N.SHARE = True
N._send_unsent = lambda: None   # (nothing sent from a test)
N._server.update(labels={"5222001": {"untradable": True}, "1702004": {"untradable": False},
                         "1067081": {"untradable": True}}, at=_t.time(), busy=False)
checks.append(("another PC read it untradable: never bought here, not hovered", (N.status(5222001), buyer.nx_blocked(5222001)),
               (True, True)))
checks.append(("another PC read it tradable: bought here without a hover", (N.status(1702004), buyer.nx_blocked(1702004)),
               (False, False)))
checks.append(("this PC read it tradable, another untradable: untradable (an OCR slip can miss the line, not invent it)",
               N.status(1067081), True))
N.SHARE = False

# The shop packet's record first (owner, 2026-11-26): it decides, unless a tooltip showed "Untradable" (never bought);
# no record: the tooltip as before. No hover where a record decides (rows past the first page are never hovered).
N.note_record(1057218, 1, "Elizabeth Dress")   # (NX equipment: tradable)
N.note_record(5530000, 2, "Some Coupon")       # (an NX bundle: untradable)
N.note_record(1057218, 2, "Elizabeth Dress")   # (kept the first time)
checks.append(("the record: equipment tradable, a bundle untradable, none unknown",
               (N.record_status(1057218), N.record_status(5530000), N.record_status(1050000)), (False, True, None)))
checks.append(("an NX deal past the first page, tooltip not read: decided by its record",
               (buyer.nx_ready(None, None, 6, 1057218, "Elizabeth Dress")[0], buyer.nx_ready(None, None, 6, 5530000, "Some Coupon")[0],
                buyer.nx_ready(None, None, 6, 1050000, "Unknown NX")[0]), (True, False, False)))
N.note_record(5130000, 1, "Safety Charm")
checks.append(("a tooltip that showed Untradable: never bought, even with a record that says tradable",
               buyer.nx_ready(None, None, 0, 5130000, "Safety Charm")[0], False))
N.note_record(1067081, 2, "Hearts Tights")   # (its tooltip read tradable above, on this PC)
N.SHARE, N._server["labels"] = False, {}
checks.append(("the record first: a tooltip read tradable, the record a bundle: not bought (no hover: hwnd None)",
               buyer.nx_ready(None, None, 0, 1067081, "Hearts Tights")[0], False))
sr.ITEM_IS_CASH[5530000] = True   # (a made-up NX bundle, one we'd trade)
_traded, buyer.traded = buyer.traded, (lambda i: True)
checks.append(("the order's first check and nx_blocked: the record too (a bundle: never; equipment: allowed)",
               ("record" in buyer.order_units({"item_id": 5530000, "price": 1, "bundle_size": 1})[1],
                buyer.nx_blocked(5530000), buyer.nx_blocked(1057218)), (True, True, False)))
buyer.traded = _traded

# The game refusing a listing labels the item untradable (shared through the server), whatever its record says
N.note_record(1057300, 1, "Some Coat")   # (NX equipment: tradable by its record)
sr.ITEM_IS_CASH[1057300] = True
N.refused(1057300, "Some Coat", "test")
checks.append(("a listing the game refused: untradable from then on, over a record that said tradable",
               (N.status(1057300), N.untradable(1057300), buyer.nx_blocked(1057300)), (True, True, True)))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
