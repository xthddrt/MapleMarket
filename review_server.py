"""Local review app: check scraped data by eye.

  1. Rooms: each room's screenshot (latest sweep of a channel) with the shops the crawler found
     circled; click to mark a shop it missed.
  2. Shops: one shop at a time, its screenshots next to everything recorded from it.
  3. Sales: every sale, sortable and filterable; click one to see the scans it came from.
  4. Quotes: everything for sale now (the offers database), sortable and filterable (e.g. only each
     item's cheapest offer), or what was offered before (previously quoted); click one to see its
     shop's screenshots.

Feedback is saved to review/feedback.json as you go, keyed by what was reviewed (see room_key).

    python review_server.py [--channel 1] [--port 8765]     then open http://localhost:8765
"""
import argparse
import base64
import glob
import gzip
import io
import heapq
import json
import math
import os
import re
import sqlite3
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import fair_item
import schema

CODE = os.path.dirname(os.path.abspath(__file__))
# Where the data is: this PC's (the defaults), or the central server's (MARKET_ROOT etc., see central_server.py).
ROOT = os.environ.get("MARKET_ROOT", CODE)
CAPTURES = os.path.join(ROOT, "captures")
DB_PATH = os.environ.get("MARKET_DB", os.path.join(ROOT, "market.db"))
FEEDBACK = os.path.join(ROOT, "review", "feedback.json")
PAGE = os.path.join(CODE, "review", "review.html")
PASSWORD = os.environ.get("REVIEW_PASSWORD")   # set: every page asks for it (HTTP basic auth, any user name)
# The Backtest and Scalp tabs: the market-maker backtest's results and the store-scalping table, item by item
# (research/backtest/export_web.py and research/optimize/export_scalp.py write them to MARKET_ROOT/backtest_web
# and MARKET_ROOT/scalp_web; deploy/push_backtest.py copies them to the server).
BACKTEST = os.path.join(ROOT, "backtest_web")
CHART_JS = os.path.join(CODE, "review", "chart.js")   # the two tabs' shared chart code
COLFILTER_JS = os.path.join(CODE, "review", "colfilter.js")   # the tabs' Excel-style column filters
TABSREFRESH_JS = os.path.join(CODE, "review", "tabsrefresh.js")   # the Deviation and Equipment tabs' Refresh button
FAIR = os.path.join(ROOT, "fair_web")   # the Fair price tab (research/fairprice/export_fair.py)
FAIR_PAGE = os.path.join(CODE, "review", "fair.html")
# The Store spots tab: the store search's room looks (deploy/export_spots.py -> MARKET_ROOT/spots_web) for the owner to
# mark where a store could have opened; the marks in their own file (not feedback.json: each save replaces its file)
SPOTS = os.path.join(ROOT, "spots_web")
SPOTS_PAGE = os.path.join(CODE, "review", "spots.html")
SPOT_FEEDBACK = os.path.join(ROOT, "review", "spot_feedback.json")
# The Deviation tab: the last 24 h's offers by standard deviations below fair (research/optimize/export_deviation.py ->
# MARKET_ROOT/deviation_web/quotes.json, with the pricing feed; deploy/push_backtest.py deviation; owner 2026-10-17)
DEVIATION = os.path.join(ROOT, "deviation_web")
DEVIATION_PAGE = os.path.join(CODE, "review", "deviation.html")
# The Equipment deviation tab (owner, 2026-11-17): every equipment copy listed in the last 24 h against the equipment
# model's fair price (research/optimize/export_equip_deviation.py -> MARKET_ROOT/equip_deviation_web/quotes.json)
EQUIP_DEVIATION = os.path.join(ROOT, "equip_deviation_web")
# The Deviation tab's S-curve (owner, 2026-11-19: "have a button i can click for it to refit all those parameters"): its
# fitted numbers (research/optimize/fit_bid_scurve.py --out) and the state of a refit asked for from the page. Not in
# deviation_web, which every refresh replaces. The refit runs on a PC (research/optimize/refit_watch.py, over SSH): this
# server has neither the memory nor the research code for it.
CURVE_DIR = os.path.join(ROOT, "deviation_curve")
CURVE_FILE = os.path.join(CURVE_DIR, "curve.json")
REFIT_FILE = os.path.join(CURVE_DIR, "refit.json")
REFIT_STALE_S = {"requested": 3 * 3600, "running": 3600}   # a request no PC took, or a run that never finished: asked again
_refit_lock = threading.Lock()


def refit_bounds(body):
    """The ceiling and floors the page sent (its boxes), if they make sense: each in 0-1, the floors not over the ceiling;
    else None (the refit keeps the last fit's)."""
    try:
        b = {k: float(body[k]) for k in ("ceiling", "floor_stackable", "floor_nonstackable")}
    except (KeyError, TypeError, ValueError):
        return None
    ok = all(0 <= v <= 1 for v in b.values()) and b["floor_stackable"] <= b["ceiling"] and b["floor_nonstackable"] <= b["ceiling"]
    return b if ok else None


def ask_refit(body=None):
    """The page's Refit: records a request (state "requested", with the page's ceiling and floors) unless one is waiting
    or running and not stale; the refit PC takes it, sets "running", then "done" (with the new curve.json) or "failed".
    Returns the state."""
    return _ask(REFIT_FILE, REFIT_STALE_S, bounds=refit_bounds(body or {}))


def _ask(path, stale, **more):
    """A request recorded in the state file at path (state "requested") unless one is waiting or running and not stale
    (stale: {state: seconds}); returns the state."""
    with _refit_lock:
        try:
            with open(path, encoding="utf-8") as fh:
                cur = json.load(fh)
        except (OSError, ValueError):
            cur = {}
        at = cur.get("started_at" if cur.get("state") == "running" else "requested_at")
        if cur.get("state") in stale and at:
            try:
                if (datetime.now().astimezone() - datetime.fromisoformat(at)).total_seconds() < stale[cur["state"]]:
                    return dict(cur, already=True)
            except ValueError:
                pass
        new = {"state": "requested", "requested_at": datetime.now().astimezone().isoformat(timespec="seconds"), **more,
               "previous": {k: cur.get(k) for k in ("state", "finished_at", "machine") if cur.get(k)} or None}
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f"{path}.{threading.get_ident()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(new, f, indent=1)
        os.replace(tmp, path)
        return new


