"""Items we don't trade that sold (or were offered) far under fair: is there a trade we're missing? (owner, 2026-12-05:
"figure out if there are any items that are tradable which i am not that i should be ... in the last 7 days ... all the
sales or quotes we saw, what were the ones with the largest expect profit if we bought it ... group it by total expected
profit with the condition it is 20% discount at a minimum vs fair at time of sale and atleast 15k of profit for the
entire slot").

    python research/untraded_items/untraded.py fetch [DB [traded | equipment]]   the server's Fair tab series of every
                                                         untraded item (or, "traded": of the items we trade; "equipment":
                                                         of every equipment item), 8 days
                                                         (one request an item, spaced out; cached in work/). DB: a
                                                         scraper's market.db (the game's item table)
    python research/untraded_items/untraded.py report    the table (results.json, results.csv) from the cache and
                                                         this PC's own scans (quotes)

Untraded: an item the Fair tab prices (/api/fair/items: every item with sales, by the simple fair model) that is not
on the buy list (trade_items.buy_ids: stat scrolls, NX, stars and bullets, the owner's 7 Etc items) and is not
equipment (bought by its own rule, equip_feed.py). The time-limited NX items and pets (never bought, OWNER_DECISIONS 34)
are kept apart.
A sale's fair: the model's fair when the sale was seen (the series' "fair then": causal). A slot: one listing; a
listing sold in parts over several looks is one slot (same channel, room, price each and bundle, looks under 24 h
apart). Expected profit: buy_rule.list_profit (our store's list price, 0.975 x fair rounded down, less the 3% fee, less
the price), the same number a buy order carries. Counted: slots at least MIN_DISCOUNT under fair with MIN_SLOT_PROFIT or
more for the whole slot.
Quotes (offers seen, never seen sold): only from this PC's own scrapers' scans (the server serves sales only), valued
at the Fair tab's fair line at their first sighting; a sample of the market's quotes, not all of them.
Left out, and the two columns beside the total (what could be sold on in a week, what a scraper saw on offer): report.py.
The findings: README.md.
"""
import collections
import json
import os
import sqlite3
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, REPO)
import trade_items  # noqa: E402

WORK = os.path.join(HERE, "work")
DAYS = 7
MIN_DISCOUNT = 0.20
MIN_SLOT_PROFIT = 15_000
SAME_SLOT_S = 24 * 3600


def classes(items, db):
    """{item id: "Use" | "Setup" | "Etc" | "time-limited NX"} of the Fair tab's items we don't buy (equipment left out)."""
    buy, trad, limited = trade_items.buy_ids(db), trade_items.tradeable_ids(db, etc=True), trade_items.time_limited_ids(db)
    out = {}
    for it in items:
        try:
            iid = int(it["key"])
        except ValueError:
            continue
        g = it.get("group")
        if g == "Equipment" or iid in buy:
            continue
        if iid in trad and iid in limited:
            out[iid] = "time-limited NX"
        elif g in ("Use", "Setup", "Etc"):
            out[iid] = g
    return out


def traded(items, db):
    """{item id: "traded"} of the Fair tab's items on the buy list: the yardstick (the same test on what we trade)."""
    buy = trade_items.buy_ids(db)
    return {int(it["key"]): "traded" for it in items if it["key"].isdigit() and int(it["key"]) in buy}


def equipment(items):
    """{item id: "equipment"} of the Fair tab's equipment items (their copies judged one by one: report.py)."""
    return {int(it["key"]): "equipment" for it in items if it["key"].isdigit() and it.get("group") == "Equipment"}


def fetch(db_path, which="untraded"):
    import sync_client
    # (MM_CONFIG: a display checkout's config.local.json, when the main checkout's holds only the PC-wide keys)
    cfg = json.load(open(os.environ["MM_CONFIG"])) if os.environ.get("MM_CONFIG") else sync_client.load_config()
    os.makedirs(os.path.join(WORK, "item"), exist_ok=True)
    if which != "untraded" and os.path.exists(os.path.join(WORK, "items.json")):   # (the same table as the untraded pass)
        table = json.load(open(os.path.join(WORK, "items.json")))
    else:
        table = sync_client.get(cfg, "/api/fair/items", timeout=90)
        json.dump(table, open(os.path.join(WORK, "items.json"), "w"))
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    want = (traded(table["items"], db) if which == "traded" else equipment(table["items"]) if which == "equipment"
            else classes(table["items"], db))
    print(f"{len(want)} {which} items priced by the Fair tab", collections.Counter(want.values()).most_common(), flush=True)
    for n, iid in enumerate(sorted(want)):
        path = os.path.join(WORK, "item", f"{iid}.json")
        if os.path.exists(path) and time.time() - os.path.getmtime(path) < 6 * 3600:
            continue
        for attempt in range(3):
            try:
                t = time.time()
                got = sync_client.get(cfg, f"/api/fair/item?key={iid}&days={DAYS + 1}", timeout=90)
                json.dump(got, open(path, "w"))
                break
            except Exception as e:   # noqa: BLE001  (a busy server: a pause, then again)
                print(f"  {iid}: {type(e).__name__}: {e}; again in 20 s", flush=True)
                time.sleep(20)
        time.sleep(max(0.3, (time.time() - t)))   # (never more than half the time on the server)
        if n % 25 == 0:
            print(f"  {n + 1} / {len(want)}", flush=True)
    print("fetched", flush=True)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "report"
    if cmd == "fetch":
        fetch(sys.argv[2] if len(sys.argv) > 2 else os.path.join(REPO, "market.db"), sys.argv[3] if len(sys.argv) > 3 else "untraded")
    else:
        import report
        report.main()
