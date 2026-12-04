"""The lean website refresh (research/lean: fair.py, equip.py, deviation.py, refresh.py; fair_item.py): what a run that goes
on from the last one writes is what a build from the start writes, on a made-up market that grows between two runs; and
the small pieces it rests on (numpy's own arithmetic rebuilt, sales.py's quicker name match).

    .venv-research/bin/python tests/test_lean_refresh.py      ends with FAILURES: n

Against the pipeline it replaces (research/fairprice/export_fair.py and the two other exports), on a real snapshot:
tools/lean_compare.py.
"""
import ast
import difflib
import json
import os
import random
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta, timezone

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "research", "lean")]
import schema  # noqa: E402
import sales  # noqa: E402
import equip  # noqa: E402
import fair  # noqa: E402
import fairmodel  # noqa: E402
import refresh  # noqa: E402

checks = []
TZ = timezone(timedelta(hours=-6))
T0 = datetime(2026, 11, 1, 0, 0, 0, tzinfo=TZ)
ITEMS = {2040001: ("Hat DEF Scroll: Lesser", "Use", 0, 0), 2040002: ("Hat DEF Scroll: Greater", "Use", 0, 0),
         5000001: ("Brown Kitty", "Cash", 1, 0), 4000001: ("Blue Snail Shell", "Etc", 0, 0),
         1002001: ("Metal Gear", "Equip", 0, 7), 1002002: ("Brown Bandana", "Equip", 0, 7)}


def iso(hours):
    return (T0 + timedelta(hours=hours)).isoformat()