# The Deviation and Equipment deviation tabs are made only when asked for from their pages (owner, 2026-12-06: "deviations
# and equipments page we only refresh if i click it and request it"; the Deviation tab took ~200 s of every hourly
# refresh on the server). The pages' button records the request here; writing the request file starts the job on this
# machine (deploy/setup_refresh_server.py: mm-refresh-tabs.path watches it, research/lean/refresh.py --tabs runs under
# the hourly refresh's lock and caps and sets "running", then "done" or "failed" in the state file).
TABS_DIR = os.path.join(ROOT, "tabs_refresh")
TABS_STATE, TABS_REQUEST = os.path.join(TABS_DIR, "state.json"), os.path.join(TABS_DIR, "request")
TABS_STALE_S = {"requested": 3600, "running": 3600}   # (a request waits for a running hourly refresh; a run takes minutes)


def ask_tabs():
    """The pages' Refresh: the request recorded and the job started, unless one is waiting or running. Returns the state."""
    s = _ask(TABS_STATE, TABS_STALE_S)
    if not s.get("already"):
        with open(TABS_REQUEST, "w", encoding="utf-8") as fh:
            fh.write(s["requested_at"])
    return s
EQUIP_DEVIATION_PAGE = os.path.join(CODE, "review", "equip_deviation.html")


def backtest_file(key, folder=BACKTEST):
    """An item's series file for its key (an item_id, or a stat-bucketed '1442004|+'), as export_web.item_file
    names it; None for anything else (so no other path can be asked for)."""
    m = re.fullmatch(r"(\d{1,9})(?:\|([-0+]))?", key or "")
    if not m:
        return None
    return os.path.join(folder, "item", m.group(1) + ({"-": "_m", "0": "_0", "+": "_p"}[m.group(2)] if m.group(2) else "") + ".json")


def capture_roots():
    """Folders holding screenshots: this PC's captures/, and on the central server each scraping
    machine's copy (images/<machine>/captures/)."""
    return [os.path.abspath(p) for p in [CAPTURES] + sorted(glob.glob(os.path.join(ROOT, "images", "*", "captures")))]


def stamp(path):
    """Time of day a capture was saved, from its file name (HHMMSS_...)."""
    m = re.match(r"(\d{6})_", os.path.basename(path))
    return m.group(1) if m else None


def hhmmss(iso):
    return datetime.fromisoformat(iso).strftime("%H%M%S")


def rel(path):
    return os.path.relpath(path, ROOT).replace("\\", "/") if path and os.path.exists(path) else None


# Feedback is keyed by what was reviewed, named the same on every PC and on the central server: row ids
# are each machine's own (desk1's crawl 15 is channel 1 room 1, desk2's is room 2) and sale ids change on
# every sales rebuild, so notes keyed by them showed on the wrong room (2026-10-09). Older keys ("crawl12",
# scan, sale and listing ids): review/migrate_feedback_keys.py.
def room_key(channel, room, started_at):
    return f"ch{channel}-fm{room}-{started_at}"


def scan_key(channel, room, scanned_at, seller):
    return f"ch{channel}-fm{room}-{scanned_at}-{seller}"


def listing_key(channel, room, scanned_at, seller, position):
    return f"{scan_key(channel, room, scanned_at, seller)}-slot{'?' if position is None else position + 1}"


def sale_key(kind, channel, room, seen_at, seller, position):
    """A sale: its kind and the listing that showed it sold (a rebuild that changes its kind is a new sale)."""
    return f"{kind}-{listing_key(channel, room, seen_at, seller, position)}"


def crawl_roots(db, crawl):
    """The screenshot folders a crawl's pictures can be in: on the central server only the copy of the
    machine that ran it (the crawl's machine), else every machine's: with two PCs in the same room on the same day, the
    other PC's room picture was shown (audit 2026-10-09)."""
    if crawl is not None and "machine" in crawl.keys() and crawl["machine"]:
        return [os.path.abspath(os.path.join(ROOT, "images", crawl["machine"], "captures"))]
    return capture_roots()


def room_image(crawl, clean=False, roots=None):
    """The room screenshot a crawl saved just before it started visiting shops: marked (every shop it found
    circled and numbered, for the Rooms tab) or, with clean, as the game showed it (for one shop's detail,
    where the page circles only that shop; the marked one if there's no clean one, before 2026-10-09).
    roots: where to look (crawl_roots), else every screenshot folder."""
    if crawl is None:
        return None
    start = hhmmss(crawl["started_at"])
    folder = os.path.join(crawl["started_at"][:10], f"ch{crawl['channel']}-fm{crawl['room']}")
    for kind in (("_room_raw", "_room") if clean else ("_room",)):
        shots = sorted((p for root in (roots or capture_roots())
                        for ext in (".png", ".jpg")   # (.jpg: as uploaded to the server)
                        for p in glob.glob(os.path.join(root, folder, f"*{kind}{ext}"))
                        if stamp(p) and stamp(p) <= start), key=stamp)
        if shots:
            return rel(shots[-1])
    return None


def latest_crawls(db, channel):
    """Each room's visit on this channel, in the order they ran: its latest complete crawl, as for the
    offers (schema.py: the owner's decision of 2026-10-09; a crawl that found no shop doesn't count). By
    visit time, not id (the central server numbers crawls as they arrive; julianday because each PC writes
    its own UTC offset). A room with no complete crawl: its latest one that stopped early, else one still
    running (or killed); one whose channel was shown wrong (channel_confirmed = 0) only if there's no other."""
    return db.execute(
        "SELECT * FROM (SELECT c.*, ROW_NUMBER() OVER (PARTITION BY room ORDER BY channel_confirmed IS 0, "
        "finished_all IS NOT 1, finished_at IS NULL, julianday(started_at) DESC, id DESC) AS n "
        "FROM crawls c WHERE channel = ?) WHERE n = 1 ORDER BY julianday(started_at), id", (channel,)).fetchall()


def rooms(db, channel):
    return [{"crawl_id": c["id"], "channel": c["channel"], "room": c["room"], "started_at": c["started_at"],
             "fb_key": room_key(c["channel"], c["room"], c["started_at"]),
             "shops_found": c["shops_found"], "shops_logged": c["shops_logged"],
             "shops_failed": c["shops_failed"], "finished_all": c["finished_all"],
             # the shops the game server listed in the room (packet_shop, 2026-11-15; NULL without its recording):
             # full ones the crawl couldn't open too, so more than shops_found means signs it didn't find
             "server_shop_count": c["server_shop_count"] if "server_shop_count" in c.keys() else None,
             # shops not opened because the PC had read them before (owner, 2026-11-15)
             "shops_known": c["shops_known"] if "shops_known" in c.keys() else None,
             "image": room_image(c, roots=crawl_roots(db, c))} for c in latest_crawls(db, channel)]


