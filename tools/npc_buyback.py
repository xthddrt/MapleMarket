"""Buy back from the NPC what was sold to him by mistake (owner, 2026-12-10: "are you able to actually go back to the npc
and buy it back ... then click shop then ocr and find the items or packet and the double click to get it back"): from
the Free Market out to Henesys's Weapon Store (npc_trip's route), the shopkeeper's shop opened, its Buy Back rows read
from the game server's list (packet_shop.parse_npc_shop: each copy's own stats and serial), each row wanted bought back
(npc_trip.buy_back: its place on the list, checked on the screen, double-click, Enter; checked by our mesos and our
request), and back into the Free Market. Our store, if it stands, is closed first.

On a display whose runner AND keeper are stopped (the keeper starts a stopped runner again within minutes):

    MM_DISPLAY=:11 MM_NO_PULL=1 linux/own_display.sh .venv/bin/python tools/npc_buyback.py [--look] [serial ...]

--look     the Buy Back rows listed with each copy's fair, nothing bought
serial     only those copies (a row's serial, as --look prints it); none: every row npc_trip.sold_by_mistake takes (an
           equipment copy not bought to sell to an NPC, its formula fair npc_trip.BUYBACK_MIN (60,000) or more)

What it bought: logs/npc_buybacks.jsonl. The game keeps a Buy Back list per character across rooms and hours (on
Illusionists, 2026-12-10, the rows of an 18:17 sale were still there at 19:33).
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import game_io as gio  # noqa: E402
import npc_trip  # noqa: E402
import packet_shop  # noqa: E402
import shop_reader as sr  # noqa: E402
import store  # noqa: E402


def log(m):
    print(f"{time.strftime('%H:%M:%S')} {m}", flush=True)


def fair_text(row):
    try:
        p = store._equip_price(row["item_id"], row["item"]) if row["item"].get("kind") == 1 else None
    except Exception as e:   # noqa: BLE001
        return f"no fair ({type(e).__name__})"
    if p is None:
        return "no fair"
    return f"formula {p.get('fair_formula', p['fair']):,.0f}, fair {p['fair']:,.0f}"


def main(argv):
    look = "--look" in argv
    serials = {a for a in argv if not a.startswith("--")}
    hwnd = sr.find_game_window()
    if hwnd is None:
        raise SystemExit("no game window")
    sr.GAME_HWND = hwnd
    gio.activate(hwnd)
    if sr.find_anchor(sr.grab(hwnd)) is not None:
        log(f"our store closed first: {store.close_store(hwnd)}")
        time.sleep(1.0)
    mesos0 = (packet_shop.mesos_now() or (0, None))[1]
    log(f"mesos {mesos0:,}" if mesos0 is not None else "mesos not known")
    bought = []
    try:
        npc_trip.to_store(hwnd, log)
        npc_trip.open_shop(hwnd, log)
        got = packet_shop.npc_shop_since(int((npc_trip._OPENED[0] - 2) * 1e9))
        if got is None:
            raise npc_trip.Failed("the shop's list isn't in the game server's messages")
        rows = [e for e in got[2] if e["item"] is not None]

        def want(row):
            return row["item"].get("serial") in serials if serials else npc_trip.sold_by_mistake(row)

        log(f"Buy Back: {len(rows)} rows")
        for i, r in enumerate(rows):
            log(f"  {i + 1:2d}. {packet_shop.item_name(r['item_id'])} ({npc_trip._copy_text(r['item'])}) "
                f"{r['price']:,}: {fair_text(r)}; serial {r['item'].get('serial')}" + ("  <- buy back" if want(r) else ""))
        if not look:
            bought = npc_trip.buy_back(hwnd, want, log)
        npc_trip.back_to_market(hwnd, log)
    except npc_trip.Failed as e:
        log(f"STOPPED: {e}")
        npc_trip._recover(hwnd, log)
    mesos1 = (packet_shop.mesos_now() or (0, None))[1]
    paid = (mesos0 - mesos1) if mesos0 is not None and mesos1 is not None else sum(r["price"] for r in bought)
    if bought:
        npc_trip.log_buybacks(bought, paid)
    log(f"bought back {len(bought)}: -{paid:,} mesos" + (f" (mesos now {mesos1:,})" if mesos1 is not None else ""))
    return 0 if bought or look else 1


if __name__ == "__main__":
    with npc_trip.pace():   # (a person's, by hand too)
        code = main(sys.argv[1:])
    sys.exit(code)