class Market:
    """A made-up market filled in time order (as the server's database is): 6 sellers' shops in 2 rooms, each room
    crawled every 2 hours; offers sell down, are repriced, shops close and open again."""

    def __init__(self, path):
        self.db = sqlite3.connect(path)
        schema.ensure(self.db)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS game_items (item_id, name, category, sub_category, item_type, is_cash, upgrade_slots, untradeable,
                max_stack, description, nx_period_days, info);
            CREATE TABLE IF NOT EXISTS nx_trade_reads (id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL, name TEXT, untradable INTEGER NOT NULL,
                tag TEXT, machine TEXT, read_at TEXT, received_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS corrections (machine, tbl, local_id, col, value, was, note, at);
            CREATE TABLE IF NOT EXISTS deleted (machine, tbl, local_id);
            CREATE TABLE IF NOT EXISTS auto_exclusions (scan_id INTEGER PRIMARY KEY, by_scan_id, session_id, session_note, sales);""")
        for table, need in (("scans", ("machine", "seller_id", "shop_id", "crawl_id", "session_id", "session_note", "excluded", "complete",
                                       "started_at", "seller_checked", "title_checked")),
                            ("listings", ("expires_at", "listed_quantity", "serial", "stats", "stats_checked", "upgrades")),
                            ("sales", ("serial", "stats", "stats_checked", "prev_listing_id", "listing_id", "scan_id")),
                            ("crawls", ("server_shops", "server_shop_count", "channel_confirmed", "finished_all"))):
            got = {r[1] for r in self.db.execute(f"PRAGMA table_info({table})")}   # (the central server's own columns)
            for c in need:
                if c not in got:
                    self.db.execute(f"ALTER TABLE {table} ADD COLUMN {c}")
        have = {r[1] for r in self.db.execute("PRAGMA table_info(game_items)")}
        for c in ("nx_period_days", "one_of_a_kind", "info"):   # (the server's game data columns trade_items reads)
            if c not in have:
                self.db.execute(f"ALTER TABLE game_items ADD COLUMN {c}")
                have.add(c)
        for i, (name, cat, cash, slots) in ITEMS.items():
            row = {"item_id": i, "name": name, "category": cat, "is_cash": cash, "upgrade_slots": slots, "untradeable": 0,
                   "max_stack": 100 if cat in ("Use", "Etc") else 1, "item_type": "Hat" if cat == "Equip" else None,
                   "description": "Success rate: 10%, Weapon Def. +5" if "Scroll" in name else ""}
            row = {k: v for k, v in row.items() if k in have}
            self.db.execute(f"INSERT INTO game_items ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", list(row.values()))
        self.rng = random.Random(7)
        self.hour = 0
        self.shops = {}     # seller -> {"room", "shop_id", "session", "rows": [[item, price, qty, serial, stats]]}
        self.last = {}      # seller -> (scan id, {position: listing id})
        self.n_shop = 0

    def _open(self, seller):
        self.n_shop += 1
        rows = []
        for _ in range(self.rng.randint(2, 5)):
            item = self.rng.choice(list(ITEMS))
            equip_ = ITEMS[item][1] == "Equip"
            stats = json.dumps({"Type": "Hat", "Remaining Enhancements": {"value": 7}, "Weapon Def.": {"value": self.rng.choice([15, 15, 15, 16])}}) if equip_ else None
            rows.append([item, self.rng.choice([900, 1000, 1100, 1200]) * (10 if equip_ else 1), 1 if equip_ or ITEMS[item][2] else self.rng.randint(3, 30),
                         "%016x" % self.rng.getrandbits(64) if equip_ else None, stats])
        self.shops[seller] = {"room": self.rng.choice([1, 2]), "shop_id": self.n_shop, "session": None, "rows": rows}

    def step(self, hours):
        """The market `hours` on: every 2 hours each room is crawled."""
        db, rng = self.db, self.rng
        cols = {t: {r[1] for r in db.execute(f"PRAGMA table_info({t})")} for t in ("scans", "listings", "sales", "crawls")}

        def insert(table, **row):
            row = {k: v for k, v in row.items() if k in cols[table]}
            return db.execute(f"INSERT INTO {table} ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", list(row.values())).lastrowid
        for _ in range(0, hours, 2):
            self.hour += 2
            for seller in [f"Seller{k}" for k in range(6)]:
                if seller not in self.shops and rng.random() < 0.5:
                    self._open(seller)
                    self.last.pop(seller, None)
                elif seller in self.shops and rng.random() < 0.08:
                    del self.shops[seller]       # (closed: the next crawl of its room no longer lists it)
            for room in (1, 2):
                at = iso(self.hour + room / 10)
                here = {s: v for s, v in self.shops.items() if v["room"] == room}
                crawl = insert("crawls", started_at=at, finished_at=at, channel=1, room=room, shops_found=len(here), shops_logged=len(here),
                               shops_failed=0, finished_all=1, channel_confirmed=1, server_shop_count=len(here),
                               server_shops=json.dumps([{"owner_id": 100 + int(s[6:]), "shop_id": v["shop_id"]} for s, v in here.items()]))
                for seller, shop in here.items():
                    if rng.random() < 0.25:
                        continue                 # (read before: not opened again at this crawl)
                    changed = shop["session"] is None or seller not in self.last
                    sold = []
                    for pos, row in enumerate(shop["rows"]):
                        if row[2] > 0 and rng.random() < 0.3:
                            n = 1 if row[2] == 1 else rng.randint(1, row[2])
                            row[2] -= n
                            sold.append((pos, n))
                        elif rng.random() < 0.05:
                            row[1] = int(row[1] * rng.choice([0.9, 1.1]))
                            changed = True        # (repriced: a new session)
                    scan = insert("scans", scanned_at=at, started_at=at, channel=1, room=room, seller=seller, shop_title=f"{seller}'s shop",
                                  machine="pc", complete=1, crawl_id=crawl, seller_id=100 + int(seller[6:]), shop_id=shop["shop_id"],
                                  seller_checked=1, title_checked=1)
                    if changed:
                        shop["session"] = scan
                    db.execute("UPDATE scans SET session_id = ? WHERE id = ?", (shop["session"], scan))
                    prev = self.last.get(seller, (None, {}))
                    lids = {}
                    for pos, (item, price, qty, serial, stats) in enumerate(shop["rows"]):
                        lids[pos] = insert("listings", scan_id=scan, position=pos, item_name=ITEMS[item][0], item_id=item, quantity=max(qty, 1),
                                           bundle_size=1, price=price, sold=int(qty == 0), raw_price=f"{price} (server data)", name_checked=1,
                                           price_checked=1, item_id_checked=1, stats=stats, stats_checked=1 if stats else None,
                                           serial=serial, listed_quantity=max(qty, 1))
                    if not changed:
                        for pos, n in sold:
                            item, price, qty, serial, stats = shop["rows"][pos]
                            insert("sales", kind="sold" if qty == 0 else "partial", quantity=n, quantity_assumed=0, unit_price=price,
                                   bundle_size=1, mesos=price * n, item_name=ITEMS[item][0], item_id=item, category=ITEMS[item][1],
                                   is_cash=ITEMS[item][2], stats=stats, stats_checked=1 if stats else None, serial=serial, seller=seller,
                                   shop_title=f"{seller}'s shop", channel=1, room=room, session_id=shop["session"], scan_id=scan,
                                   listing_id=lids[pos], prev_listing_id=prev[1].get(pos), sold_after=iso(self.hour - 2), seen_at=at)
                    if any(r[2] == 0 for r in shop["rows"]):   # (a sold-out row taken out: the shop's next look is a new session)
                        shop["rows"] = [r for r in shop["rows"] if r[2] > 0]
                        shop["session"] = None
                        if not shop["rows"]:
                            del self.shops[seller]
                    self.last[seller] = (scan, lids)
        db.commit()


def same_files(a, b):
    """The Fair tab's table and every item's assembled series of two data folders, the same?"""
    ja, jb = (json.load(open(os.path.join(d, "fair_web", "items.json"))) for d in (a, b))
    if [r for r in ja["items"]] != [r for r in jb["items"]]:
        return "the table differs"
    for r in ja["items"]:
        x, y = (fair.assemble(os.path.join(d, "fair_web"), r["key"]) for d in (a, b))
        for d in (x, y):
            d.pop("generated_ms")
        if x != y:
            k = next(k for k in x if x[k] != y.get(k))
            if isinstance(x[k], dict):
                k2 = next(j for j in x[k] if x[k][j] != (y.get(k) or {}).get(j))
                return f"item {r['key']} differs in {k}.{k2}: {str(x[k][k2])[:200]} / {str((y.get(k) or {}).get(k2))[:200]}"
            return f"item {r['key']} differs in {k}: {str(x[k])[:200]} / {str(y.get(k))[:200]}"
    return ""


def main():
    # numpy's arithmetic rebuilt: the same numbers
    rng = np.random.default_rng(1)
    bad = 0
    for n in list(range(1, 40)) * 20:
        x = np.log10(rng.integers(1, 10 ** 7, n).astype(float))
        bad += equip.pct(x, 10) != float(np.percentile(x, 10)) or equip.pct(x, 25) != float(np.percentile(x, 25))
        bad += equip.median(x) != float(np.median(x))
    checks.append(("pct and median are numpy's", bad, 0))
    bad = 0
    for t0, t1 in ((2461350.123456, 2461369.5), (2461368.9, 2461369.0000001)):
        whole = np.arange(t0, t1, fair.STEP_MIN / 1440.0)
        for lo, hi in ((-np.inf, np.inf), (t0 + 3.3, t0 + 7.7), (t0, t0 + 0.02), (t1 - 0.5, np.inf)):
            bad += not np.array_equal(fair._grid(t0, lo, hi, t1), whole[(whole > lo) & (whole <= hi)])
    checks.append(("_grid is np.arange's points", bad, 0))
    sys.path.insert(0, os.path.join(ROOT, "research", "equip_scrolled"))
    import data as ED
    r = random.Random(2)
    bad = 0
    for _ in range(400):
        vals = [r.choice([0, 0, 1, 2, 5]) for _ in range(r.randint(3, 12))]
        counts = {}
        for v in vals:
            if v:
                counts[v] = counts.get(v, 0) + 1
        bad += equip._middle_counts(counts, len(vals)) != ED._middle(vals)
    checks.append(("the middle copy from counts is ED._middle", bad, 0))
    names = ["".join(r.choice("abcdefgKLM01 ") for _ in range(r.randint(1, 12))) for _ in range(120)]
    names += [n[:-1] for n in names[:40]] + [n + "x" for n in names[:40]]
    bad = sum((fair._QuickMatcher(None, a.lower(), b.lower()).ratio() >= least) != (difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio() >= least)
              for a in names for b in names for least in (sales.SIMILAR_SELLER, sales.SIMILAR))
    checks.append(("the quick name match answers as difflib's ratio at sales.py's thresholds", bad, 0))
    # the model's constants are fair_simple's (read from its source: it loads the research database when imported)
    src = ast.parse(open(os.path.join(ROOT, "research", "fairprice", "fair_simple.py"), encoding="utf-8").read())
    want = {}
    for node in src.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                want[node.targets[0].id] = ast.literal_eval(node.value)
            except ValueError:
                pass
    off = [k for k in ("N_SALES", "HALF_LIFE_MIN", "HALF_LIFE_SHARE", "S_DAY", "ASK_Q", "ASK_W", "MIN_ASKS", "N_MISS", "MIN_ITEM_SALES",
                       "GROUP_DAYS", "SIGMA_DEFAULT", "SIGMA_MIN", "ALPHA", "BETA", "SIG_ALPHA") if getattr(fairmodel, k) != want.get(k)]
    checks.append(("the model's constants are fair_simple's", off, []))
    # a times comes back from its milliseconds exactly (SQLite's julian days are whole milliseconds)
    db = sqlite3.connect(":memory:")
    bad = 0
    for h in range(0, 2000, 7):
        jd = db.execute("SELECT julianday(?)", (iso(h + 0.123),)).fetchone()[0]
        bad += (fair.ms(jd) + 210866760000000) / 86400000.0 != jd
    checks.append(("a time comes back from its milliseconds", bad, 0))

    os.environ.setdefault("MARKET_ROOT", tempfile.mkdtemp(prefix="mm_lean_cs_"))
    os.environ.setdefault("MARKET_DB", os.path.join(os.environ["MARKET_ROOT"], "central.db"))
    import central_server as cs   # noqa: E402  (its FP_CHANGES: the log the refresh checks the frozen past by)
    for with_log in (False, True):
        tag = "with the server's change log: " if with_log else ""
        # a run that goes on from the last one writes what a build from the start writes
        tmp = tempfile.mkdtemp(prefix="mm_lean_test_")
        try:
            quiet = lambda m: None   # noqa: E731
            m = Market(os.path.join(tmp, "db.sqlite"))
            if with_log:   # the central server's log of what changes the frozen past (central_server.FP_CHANGES)
                for q in cs.FP_CHANGES + cs.SID_CHANGES:
                    m.db.execute(q)
            m.step(60)
            m.db.close()
            refresh.refresh(os.path.join(tmp, "db.sqlite"), os.path.join(tmp, "s1"), os.path.join(tmp, "o1"), quiet)
            for more in (20, 8):   # two more runs: 20 hours on (a build from the start whose last slice of equipment
                #                     rows would start inside the tab's 24 h without the fix: review 2026-11-29), then 8
                m.db = sqlite3.connect(os.path.join(tmp, "db.sqlite"))
                m.step(more)
                m.db.close()
                r1 = refresh.refresh(os.path.join(tmp, "db.sqlite"), os.path.join(tmp, "s1"), os.path.join(tmp, "o1"), quiet)
                shutil.rmtree(os.path.join(tmp, "s2"), ignore_errors=True)
                shutil.rmtree(os.path.join(tmp, "o2"), ignore_errors=True)
                r2 = refresh.refresh(os.path.join(tmp, "db.sqlite"), os.path.join(tmp, "s2"), os.path.join(tmp, "o2"), quiet)
                checks.append((f"{tag}{more} h on: went on from what was kept", r1["whole"], None))
                checks.append((f"{tag}{more} h on: the other built from the start", bool(r2["whole"]), True))
                checks.append((f"{tag}{more} h on: the Fair tab the same either way", same_files(os.path.join(tmp, "o1"), os.path.join(tmp, "o2")), ""))
                dev = [json.load(open(os.path.join(tmp, o, "deviation_web", "quotes.json")))["rows"] for o in ("o1", "o2")]
                checks.append((f"{tag}{more} h on: the Deviation tab the same either way", dev[0] == dev[1], True))
                eq = [json.load(open(os.path.join(tmp, o, "equip_deviation_web", "quotes.json"))) for o in ("o1", "o2")]
                strip = lambda j: sorted(json.dumps(x[:16] + x[19:]) for x in j["rows"])   # noqa: E731  (less this run's own numbers)
                checks.append((f"{tag}{more} h on: the Equipment tab's rows the same either way", strip(eq[0]) == strip(eq[1]), True))
                counts = lambda j: {k: j["meta"][k] for k in ("n", "n_timed", "n_unpriced", "since", "until")}   # noqa: E731
                checks.append((f"{tag}{more} h on: the Equipment tab's counts (unpriced rows too) the same either way",
                               counts(eq[0]) == counts(eq[1]) or (counts(eq[0]), counts(eq[1])), True))
            # the buyer's equipment table: a group's "w" is its copies of the last 3 days at their newest listing (whoever lists
            # the copy now, at its latest price), not seen sold since: each seller's cheapest, 3 sellers (equip_feed.price's cap;
            # owner, 2026-11-26). Worked out here from the database alone, after a run that went on from the kept rows.
            feed_eq = json.load(open(os.path.join(tmp, "o1", "equip_deviation_web", "equip_feed.json")))
            cut = feed_eq["meta"]["snapshot_ms"] + 1
            db = sqlite3.connect(os.path.join(tmp, "db.sqlite"))
            newest, sold_at = {}, {}
            for item, stats, price, serial, at, seller in db.execute(
                    "SELECT l.item_id, l.stats, l.price, l.serial, s.scanned_at, s.seller FROM listings l JOIN scans s ON s.id = l.scan_id "
                    "WHERE l.serial IS NOT NULL AND l.sold = 0 AND l.price > 0 AND l.stats IS NOT NULL AND l.stats_checked = 1 AND "
                    "s.excluded IS NULL ORDER BY s.scanned_at, l.id"):
                newest[(str(item), equip.EF.serial_key(serial))] = (equip.ms(at), equip.EF.copy_key(stats), price)
            for item, serial, at in db.execute("SELECT item_id, serial, seen_at FROM sales WHERE serial IS NOT NULL"):
                k = (str(item), equip.EF.serial_key(serial))
                sold_at[k] = max(sold_at.get(k, 0), equip.ms(at))
            db.close()
            want = {}
            for (item, serial), (t, key, price) in newest.items():
                if cut - equip.EF.STOOD_D * 24 * equip.H <= t < cut and sold_at.get((item, serial), -1) < t:
                    want.setdefault((item, key), []).append(round(price))
            got = {(i, k): sorted(a[0] for a in g["w"]) for i, groups in feed_eq["items"].items() for k, g in groups.items()}
            checks.append(("the buyer's equipment table has groups, some with unsold copies",
                           (len(got) > 0, sum(1 for v in got.values() if v) > 0), (True, True)))
            # (one seller, one copy of a group in this market: the three cheapest are the three sellers' cheapest)
            checks.append(("the buyer's table: each group's unsold copies of the last 3 days, at their newest listing",
                           {k: (v, sorted(want.get(k, []))[:3]) for k, v in got.items() if v != sorted(want.get(k, []))[:3]}, {}))
            # the pricing feed: the Fair tab's table again, a row an item by its id, with the buyers' kinds
            refresh.refresh(os.path.join(tmp, "db.sqlite"), os.path.join(tmp, "s1"), os.path.join(tmp, "o1"), quiet, with_feed=True)
            table = {int(r["key"]): r for r in json.load(open(os.path.join(tmp, "o1", "fair_web", "items.json")))["items"]}
            fd = json.load(open(os.path.join(tmp, "o1", "feed_web", "items.json")))
            checks.append(("the feed has every item with a fair price", sorted(r["item_id"] for r in fd["items"]),
                           sorted(i for i, r in table.items() if r["fair"] and r["sigma_pct"])))
            checks.append(("the feed's fair and sales count are the table's",
                           [r["item_id"] for r in fd["items"] if (r["fair"], r["n_sales"]) != (table[r["item_id"]]["fair"], table[r["item_id"]]["sales"])], []))
            checks.append(("the feed's kinds", {r["item_id"]: r["kind"] for r in fd["items"]},
                           {i: k for i, k in ((2040001, "stackable"), (2040002, "stackable"), (4000001, "stackable"), (5000001, "NX piece"),
                                              (1002001, "equip piece"), (1002002, "equip piece")) if i in {r["item_id"] for r in fd["items"]}}))
            checks.append(("the feed is as new as the table", fd["meta"]["snapshot_ms"],
                           json.load(open(os.path.join(tmp, "o1", "fair_web", "items.json")))["meta"]["snapshot_ms"]))
            n_items = len(json.load(open(os.path.join(tmp, "o1", "fair_web", "items.json")))["items"])
            checks.append(("the made-up market has every item", n_items, len(ITEMS)))
            # a row before the cut changed: never built from the start unasked (owner, 2026-12-02: "there should never be
            # any full rebuilds without my approval"); left out and listed for the owner, built again only when asked
            held_file = os.path.join(tmp, "o1", "fair_web", fair.HELD_FILE)
            held = lambda: json.load(open(held_file)) if os.path.exists(held_file) else None   # noqa: E731
            db = sqlite3.connect(os.path.join(tmp, "db.sqlite"))
            db.execute("UPDATE scans SET excluded = 'test' WHERE id = (SELECT MIN(id) FROM scans)")
            db.commit()
            db.close()
            r3 = refresh.refresh(os.path.join(tmp, "db.sqlite"), os.path.join(tmp, "s1"), os.path.join(tmp, "o1"), quiet)
            checks.append((tag + "a scan before the cut left out: not built from the start, listed for the owner",
                           (r3["whole"], len((held() or {}).get("late", [])), (held() or {}).get("waiting")), (None, 1, None)))
            if with_log:
                checks.append((tag + "... the log's changed rows counted", held()["late"][0]["rows"] > 0, True))
                checks.append((tag + "... with how late they changed (hours)", held()["late"][0]["late_h"] is not None, True))
            checks.append((tag + "... described for the owner: late reads' sales, their hours' reads, machines, items, tables",
                           sorted(k for k in ("sales", "period_scans", "machines", "item_counts", "tables") if k in held()["late"][0]),
                           ["item_counts", "machines", "period_scans", "sales", "tables"]))
            items_at = os.path.getmtime(os.path.join(tmp, "o1", "fair_web", "items.json"))
            st_ = sqlite3.connect(os.path.join(tmp, "s1", "state.db"))
            st_.execute("UPDATE meta SET v = '\"old\"' WHERE k = 'version'")   # (another version kept: a build waits)
            st_.commit()
            st_.close()
            r8 = refresh.refresh(os.path.join(tmp, "db.sqlite"), os.path.join(tmp, "s1"), os.path.join(tmp, "o1"), quiet)
            checks.append((tag + "another version kept: held, the tabs as they were, waiting for the owner",
                           (r8, os.path.getmtime(os.path.join(tmp, "o1", "fair_web", "items.json")) == items_at,
                            (held()["waiting"] or {}).get("why")), (None, True, "kept by another version")))
            r9 = refresh.refresh(os.path.join(tmp, "db.sqlite"), os.path.join(tmp, "s1"), os.path.join(tmp, "o1"), quiet, whole=True)
            checks.append((tag + "the owner's --whole: built from the start, nothing held any more", (r9["whole"], held()), ("asked for", None)))
            st_ = sqlite3.connect(os.path.join(tmp, "s1", "state.db"))
            kept = dict(st_.execute("SELECT k, v FROM meta WHERE k IN ('fp', 'fp_log')"))
            st_.close()
            checks.append((tag + "what the next run checks the past by", (kept.get("fp") == "null", kept.get("fp_log") != "null"),
                           (True, True) if with_log else (False, False)))
            if with_log:   # an old crawl's channel confirmed later (NULL to 2): what the refresh reads is the same, no build
                db = sqlite3.connect(os.path.join(tmp, "db.sqlite"))
                old = db.execute("SELECT MIN(id) FROM crawls").fetchone()[0]
                db.execute("UPDATE crawls SET channel_confirmed = NULL WHERE id = ?", (old,))
                db.execute("UPDATE crawls SET channel_confirmed = 2 WHERE id = ?", (old,))
                db.commit()
                db.close()
                r6 = refresh.refresh(os.path.join(tmp, "db.sqlite"), os.path.join(tmp, "s1"), os.path.join(tmp, "o1"), quiet)
                checks.append((tag + "an old crawl's channel confirmed later: went on from what was kept", r6["whole"], None))
                db = sqlite3.connect(os.path.join(tmp, "db.sqlite"))
                db.execute("UPDATE crawls SET channel_confirmed = 0 WHERE id = ?", (old,))
                db.commit()
                db.close()
                r7 = refresh.refresh(os.path.join(tmp, "db.sqlite"), os.path.join(tmp, "s1"), os.path.join(tmp, "o1"), quiet)
                checks.append((tag + "... shown wrong (0): left out, listed, not built", (r7["whole"], len(held()["late"])), (None, 1)))
                refresh.refresh(os.path.join(tmp, "db.sqlite"), os.path.join(tmp, "s1"), os.path.join(tmp, "o1"), quiet, drop_late=True)
                checks.append((tag + "... the owner's --drop-late: nothing listed any more", held(), None))
                # a listing sent again with another name: the shared names counted again whole (the log of listings)
                db = sqlite3.connect(os.path.join(tmp, "db.sqlite"))
                n_sid = db.execute("SELECT seq FROM sqlite_sequence WHERE name = 'sid_changes'").fetchone()
                db.execute("UPDATE listings SET item_name = item_name || ' ' WHERE id = (SELECT MIN(id) FROM listings)")
                db.commit()
                checks.append((tag + "a listing's name changed: logged for the shared names' counts",
                               db.execute("SELECT seq FROM sqlite_sequence WHERE name = 'sid_changes'").fetchone() != n_sid, True))
                db.close()
            if with_log:   # the log's rows since the last run trimmed before a run read them: the tables read whole
                m.db = sqlite3.connect(os.path.join(tmp, "db.sqlite"))
                m.step(3)
                m.db.execute("DELETE FROM fp_changes")
                m.db.commit()
                m.db.close()
                r4 = refresh.refresh(os.path.join(tmp, "db.sqlite"), os.path.join(tmp, "s1"), os.path.join(tmp, "o1"), quiet)
                checks.append((tag + "the log trimmed before a run read it: the tables read whole, not built from the start",
                               (r4["whole"], held()["late"][-1]["rows"]), (None, None)))
                m.db = sqlite3.connect(os.path.join(tmp, "db.sqlite"))
                m.step(3)
                m.db.close()
                r5 = refresh.refresh(os.path.join(tmp, "db.sqlite"), os.path.join(tmp, "s1"), os.path.join(tmp, "o1"), quiet)
                checks.append((tag + "... and the next run goes on from the log again", r5["whole"], None))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    import fair as F
    checks.append(("what changed in the small tables, in words",
                   F._tables_changed([[100, 1, 5, 9, 9], [0, 0, 0]], [[101, 1, 6, 9, 9], [0, 2, 0]]),
                   ["the game's item list (100 -> 101 items)", "deleted rows 0 -> 2"]))
    checks.append(("... the same count, other contents; nothing changed: none",
                   (F._tables_changed([[100, 1, 5, 9, 9], [0, 0, 0]], [[100, 1, 7, 9, 9], [0, 0, 0]]),
                    F._tables_changed([[1, 1, 1, 1, 1], [0, 0, 0]], [[1, 1, 1, 1, 1], [0, 0, 0]])),
                   (["the game's item list (100 -> 100 items, the same count but other contents)"], [])))
    fails = 0
    for name, got, want_ in checks:
        ok = got == want_
        fails += not ok
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": {got!r}, expected {want_!r}"))
    print(f"FAILURES: {fails}")
    return fails


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