OFFER_COLUMNS = "slot, item_name, quantity, bundle_size, price, price_each, last_checked, last_visit_unopened, last_visit_outcome"


SCAN_OFFERS = True   # /api/scan with the seller's current offers (review.html); the public page (central_server) shows
                     # none, and working them out (the current_offers view) took ~0.8 s of each 0.85 s request there


def scan_detail(db, scan_id, offers=None, history=True):
    """Everything recorded from one scan, with the screenshots it came from. offers: every current offer
    by lower-case seller, when already looked up (for many scans at once). history: each listing with a serial gets
    its copy's other listings (serial_history; off for many scans at once: a lookup per listing)."""
    s = db.execute("SELECT * FROM scans WHERE id = ?", (scan_id,)).fetchone()
    if s is None:
        return None
    # (upgrade_slots: the item's scroll slots, for "n failed"; a game_items made without it gives NULL)
    slots = "g.upgrade_slots" if "upgrade_slots" in {r[1] for r in db.execute("PRAGMA table_info(game_items)")} else "NULL"
    listings = [dict(r) for r in db.execute(
        f"SELECT l.*, g.category, g.is_cash, {slots} AS upgrade_slots FROM listings l LEFT JOIN game_items g ON g.item_id = l.item_id "
        "WHERE scan_id = ? ORDER BY position", (scan_id,))]
    for it in listings:
        it["stats"] = json.loads(it["stats"]) if it["stats"] else None
    # The same physical copy elsewhere (2026-11-15: the game server's serial stays with a copy across shops): its other
    # listings, oldest first, so the page can say where this copy was seen before (or after).
    serials = sorted({it["serial"] for it in listings if it.get("serial")}) if history else []
    seen = {}
    if serials:
        for r in db.execute(
                "SELECT l.serial, l.item_id, s.id AS scan_id, s.seller, s.channel, s.room, s.scanned_at, l.price, l.bundle_size, "
                f"l.quantity, l.sold FROM listings l JOIN scans s ON s.id = l.scan_id WHERE l.serial IN ({','.join('?' * len(serials))}) "
                "AND l.scan_id != ? ORDER BY julianday(s.scanned_at), s.id", (*serials, scan_id)):
            seen.setdefault((r["serial"], r["item_id"]), []).append({k: r[k] for k in r.keys() if k not in ("serial", "item_id")})
    for it in listings:
        if it.get("serial") and history:   # (the same item too: a new character's starter set shares one serial)
            it["serial_history"] = seen.get((it["serial"], it["item_id"]), [])
    sales = [dict(r) for r in db.execute(
        "SELECT kind, item_name, quantity, quantity_assumed, unit_price, bundle_size, mesos, name_verified, "
        f"price_verified, item_id_verified, stats, stats_checked, {sale_flags(db, '')}, sold_after, seen_at "
        "FROM sales WHERE scan_id = ? ORDER BY id", (scan_id,))]
    if offers is None:
        offers = [dict(r) for r in db.execute(
            f"SELECT {OFFER_COLUMNS} FROM current_offers WHERE seller = ? COLLATE NOCASE ORDER BY slot", (s["seller"],))]
    else:
        offers = offers.get((s["seller"] or "").lower(), [])
    # Tooltips hovered during this scan: saved in the room's tooltips folder between its start and end.
    folder = os.path.join(os.path.dirname(s["image_path"] or ""), "tooltips")
    start, end = hhmmss(s["started_at"]) if s["started_at"] else "000000", hhmmss(s["scanned_at"])
    tooltips = [rel(p) for p in sorted(glob.glob(os.path.join(folder, "*.png"))) if start <= (stamp(p) or "") <= end]
    crawl = db.execute("SELECT * FROM crawls WHERE id = ?", (s["crawl_id"],)).fetchone() if s["crawl_id"] else None
    return {"scan_id": s["id"], "fb_key": scan_key(s["channel"], s["room"], s["scanned_at"], s["seller"]),
            "seller": s["seller"], "seller_checked": s["seller_checked"],
            "shop_title": s["shop_title"], "title_checked": s["title_checked"], "room": s["room"],
            "channel": s["channel"], "scanned_at": s["scanned_at"], "session_note": s["session_note"],
            # 'server': read from the game server's data (its one screenshot holds only the first rows), else NULL
            "source": s["source"] if "source" in s.keys() else None,
            "seller_id": s["seller_id"] if "seller_id" in s.keys() else None,
            "complete": s["complete"], "rows_image": rel(s["image_path"]), "title_image": rel(s["title_image"]),
            "seller_image": rel(s["seller_image"]), "tooltips": tooltips,
            "room_image": room_image(crawl, clean=True, roots=crawl_roots(db, crawl)),   # only this shop circled (by the page)
            "sign": [s["sign_x"], s["sign_y"]] if s["sign_x"] is not None else None,
            "listings": listings, "sales": sales, "offers": offers}


def safe(v):
    """How capture file names spell a seller or item (shop_reader.capture_path)."""
    return re.sub(r"[^\w-]+", "_", str(v)).strip("_")[:60].lower()


def item_tooltips(channel, room, seller, item):
    """Every tooltip ever saved for this seller's item in this room (any day): an unchanged listing re-uses
    its stats without hovering again, so its tooltip can be from an earlier visit. Matched on the file
    name, which has the name as read then (possibly cut short), so a prefix either way counts."""
    head, want, found = safe(seller) + "_", safe(item), []
    for path in (p for root in capture_roots() for p in glob.glob(os.path.join(root, "*", f"ch{channel}-fm{room}", "tooltips", "*.png"))):
        # drop "HHMMSS_" (and since 2026-10-09 "mmmms_slotN_"), a "-2" for a second file and ".png"; a
        # tooltip saved as "_OTHER" showed another item than the row: not this item's
        if os.path.basename(path).endswith("_OTHER.png"):
            continue
        name = re.sub(r"-\d+$", "", re.sub(r"^\d{6}_(\d{3}ms_slot\d+_)?", "", os.path.basename(path)[:-4])).lower()
        tag = name[len(head):] if name.startswith(head) else None
        if tag and (want.startswith(tag) or tag.startswith(want)):
            found.append(path)
    return [rel(p) for p in sorted(found, key=lambda p: (p.split(os.sep)[-4], os.path.basename(p)))]


def shops(db, channel):
    crawl_ids = [c["id"] for c in latest_crawls(db, channel)]
    if not crawl_ids:
        return []
    q = ",".join("?" * len(crawl_ids))
    offers = {}   # the offers view is worked out whole: once, not once per shop
    for r in db.execute(f"SELECT seller, {OFFER_COLUMNS} FROM current_offers ORDER BY slot"):
        offers.setdefault(r["seller"].lower(), []).append({k: r[k] for k in r.keys() if k != "seller"})
    return [scan_detail(db, sid, offers, history=False) for (sid,) in db.execute(
        f"SELECT id FROM scans WHERE crawl_id IN ({q}) ORDER BY julianday(scanned_at), id", crawl_ids).fetchall()]


def sale_flags(db, prefix):
    """seller_verified, title_verified as SELECT columns: NULL (shown as not verified) on a PC whose sales
    table is still of the older layout (the scraper remakes it when it starts; this page may run first)."""
    have = {r[1] for r in db.execute("PRAGMA table_info(sales)")}
    return ", ".join(f"{prefix}{c}" if c in have else f"NULL AS {c}" for c in ("seller_verified", "title_verified"))


# What the game server's data adds to a listing (packet_shop, 2026-11-15; NULL for screen readings).
SERVER_LISTING_COLUMNS = ("listed_quantity", "serial", "upgrades", "expires_at", "tag", "pet_name", "pet_level")


def sales_list(db):
    return list(sales_rows(db))


def sales_rows(db):
    """/api/sales's rows one at a time (lists_cache streams them: the whole list at once took ~1 GB)."""
    return (dict(r, fb_key=sale_key(r["kind"], r["channel"], r["room"], r["seen_at"], r["seller"], r["pos"]))
            for r in db.execute(_sales_select(db)))


def _sales_select(db, where="", extra=""):
    """The Sales list's SELECT: every sale, or those `where` picks, with `extra` columns after the list's own."""
    return (
        "SELECT s.id, s.kind, s.item_name, s.quantity, s.quantity_assumed, s.unit_price, s.bundle_size, s.mesos, "
        "1.0 * s.unit_price / s.bundle_size AS price_each, s.seller, s.shop_title, s.channel, s.room, "
        "s.sold_after, s.seen_at, s.name_verified, s.price_verified, s.is_cash, s.category, s.stats, "
        f"s.stats_checked, s.item_id, s.item_id_verified, {sale_flags(db, 's.')}, "
        "s.scan_id, s.prev_scan_id, l.position AS pos, pl.position AS prev_pos, "
        # the game server's data (2026-11-15), from the listing seen sold (sales.py copies most of it too; read here so
        # sales of the older layout have it): the same copy, the same shop
        + ", ".join(f"COALESCE(l.{c}, pl.{c}) AS {c}" for c in SERVER_LISTING_COLUMNS) + ", sc.source" + extra + " "
        "FROM sales s LEFT JOIN listings l ON l.id = s.listing_id LEFT JOIN listings pl ON pl.id = s.prev_listing_id "
        "LEFT JOIN scans sc ON sc.id = s.scan_id " + where + " "
        "ORDER BY julianday(s.seen_at) DESC, s.id DESC")


def quotes_list(db, previous=False):
    """Current offers, or (previous) what sellers offered before where they're not current any more."""
    return list(quotes_rows(db, previous))


def quotes_rows(db, previous=False):
    rows = db.execute(
        "SELECT listing_id, scan_id, item_name, quantity, bundle_size, price, price_each, channel, room, seller, "
        "shop_title, last_checked, slot - 1 AS pos, category, is_cash, stats, name_checked, price_checked, stats_checked, "
        "item_id, item_id_checked, seller_checked, title_checked, "
        "last_visit_unopened, last_visit_outcome, room_visit_complete, room_visited_at, "
        + ", ".join(SERVER_LISTING_COLUMNS) + ", source, seller_id"
        + (", last_seen, reason FROM previous_offers" if previous else " FROM current_offers"))
    return (dict(r, fb_key=listing_key(r["channel"], r["room"], r["last_checked"], r["seller"], r["pos"])) for r in rows)


# The Sales and Quotes tabs' lists, made ahead and kept gzipped (owner, 2026-11-17: "taking a while to load"). Made
# on each request they took 11 s (sales), 38 s (quotes) and 55 s (previously quoted, which also ran the server out of
# its 2 GB and got it killed). Now the lists are made ahead and a request gets the ready copy at once. Remade every 5 min
# while in use (and for 6 h after every restart) they kept the server's disk ~90% busy (central.db is bigger than its
# RAM) and the hourly refresh 2-3x slower (2026-11-29), so (owner, 2026-11-29: "lets do sales and quotes every 1 hour
# and no 5 min mode ... prev-quoted list only built when someone opens it"): Sales and Quotes are remade once an hour in
# the background; Previously quoted only when its tab asks for it. Each list also has a head: the rows its tab shows
# first, a few hundred, so a tab opens at once; the whole list is fetched when the page needs more (owner, 2026-11-23:
# "i mainly care about seeing the latest sales or highest sales when i go in ... when i click see more it takes longer"). The whole Sales list as
# objects was 585 MB of JSON, over the 537 MB a string can be in Chrome: rows go as lists of values, under "cols".
LISTS_ON = os.environ.get("MARKET_LISTS") == "on"   # the Sales and Quotes tabs (owner, 2026-12-06: "i want to phase out
# sales and quotes tab. just hide those for now. so i can bring it back if i want them. but i don't see the need to
# constantly re-update those"): off, their buttons are hidden on every page (data-lists), "/" opens the Fair price tab,
# /sales and their data answer 404, nothing makes them ahead, and central.db keeps no change log for them
# (central_server.ensure_web_changes). Back: MARKET_LISTS=on in market.service's environment, and the pages'
# data-lists buttons un-hidden; the Sales store then fills itself from every sale once.
WARM = ("sales", "quotes") if LISTS_ON else ()   # made ahead in the background
LIST_WARM_S = 3600        # ... remade this often; a visit never waits for one (only for the first, after a start)
LIST_MAX_AGE_S = 1800     # Previously quoted: made when asked for, if it has no copy or its copy is older than this
# Each list is also saved as it's made, and a restart takes the saved copy while it's young enough: before, every restart
# made Sales and Quotes again (~5 min of reading all of central.db; owner, 2026-11-29: "why are we doing alot of the
# same work over again ... make sure that doesn't happen again")
LIST_DIR = os.path.join(os.path.dirname(os.path.abspath(DB_PATH)), "web_lists")
HEAD_ROWS = 200           # = market.html's PAGE_ROWS
# The Sales orders a head answers exactly (the page's own order: the column, then cheapest each, then the list's order):
# when you come in (latest first) and the highest prices first
HEAD_SORTS = ("seen_at", "price_each", "unit_price")
_lists = {}               # "sales" / "quotes" / "previous" -> {"gz", "head", "at"}
_lists_lock = threading.Lock()   # one build at a time: each takes up to a minute of the server's 2 CPUs


def _ms(iso):
    """A time as the page's Date.parse sees it (NaN for none: never earlier or later, as in the page)."""
    return datetime.fromisoformat(iso).timestamp() if iso else math.nan


class _Head:
    """The rows a tab shows first, gathered while the whole list is written. Sales: the first HEAD_ROWS in each of
    HEAD_SORTS, high to low. Quotes: every item's cheapest offer (the tab's "Cheapest per item", in any order), with
    how many offers the item has. In the list's own order, which the page's sort keeps for ties."""

    def __init__(self, key):
        self.sales = key == "sales"
        self.tops = {k: [] for k in HEAD_SORTS} if self.sales else None
        self.best, self.offers, self.cats = {}, {}, set()

    def add(self, i, r, v):
        self.cats.add(r["category"])
        pe = r["price_each"]
        if self.sales:
            for k, top in self.tops.items():
                x = _ms(r[k]) if k == "seen_at" else r[k]
                blank = x is None or x != x
                # the page's order is (blank last, x high to low, cheapest each, the list's order): kept negated, so
                # the heap's top is the row that would leave first
                neg = (-blank, 0 if blank else x, -(pe or 0), -i)
                if len(top) < HEAD_ROWS:
                    heapq.heappush(top, (neg, i, v))
                elif neg > top[0][0]:
                    heapq.heapreplace(top, (neg, i, v))
            return
        # as the page: the lowest price each; of the offers at it, the first checked most recently. A row without a
        # price makes the page's lowest 0, which no offer has: its item has no cheapest
        name = r["item_name"]
        self.offers[name] = self.offers.get(name, 0) + 1
        b = self.best.get(name)
        if pe is None or (b is not None and b[0] is None):
            self.best[name] = (None, 0, 0, None)
        elif b is None or pe < b[0]:
            self.best[name] = (pe, _ms(r["last_checked"]), i, v)   # (i: where the page first meets this price)
        elif pe == b[0] and _ms(r["last_checked"]) > b[1]:
            self.best[name] = (pe, _ms(r["last_checked"]), b[2], v)

    def json(self, cols, total):
        if self.sales:
            rows = [json.loads(v) if isinstance(v, str) else v   # (a row from the Sales store: its JSON text)
                    for _, v in sorted({i: v for top in self.tops.values() for _, i, v in top}.items())]
        else:
            rows = [v + [self.offers[n]] for n, (pe, _, _, v) in sorted(self.best.items(), key=lambda x: x[1][2])
                    if pe is not None]
            cols = cols + ["n_offers"]
        cats = sorted(self.cats, key=lambda c: (c is None, str(c)))
        return json.dumps({"cols": cols, "rows": rows, "total": total, "cats": cats, "head": True}).encode()


def list_gz(db, key):
    """A tab's list as gzipped JSON {"cols", "rows": [[values], ...], "total"}, written row by row (only the compressed
    copy is held: 33 MB for the 415 MB of previously quoted), and its head (_Head), gzipped. Sales from its store, kept
    up to date by the database's change log, where it keeps one (the central server: sales_store)."""
    if key == "sales":
        got = sales_store(db)
        if got is not None:
            return got
    return _list_gz_whole(db, key)


def _list_gz_whole(db, key):
    """list_gz made from every row of the database."""
    rows = sales_rows(db) if key == "sales" else quotes_rows(db, key == "previous")
    head, cols, n = _Head(key), None, 0
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=5, mtime=0) as gz:
        for n, r in enumerate(rows, 1):
            if cols is None:
                cols = list(r)
                gz.write(b'{"cols": ' + json.dumps(cols).encode() + b', "rows": [')
            v = [r[c] for c in cols]
            gz.write((b"," if n > 1 else b"") + json.dumps(v).encode())
            head.add(n, r, v)
        if cols is None:
            cols = []
            gz.write(b'{"cols": [], "rows": [')
        gz.write(b'], "total": %d}' % n)
    return buf.getvalue(), gzip.compress(head.json(cols, n), 5, mtime=0)


# The Sales list kept up to date by what changed, not made again from every sale each hour (owner, 2026-11-29: "you
# should be building them smartly an only updating with the new information added since last rebuild"). Made whole, its
# 1.2 million sales each looked up their two listings and scan: random reads of central.db, bigger than the server's
# RAM, 5-10 min an hour. The central server's database logs every row that can change a sale's line (web_changes, filled
# by triggers: central_server.WEB_CHANGES): a sale added, changed or deleted (a late scan works the ones after it out
# again under new ids), a listing or scan added, deleted, or changed in a column the list shows. Each build reads the
# log since the last, takes those sales out of the store (LIST_DIR/sales_rows.db, each sale's line as the list writes
# it, in the list's order) and reads them again; a log too long (new sales rules worked everything out again), a log
# started over or a list of other columns fills the store from every sale. Once a day the list is also made whole in the
# same moment of the database and compared: a difference is printed and the store filled again from every sale.
SALES_TRIGGERS = ("web_sales_ins", "web_sales_upd", "web_sales_del", "web_listings_ins", "web_listings_upd",
                  "web_listings_del", "web_scans_ins", "web_scans_upd", "web_scans_del")
STORE_FULL_CHANGES = 200_000   # more changes than this: the store filled from every sale (about as quick)
STORE_CHECK_S = 86400          # the store compared with a whole build this often
STORE_IN = 500                 # ids per IN (...) lookup
STORE_SCHEMA = """
    CREATE TABLE IF NOT EXISTS rows (
        nul INTEGER NOT NULL, njd REAL NOT NULL, nid INTEGER NOT NULL,   -- the list's order: seen_at's julianday
        id INTEGER NOT NULL, l INTEGER, pl INTEGER, scan INTEGER,        -- (none last), then id, both high to low
        category, price_each, seen_at, unit_price, v TEXT NOT NULL,      -- what _Head reads; v: the line as written
        PRIMARY KEY (nul, njd, nid)) WITHOUT ROWID;
    CREATE UNIQUE INDEX IF NOT EXISTS rows_id ON rows(id);
    CREATE INDEX IF NOT EXISTS rows_l ON rows(l);
    CREATE INDEX IF NOT EXISTS rows_pl ON rows(pl);
    CREATE INDEX IF NOT EXISTS rows_scan ON rows(scan);
    CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v);
"""
_STORE_EXTRA = ", s.listing_id AS _l, s.prev_listing_id AS _pl, julianday(s.seen_at) AS _jd"


def sales_store_path():
    return os.path.join(LIST_DIR, "sales_rows.db")


def _store_add(store, db, cols, where="", params=()):
    """Read the sales `where` picks from the database into the store, each as its line of the list."""
    batch = []
    for r in db.execute(_sales_select(db, where, _STORE_EXTRA), params):
        d = dict(r)
        lid, plid, jd = d.pop("_l"), d.pop("_pl"), d.pop("_jd")
        d["fb_key"] = sale_key(d["kind"], d["channel"], d["room"], d["seen_at"], d["seller"], d["pos"])
        batch.append((int(jd is None), 0.0 if jd is None else -jd, -d["id"], d["id"], lid, plid, d["scan_id"],
                      d["category"], d["price_each"], d["seen_at"], d["unit_price"], json.dumps([d[c] for c in cols])))
        if len(batch) >= 5000:
            store.executemany("INSERT INTO rows VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", batch)
            batch = []
    store.executemany("INSERT INTO rows VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", batch)


def _store_changed(db, store, last, top):
    """The ids of the sales whose lines the changes last < id <= top can have changed; None: every sale (a rebuild)."""
    ids, by = set(), {"l": [], "c": []}
    for tbl, row_id in db.execute("SELECT tbl, row_id FROM web_changes WHERE id > ? AND id <= ?", (last, top)):
        if tbl == "*":
            return None
        (ids.add(row_id) if tbl == "s" else by[tbl].append(row_id))
    for tbl, cols in (("l", ("l", "pl")), ("c", ("scan",))):
        some = sorted(set(by[tbl]))
        for i in range(0, len(some), STORE_IN):
            part = some[i:i + STORE_IN]
            marks = ",".join("?" * len(part))
            for col in cols:
                ids.update(r[0] for r in store.execute(f"SELECT id FROM rows WHERE {col} IN ({marks})", part))
    return sorted(ids)


def _store_write(store, cols):
    """The list and its head from the store, as _list_gz_whole writes them."""
    head, n = _Head("sales"), 0
    if store.execute("SELECT 1 FROM rows LIMIT 1").fetchone() is None:
        cols = []
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", compresslevel=5, mtime=0) as gz:
        gz.write(b'{"cols": ' + json.dumps(cols).encode() + b', "rows": [')
        for n, (cat, pe, seen, up, v) in enumerate(store.execute(
                "SELECT category, price_each, seen_at, unit_price, v FROM rows ORDER BY nul, njd, nid"), 1):
            gz.write((b"," if n > 1 else b"") + v.encode())
            head.add(n, {"category": cat, "price_each": pe, "seen_at": seen, "unit_price": up}, v)
        gz.write(b'], "total": %d}' % n)
    return buf.getvalue(), gzip.compress(head.json(cols, n), 5, mtime=0)


def _same_gz(a, b):
    """Two gzipped lists hold the same bytes (read a MB at a time: the whole Sales list is ~600 MB)."""
    fa, fb = gzip.GzipFile(fileobj=io.BytesIO(a)), gzip.GzipFile(fileobj=io.BytesIO(b))
    while True:
        x, y = fa.read(1 << 20), fb.read(1 << 20)
        if x != y:
            return False
        if not x:
            return True


def sales_store(db, check_s=None):
    """The Sales list (as list_gz) from its store, brought up to date first; None where the database keeps no change
    log (a PC's market.db) or misses one of its triggers (then the store is filled again once they're back)."""
    have = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'trigger')")}
    os.makedirs(LIST_DIR, exist_ok=True)
    store = sqlite3.connect(sales_store_path())
    try:
        store.executescript(STORE_SCHEMA)
        if "web_changes" not in have or not have.issuperset(SALES_TRIGGERS):
            store.execute("DELETE FROM meta")
            store.commit()
            return None
        db.execute("BEGIN")   # (one moment of the database: the log and the sales as they were then)
        try:
            cols = [c[0] for c in db.execute(_sales_select(db, "WHERE 0")).description] + ["fb_key"]
            meta = dict(store.execute("SELECT k, v FROM meta"))
            top = db.execute("SELECT max(id) FROM web_changes").fetchone()[0] or 0
            last = meta.get("last_change")
            ids = None
            if meta.get("cols") == json.dumps(cols) and last is not None and 0 <= top - last <= STORE_FULL_CHANGES:
                ids = _store_changed(db, store, last, top)
            if ids is None:
                store.execute("DELETE FROM rows")
                _store_add(store, db, cols)
                meta["checked"] = time.time()   # (filled by the whole build's own query: nothing to compare)
                store.execute("INSERT OR REPLACE INTO meta VALUES ('checked', ?)", (meta["checked"],))
            else:
                for i in range(0, len(ids), STORE_IN):
                    part = ids[i:i + STORE_IN]
                    marks = ",".join("?" * len(part))
                    store.execute(f"DELETE FROM rows WHERE id IN ({marks})", part)
                    _store_add(store, db, cols, f"WHERE s.id IN ({marks})", part)
            store.executemany("INSERT OR REPLACE INTO meta VALUES (?, ?)",
                              [("cols", json.dumps(cols)), ("last_change", top)])
            store.commit()
            got = _store_write(store, cols)
            if time.time() - (meta.get("checked") or 0) >= (STORE_CHECK_S if check_s is None else check_s):
                whole = _list_gz_whole(db, "sales")
                if _same_gz(got[0], whole[0]) and _same_gz(got[1], whole[1]):
                    store.execute("INSERT OR REPLACE INTO meta VALUES ('checked', ?)", (time.time(),))
                else:
                    print("sales list: the store differs from a whole build; filled again from every sale", flush=True)
                    store.execute("DELETE FROM meta")
                    got = whole
                store.commit()
            return got
        finally:
            db.execute("END") if db.in_transaction else None
    finally:
        store.close()


def _saved(key):
    """The list as its last build saved it: (gz, head, its age in seconds), or None."""
    path = os.path.join(LIST_DIR, key)
    try:
        whole, head = os.path.getmtime(path + ".gz"), os.path.getmtime(path + ".head.gz")
        if not 0 <= whole - head < 60:   # (not saved by the same build: a save cut short between the two)
            return None
        with open(path + ".gz", "rb") as f, open(path + ".head.gz", "rb") as h:
            return f.read(), h.read(), max(0.0, time.time() - whole)
    except OSError:
        return None


def _save(key, gz, head):
    path = os.path.join(LIST_DIR, key)
    try:
        os.makedirs(LIST_DIR, exist_ok=True)
        for p, data in ((path + ".head.gz", head), (path + ".gz", gz)):   # (the whole list last: its time is the copy's)
            tmp = f"{p}.{os.getpid()}.tmp"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, p)
    except OSError as e:   # (only the next restart makes it again)
        print(f"list {key} not saved: {e}", flush=True)


def refresh_list(key, max_age):
    """Remake a list unless it's at most max_age seconds old (another request or the thread may just have made it, or
    it was saved before a restart)."""
    with _lists_lock:
        c = _lists.setdefault(key, {"gz": None, "head": None, "at": None})
        if c["gz"] is None and (saved := _saved(key)) and saved[2] <= max_age:
            c["gz"], c["head"], c["at"] = saved[0], saved[1], time.monotonic() - saved[2]
        if c["gz"] is not None and time.monotonic() - c["at"] <= max_age:
            return
        start = time.monotonic()
        db = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
        db.row_factory = sqlite3.Row
        try:
            (c["gz"], c["head"]), c["at"] = list_gz(db, key), start
        finally:
            db.close()
        _save(key, c["gz"], c["head"])


def cached_list(key, head=False):
    c = _lists.setdefault(key, {"gz": None, "head": None, "at": None})
    if c["gz"] is None or (key not in WARM and time.monotonic() - c["at"] > LIST_MAX_AGE_S):
        refresh_list(key, LIST_MAX_AGE_S)
    return c["head" if head else "gz"]


def keep_lists_fresh(warm=WARM):
    """The background thread: makes the warm lists at start, then again each one LIST_WARM_S after its last."""
    while True:
        for key in warm:
            try:
                refresh_list(key, LIST_WARM_S)
            except Exception as e:   # (a bad moment in the database: tried again next round; a request still works)
                print(f"list {key}: {type(e).__name__}: {e}", flush=True)
        time.sleep(30)


class Handler(BaseHTTPRequestHandler):
    channel = 1

    def send(self, body, ctype="application/json", code=200, cache="no-store", gzipped=False):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        if gzipped and "gzip" not in self.headers.get("Accept-Encoding", ""):
            data, gzipped = gzip.decompress(data), False   # (every browser takes gzip; this is for scripts)
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        if gzipped:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(data)

    def authorized(self):
        """True if no password is set, or the request carries it; otherwise asks for it."""
        if not PASSWORD:
            return True
        auth = self.headers.get("Authorization", "")
        if auth.startswith("Basic "):
            try:
                if base64.b64decode(auth[6:]).decode().partition(":")[2] == PASSWORD:
                    return True
            except ValueError:
                pass
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="Maple market"')
        self.send_header("Content-Length", "0")
        self.end_headers()
        return False

    def do_GET(self):
        if not self.authorized():
            return
        url = urlparse(self.path)
        query = parse_qs(url.query)
        db = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
        db.row_factory = sqlite3.Row
        try:   # closed after each request: they were left open (audit 2026-10-09)
            self.answer(url, query, db)
        finally:
            db.close()

    def answer(self, url, query, db):
        if url.path in ("/", "/sales") and not LISTS_ON:
            if url.path == "/sales":
                return self.send({"error": "the Sales and Quotes tabs are off (review_server.LISTS_ON)"}, code=404)
            self.send_response(302)   # (the site opens on the Fair price tab while Sales and Quotes are off)
            self.send_header("Location", "/fair")
            self.end_headers()
        elif url.path in ("/", "/sales"):
            self.send(open(PAGE, "rb").read(), "text/html; charset=utf-8")
        elif url.path in ("/api/sales", "/api/quotes") and not LISTS_ON:
            self.send({"error": "the Sales and Quotes tabs are off (review_server.LISTS_ON)"}, code=404)
        elif url.path == "/api/data":
            ch = int(query.get("channel", [self.channel])[0])
            channels = [c for (c,) in db.execute("SELECT DISTINCT channel FROM crawls WHERE channel IS NOT NULL ORDER BY channel")]
            self.send({"channel": ch, "channels": channels, "rooms": rooms(db, ch), "shops": shops(db, ch)})
        elif url.path == "/api/sales":
            self.send(cached_list("sales", "head" in query), gzipped=True)   # ?head=1: the rows shown first
        elif url.path == "/api/quotes":   # ?set=previous: previously quoted
            self.send(cached_list("previous" if query.get("set", [""])[0] == "previous" else "quotes", "head" in query),
                      gzipped=True)
        elif url.path == "/api/scan":
            d = scan_detail(db, int(query.get("id", ["0"])[0]), offers=None if SCAN_OFFERS else {})
            if d and "item" in query:
                d["item_tooltips"] = item_tooltips(d["channel"], d["room"], d["seller"], query["item"][0])
            self.send(d)
        elif url.path == "/api/feedback":
            self.send(json.load(open(FEEDBACK, encoding="utf-8")) if os.path.exists(FEEDBACK) else {})
        elif url.path in ("/backtest", "/scalp", "/factors"):
            # (retired, owner 2026-10-13: "i don't use that anymore only use fair price now"; the Factors tab, owner
            # 2026-11-21: "remove the factors tab. we don't use that anymore")
            self.send_response(302)
            self.send_header("Location", "/fair")
            self.end_headers()
        elif url.path in ("/fair", "/spots", "/deviation", "/equip-deviation"):
            page = {"/fair": FAIR_PAGE, "/spots": SPOTS_PAGE, "/deviation": DEVIATION_PAGE,
                    "/equip-deviation": EQUIP_DEVIATION_PAGE}[url.path]
            self.send(open(page, "rb").read(), "text/html; charset=utf-8")
        elif url.path in ("/chart.js", "/colfilter.js", "/tabsrefresh.js"):
            path = {"/chart.js": CHART_JS, "/colfilter.js": COLFILTER_JS}.get(url.path, TABSREFRESH_JS)
            self.send(open(path, "rb").read(), "text/javascript; charset=utf-8")
        elif url.path in ("/api/fair/items", "/api/fair/item"):   # as exported (JSON)
            folder = FAIR
            path = os.path.join(folder, "items.json") if url.path.endswith("items") else backtest_file(query.get("key", [""])[0], folder)
            data = None
            # (?days=N: only what a chart of the last N days needs, fair_item.trim; owner, 2026-12-02: the tab opens on 7
            #  days "so less history is loaded each time")
            try:
                days = float(query.get("days", [""])[0] or 0) or None
            except ValueError:
                days = None
            if days is not None and not (math.isfinite(days) and days > 0):   # (nan, inf, negative: the whole item)
                days = None
            if path and url.path.endswith("item") and os.path.isdir(os.path.join(folder, "hist")):
                # (the lean refresh's files, research/lean/fair.py: an item's history file and its recent rows, put
                #  together here as the one file export_fair.py wrote)
                got = fair_item.assemble(folder, os.path.basename(path)[:-5], asks=False)   # (sales only: the Fair tab)
                if got is not None and days:
                    fair_item.trim(got, fair_item.since_for(got, days))
                data = json.dumps(got, separators=(",", ":"), ensure_ascii=False).encode() if got is not None else None
            elif path:
                try:   # (a refresh can switch or remove the folder while this reads: then 404, not an error)
                    with open(path, "rb") as fh:
                        data = fh.read()
                    if days and url.path.endswith("item"):
                        got = json.loads(data)
                        data = json.dumps(fair_item.trim(got, fair_item.since_for(got, days)), separators=(",", ":"),
                                          ensure_ascii=False).encode()
                except (OSError, ValueError, KeyError):
                    pass
            self.send(data if data is not None else {"error": "not found"}, code=200 if data is not None else 404)
        elif url.path in ("/api/deviation/curve", "/api/deviation/refit", "/api/tabs/refresh"):   # the S-curve's fit, its
            # refit's state, and the state of the two tabs' refresh
            path = {"/api/deviation/curve": CURVE_FILE, "/api/deviation/refit": REFIT_FILE}.get(url.path, TABS_STATE)
            try:
                with open(path, "rb") as fh:
                    self.send(fh.read())
            except OSError:
                self.send({"error": "no fit yet"} if path == CURVE_FILE else {"state": "none"},
                          code=404 if path == CURVE_FILE else 200)
        elif url.path in ("/api/deviation", "/api/equip-deviation"):   # as exported (JSON)
            path = os.path.join(EQUIP_DEVIATION if url.path == "/api/equip-deviation" else DEVIATION, "quotes.json")
            data = None
            try:   # (a refresh can swap the folder while this reads: then 404, not an error)
                with open(path, "rb") as fh:
                    data = fh.read()
            except OSError:
                pass
            self.send(data if data is not None else {"error": "not found"}, code=200 if data is not None else 404)
        elif url.path == "/api/spots/index":
            path = os.path.join(SPOTS, "index.json")
            self.send(open(path, "rb").read() if os.path.isfile(path) else {"looks": [], "not_looked": []})
        elif url.path == "/api/spots/img":
            name = query.get("id", [""])[0]
            path = os.path.join(SPOTS, "img", name + ".jpg")
            if not re.fullmatch(r"(?:[a-z0-9]{1,16}_)?\d{4}-\d\d-\d\d_\d{6}_ch\d{1,2}_fm\d{1,2}", name) or not os.path.isfile(path):
                self.send({"error": "not found"}, code=404)
            else:
                # (a look's picture never changes: kept by the browser, so the ones fetched ahead show at once; with
                # no-store each Next fetched it again, owner 2026-10-13: "laggy and doesnt pull up the image")
                self.send(open(path, "rb").read(), "image/jpeg", cache="private, max-age=604800, immutable")
        elif url.path == "/api/spots/feedback":
            self.send(json.load(open(SPOT_FEEDBACK, encoding="utf-8")) if os.path.exists(SPOT_FEEDBACK) else {})
        elif url.path == "/img":
            path = os.path.abspath(os.path.join(ROOT, query.get("p", [""])[0]))
            if not any(path.startswith(r + os.sep) for r in capture_roots()) or not os.path.isfile(path):   # only screenshots
                self.send({"error": "not found"}, code=404)
            else:
                self.send(open(path, "rb").read(), "image/jpeg" if path.endswith(".jpg") else "image/png")
        else:
            self.send({"error": "not found"}, code=404)

    def do_POST(self):
        if not self.authorized():
            return
        if urlparse(self.path).path == "/api/deviation/refit":
            n = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(n)) if n else {}
            except ValueError:
                body = {}
            return self.send(ask_refit(body if isinstance(body, dict) else {}))
        if urlparse(self.path).path == "/api/tabs/refresh":
            return self.send(ask_tabs())
        target = {"/api/feedback": FEEDBACK, "/api/spots/feedback": SPOT_FEEDBACK}.get(urlparse(self.path).path)
        if target is None:
            return self.send({"error": "not found"}, code=404)
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        body["saved_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        os.makedirs(os.path.dirname(target), exist_ok=True)
        tmp = f"{target}.{threading.get_ident()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(body, f, indent=1, ensure_ascii=False)
        os.replace(tmp, target)
        self.send({"ok": True})

    def log_message(self, *args):
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", type=int, default=1)
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    Handler.channel = args.channel
    # The page reads the offers views, which the scraper remakes only when it starts: after a code update
    # while it runs, the old views lacked the columns read here and the Quotes and Shops tabs failed
    # (2026-10-09). So remake them as this code has them (just the views: no table is touched).
    if os.path.exists(DB_PATH):
        db = sqlite3.connect(DB_PATH, timeout=30)
        schema.ensure_views(db)
        db.close()
    threading.Thread(target=keep_lists_fresh, daemon=True).start()
    print(f"Review app for channel {args.channel}: http://localhost:{args.port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
