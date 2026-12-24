"""A buyer account's report for the website's Buyers tab (owner, 2026-12-02: "read the actual packets of all buy orders
and come up with something accurate for me"): every buy order this PC took, judged from its own packet recording, with
its times, and the account's hours logged in and with real keyboard or mouse input. Posted to the server (POST
/api/buyers/report); run every 2 minutes by a timer (5 till 2026-12-08: owner, the store's sales on the tab sooner), and
at once when the runner logs a sale or a buy (kick(), asked in the runner's loop: a path unit made by hand did it from
2026-12-12, and a reboot dropped it; owner, 2026-12-12: "have that update in a faster way": a sale on the server ~10 s
after it, not up to 2 min). The first run judges the last 7
days. An order is judged only 60 s after its result (its last messages on disk first), so a run that early is no harm.

The verdict of an order, from the messages between its claim and its result:
  bought / bought_part   our buy went through (all of the order's units or some)
  sold_before            we opened the seller's shop and the item's slot was already sold (0 left)
  sold_inside            it was up when we came in and someone else's buy took it while we were inside
  relisted               the item wasn't at the order's price, the same item was there at another price (the bait
                         trick, fm-bait-switch-scam: the shop closed and reopened higher)
  gone                   the shop was open but the item wasn't in it any more (taken out, or the shop reopened without it)
  full                   the shop was full: the server refused our visit
  no_shop                we didn't get the seller's shop open (closed or moved by then), or it closed as it opened for us
  no_mesos / too_old / not_tried   no trip: couldn't afford it, seen too long before, or another reason in the result
  shut_at_once           cancelled: its shop closed within a second of the scraper being in it (central_server.order_closes)
  no_packets             no recording of the trip: the result's text only

    .venv/bin/python buyer_report.py [--hours 168] [--dry] [--redo] [--orders file.json]
    .venv/bin/python buyer_report.py --selfcheck

On a buyer PC, from its runner's folder (a timer of its own, in its own cgroup; gone at a reboot, like the runners):
    systemd-run --user --unit=mm-buyer-report-8 --on-calendar='*:0/2' -p MemoryMax=800M \
        --working-directory=$PWD $PWD/.venv/bin/python buyer_report.py
(the run at once is the runner's: kick() starts that timer's service, so a run never overlaps another. The path unit
mm-buyer-kick-N that did it until 2026-12-15 is no longer needed: one left running does no harm)
"""
import argparse
import bisect
import glob
import gzip
import json
import os
import re
import struct
import sys
import time
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import packet_numbers  # noqa: E402
import packet_shop as ps  # noqa: E402
from buyers import _skey as serial_key, no_trip  # noqa: E402

PACKETS = os.path.join(ROOT, "captures", "packets")
# The report at once when the runner logs a sale or a buy (kick; owner, 2026-12-15: Realized profit up to 2 min behind
# Trades on HOME-2, whose hand-made path units were gone): this checkout's report service, found by its folder and
# program, started when one of these logs changed since the runner's last ask
KICK_LOGS = ("store_sales.jsonl", "buys.jsonl")
KICK_LOOK_S = 600   # (no report service found: looked for again this often)
_kick = {"m": None, "unit": None, "looked": None}


def report_unit(root):
    """root's report service (its 2-min timer's, mm-buyer-report-N.service, made with systemd-run there), or None."""
    from linux import display_walls
    return next((u["unit"] for u in display_walls.units([root])
                 if any(os.path.basename(a) == "buyer_report.py" for a in u["argv"])), None)


def kick(root=ROOT, now=None, find=report_unit, start=None):
    """Starts root's report service now when one of its KICK_LOGS changed since the last call (the first call only notes
    them): the unit started, or None. Two stat calls a call; the service looked up once (every KICK_LOOK_S while none).
    systemctl start of a run going already does nothing: never two at a time."""
    import subprocess
    now = time.time() if now is None else now
    m = tuple(os.path.getmtime(p) if os.path.exists(p) else None for p in (os.path.join(root, "logs", n) for n in KICK_LOGS))
    old, _kick["m"] = _kick["m"], m
    if old is None or old == m:
        return None
    if _kick["unit"] is None and (_kick["looked"] is None or now - _kick["looked"] >= KICK_LOOK_S):
        _kick["looked"] = now
        _kick["unit"] = find(root)
    if _kick["unit"] is None:
        return None
    try:
        (start or (lambda u: subprocess.run(["systemctl", "--user", "start", "--no-block", u], capture_output=True,
                                             timeout=10)))(_kick["unit"])
    except (OSError, subprocess.SubprocessError):
        return None
    return _kick["unit"]
NAMES = ("shop_header", "shop_item_list", "mini_room_member", "set_field")
CLIENT = ("mini_room_action", "shop_buy")
GAP_S = 10          # inputs this close together are one stretch of activity
SPAN_H = 26         # online and active stretches sent: the last this many hours (the tab shows 12 and 24)
PAD_S = 15          # an order's messages: from its claim (or creation) to this long after its result


def ns(iso):
    return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() * 1e9) if iso else None


def _opcodes():
    """{numbers set name: {(direction, opcode): name}} of the messages read (a game build renumbers them)."""
    out = {}
    for s in packet_numbers.SETS:
        m = out[s["name"]] = {}
        for n in NAMES:
            if n in s["server"]:
                m[("server_to_client", s["server"][n])] = n
        for n in CLIENT:
            if n in s["client"]:
                m[("client_to_server", s["client"][n])] = n
    return out


def recordings(lo_ns, hi_ns, folder=PACKETS):
    """The recordings that may hold messages between lo_ns and hi_ns (written to after lo, begun before hi)."""
    out = []
    for f in glob.glob(os.path.join(folder, "proxy-*.jsonl*")):
        if "-decoded" in f or os.path.getmtime(f) * 1e9 < lo_ns:
            continue
        try:
            with (gzip.open if f.endswith(".gz") else open)(f, "rt") as fh:
                first = json.loads(fh.readline() or "{}").get("time_ns")
        except (OSError, ValueError, EOFError):
            continue
        if first is not None and first <= hi_ns:
            out.append(f)
    return out


def events(files, lo_ns, hi_ns):
    """[(time_ns, name, conn, body)] of the messages read, from every recording, by time."""
    sets = _opcodes()
    keys = sorted({f'"opcode": "{hex(op)}"'.encode() for m in sets.values() for (_, op) in m})
    out = []
    for f in files:
        try:
            fh = gzip.open(f, "rb") if f.endswith(".gz") else open(f, "rb")
            with fh:
                for line in fh:
                    if b'"message"' not in line or not any(k in line for k in keys):
                        continue
                    try:
                        r = json.loads(line)
                        t = r["time_ns"]
                        name = sets[packet_numbers.for_time(t)["name"]].get((r.get("direction"), int(r["opcode"], 16)))
                        if name and lo_ns <= t <= hi_ns:
                            out.append((t, name, (f, r.get("conn")), bytes.fromhex(r["body_hex"])))
                    except (ValueError, KeyError, TypeError):
                        continue
        except (OSError, EOFError):   # (a recording cut short: what was read stays)
            continue
    out.sort(key=lambda e: e[0])
    return out


def visitors(b):
    """The names in a shop's visitor slots as we enter it (its owner and we included), as shop_people walks them."""
    n = struct.unpack_from("<H", b, 18)[0]
    off = 18 + 2 + n + 4 + 8
    off += 2 + struct.unpack_from("<H", b, off)[0] + 8
    slots, names = struct.unpack_from("<I", b, off)[0], []
    off += 4
    for _ in range(slots):
        off += 8
        n = struct.unpack_from("<H", b, off)[0]
        name, off = b[off + 2:off + 2 + n], off + 2 + n
        off += 1
        if b[off - 1]:
            names.append(name.decode("latin-1"))
            off = ps._skip_look(b, off, name)
    return names


def _bought_units(result):
    m = re.match(r"bought (\d+)", result or "")
    return int(m.group(1)) if m else None


def _room(b):
    """(channel, room) of a Free Market room's set_field, else None."""
    try:
        m = ps.map_id(b)
        return (ps.channel_of(b), m - ps.FM_MAP) if ps.FM_MAP <= m <= ps.FM_MAP + 22 else None
    except (struct.error, IndexError, TypeError):
        return None


def own_buy(o, buys, items, mates=None):
    """When order o's own buy was clicked (time_ns), of a visit's buy clicks buys [(time_ns, slot from 0)] in the shop
    whose list (ps.parse_items) was items. Every order of a visit had the visit's last click until 2026-12-07 (owner:
    "does the buyer tab accurately reflect that": Illusionists' 6 buys in TwilySpark's shop all showed 19.2 s, the
    first one made at 10.9 s). The order's slot when it has one (o["slot"], from 1); else the slots holding its item at
    its price (and serial), in the order they were first clicked, the bought orders of the trip with that same item
    and price (mates) taking them in id order: the 2nd of three identical orders the 2nd such slot clicked. A slot's
    last click (a stack bought in several clicks). The visit's last click when none matches (no list read)."""
    if not buys:
        return None
    if o.get("slot"):
        mine = [t for t, s in buys if s == o["slot"] - 1]
        if mine:
            return mine[-1]
    items, serial = items or [], (o.get("serial") or "").lower()
    last, slots = {}, []
    for t, s in buys:
        it = items[s] if s < len(items) else None
        if it and it["item_id"] == o.get("item_id") and it["price"] == o.get("price") and (
                not serial or not it.get("serial") or it["serial"].lower() == serial):
            if s not in last:
                slots.append(s)
            last[s] = t
    if not slots:
        return buys[-1][0]
    twins = sorted(m["id"] for m in (mates or []) if _bought_units(m.get("result")) and m.get("item_id") == o.get("item_id")
                   and m.get("price") == o.get("price") and (m.get("serial") or "").lower() == serial)
    k = twins.index(o["id"]) if o["id"] in twins else 0
    return last[slots[min(k, len(slots) - 1)]]


def judge(o, ev, me=None, mates=None):
    """{verdict, detail, entered_at, bought_at, others, sold_after_s} of order o (a buy_orders row) from ev, the
    messages (time_ns, name, conn, body) around its trip. me: our character's name (not one of the others). mates: the
    orders claimed with it (the same trip), o too: which of identical offers was its own buy (own_buy)."""
    out = {"id": o["id"], "verdict": None, "detail": None, "entered_at": None, "bought_at": None, "others": None,
           "sold_after_s": None}
    lo = ns(o.get("claimed_at") or o["created_at"]) - 2e9
    hi = ns(o.get("done_at") or o["created_at"]) + PAD_S * 1e9
    win = [e for e in ev if lo <= e[0] <= hi]
    got = _bought_units(o.get("result"))
    seller = (o.get("seller") or "").lower()
    # the seller's shop opened: its header, then its item list on the same connection
    opens, pending = [], {}
    for t, name, conn, b in win:
        if name == "shop_header" and len(b) > 40 and b[2] == 2 and struct.unpack_from("<I", b, 6)[0] == 0:
            try:
                h = ps.parse_header(b)
            except ps.Unknown:
                continue
            try:
                inside = visitors(b)
            except (struct.error, IndexError, ps.Unknown):
                inside = None
            pending[conn] = (t, h, inside)
        elif name == "shop_item_list" and len(b) >= 6 and b[2:6] == bytes(4) and pending.get(conn):
            t0, h, inside = pending.pop(conn)
            try:
                items = ps.parse_items(b)
            except ps.Unknown:
                items = None
            opens.append({"t": t0, "conn": conn, "seller": h["seller"], "inside": inside, "items": items})
    refused = [struct.unpack_from("<I", b, 6)[0] for t, name, conn, b in win
               if name == "shop_header" and len(b) >= 10 and b[2] == 2 and struct.unpack_from("<I", b, 6)[0] != 0]
    shop = next((s for s in opens if s["seller"].lower() == seller), None)
    if got is not None:
        out["verdict"] = "bought" if got >= (o.get("units") or got) else "bought_part"
    if shop is None:
        if out["verdict"] is None:
            out["verdict"] = no_trip(o.get("result")) or (
                "full" if ps.FULL in refused else "no_packets" if not win else "no_shop")
        if out["verdict"] == "no_shop":
            here = [t for t, name, conn, b in win if name == "set_field" and _room(b) == (o.get("channel"), o.get("room"))]
            out["entered_at"] = here[0] if here else None
            out["detail"] = ("we got to the room; the seller's shop didn't open for us" if here
                             else "we never got to the room")
        return out
    t_in = shop["t"]
    out["entered_at"] = t_in
    me_l = (me or "").lower()
    others = [n for n in (shop["inside"] or []) if n.lower() not in (seller, me_l)]
    leave = next((t for t, name, conn, b in win if t > t_in and name == "mini_room_action" and len(b) >= 6
                  and struct.unpack_from("<I", b, 2)[0] == 3), hi)
    buys = [(t, b[6]) for t, name, conn, b in win if t_in < t <= leave and name == "shop_buy" and len(b) >= 17
            and struct.unpack_from("<I", b, 2)[0] == 3]   # (time, the slot clicked: 0 the first)
    # (the owner's slot 0 leaving, action 3: the shop closed with us in it; order 5297, 2026-12-15: StrifeCrow left the
    #  map 0.08 s after its item list reached us, read as "up, not bought"; owner: "why did it say up but not bought")
    closed = next((t for t, name, conn, b in win if t_in < t <= leave and conn == shop["conn"]
                   and name == "mini_room_member" and len(b) >= 10 and struct.unpack_from("<II", b, 2) == (3, 0)), None)
    joins = []
    for t, name, conn, b in win:
        if t_in < t <= leave and name == "mini_room_member" and len(b) >= 6 and b[2:6] == bytes(4):
            try:
                joins += [n for n in ps.shop_members(b) if n.lower() not in (seller, me_l) and n not in others]
            except ps.Unknown:
                pass
    out["others"] = sorted(set(others + joins)) or None
    if out["verdict"] in ("bought", "bought_part"):
        out["bought_at"] = own_buy(o, buys, shop["items"], mates)
        return out
    items = shop["items"] or []
    want = [s for s in items if s["item_id"] == o.get("item_id")]
    serial = (o.get("serial") or "").lower()
    exact = [s for s in want if s["price"] == o.get("price") and (not serial or not s.get("serial")
                                                                  or s["serial"].lower() == serial)]
    up = [s for s in exact if s["bundles"] > 0]
    who = ("; in the shop: " + ", ".join(others) if others else "") + (
        "; came in after us: " + ", ".join(sorted(set(joins))) if joins else "")
    if exact and not up:
        out["verdict"], out["detail"] = "sold_before", (who[2:] or None)
    elif up:
        k = items.index(up[0])
        # a later list of the same shop (the server sends it again after any buy) with that slot sold
        for t, name, conn, b in win:
            if t_in < t <= leave and conn == shop["conn"] and name == "shop_item_list" and b[2:6] == bytes(4):
                try:
                    now = ps.parse_items(b)
                except ps.Unknown:
                    continue
                if k < len(now) and now[k]["item_id"] == up[0]["item_id"] and now[k]["bundles"] == 0:
                    out["verdict"], out["sold_after_s"] = "sold_inside", round((t - t_in) / 1e9, 2)
                    mine = [c for c in buys if c[0] < t]
                    out["detail"] = (f"sold {out['sold_after_s']:.1f} s after we came in" + (
                        "; our click on it came first" if any(sl == k for _, sl in mine) else
                        f"; we were buying {len(mine)} other slot{'s' if len(mine) != 1 else ''} first" if mine
                        else "; before our click") + who)
                    break
        if out["verdict"] is None and not any(sl == k for _, sl in buys) and no_trip(o.get("result")):
            # (not gone for on purpose: order 800, 2026-12-02 00:07 CST, its 11,111 short after the other order in the
            #  same shop took 15,555 of our 25,445)
            out["verdict"] = no_trip(o.get("result"))
            out["detail"] = f"in the shop with it up; not clicked: {o.get('result')}"
        elif out["verdict"] is None and closed is not None and not any(sl == k and t < closed for t, sl in buys):
            out["verdict"] = "no_shop"
            out["detail"] = f"the seller closed the shop {(closed - t_in) / 1e9:.2f} s after it opened for us, before our click"
        elif out["verdict"] is None:
            out["verdict"] = "not_bought_inside"
            out["detail"] = "the item was up and we didn't get it (" + ("our click on it didn't go through" if any(
                sl == k for _, sl in buys) else "no click on it") + ")"
    elif want:
        out["verdict"] = "relisted"
        out["detail"] = f"up at {', '.join(f'{s['price']:,}' for s in want)} instead of {o.get('price') or 0:,}"
    else:
        out["verdict"] = "gone"
    return out


def spans_from_seconds(secs, gap=GAP_S):
    """[[start, end]] of the seconds (sorted unix seconds with an input) less than gap apart; each second lasts 1."""
    out = []
    for s in secs:
        if out and s - out[-1][1] <= gap:
            out[-1][1] = s + 1
        else:
            out.append([s, s + 1])
    return out


def active_spans(since, folder=os.path.join(ROOT, "logs")):
    """The stretches with real keyboard or mouse input since `since` (unix s), from logs/inputs-*.txt (game_io/linux.py
    notes a second with input)."""
    secs = set()
    for f in glob.glob(os.path.join(folder, "inputs-*.txt")):
        if os.path.getmtime(f) < since:
            continue
        with open(f, encoding="ascii", errors="ignore") as fh:
            secs.update(int(x) for x in fh.read().split() if x.isdigit() and int(x) >= since)
    return spans_from_seconds(sorted(secs))


BUY_KEYS = ("at", "item_id", "name", "units", "price_each", "fair", "order_id", "serial", "blend")
SALE_KEYS = ("at", "item_id", "name", "units", "paid", "net", "serial")   # (serial: the copy that sold; buyers.lots_of)
LOG_DAYS = 14   # buys and store sales sent: the last this many days (the tab's flips and held items)


def log_rows(path, keys, keep=lambda r: True):
    """The last LOG_DAYS of a JSON-lines log (logs/buys.jsonl, logs/store_sales.jsonl), only `keys` of each line."""
    since, out = time.time() - LOG_DAYS * 86400, []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                at = datetime.fromisoformat(r["at"]).timestamp() if r.get("at") else 0
                if at >= since and r.get("item_id") is not None and keep(r):
                    out.append({k: r.get(k) for k in keys})
    except OSError:
        pass
    return out


def with_serials(sales, root=ROOT):
    """The sales, each with the serial of the copy that sold: its own (logged since 2026-12-10), else the one
    tools/backfill_sale_serials.py found for it (logs/store_sale_serials.json); "row" (the key's) left out."""
    try:
        got = json.load(open(os.path.join(root, "logs", "store_sale_serials.json"), encoding="utf-8"))
    except (OSError, ValueError):
        got = {}
    out = []
    for r in sales:
        r = dict(r)
        k = f"{r.get('at')}|{r.pop('row', None)}|{r.get('item_id')}"
        if not r.get("serial") and k in got:
            r["serial"] = got[k]
        out.append(r)
    return out


CUTS_BACK_S = 24 * 3600   # a sale's set-up is looked for this far back (a store stands hours; the newest match is its)


def with_cuts(sales, root=ROOT):
    """The sales, each with the timed cuts it had had when it sold ("cuts") and its price before any ("full"): its row in
    the newest set-up before the sale that listed it at the price it sold for (logs/list_rule.jsonl, store.note_list_rule),
    the same copy where both have a serial (owner, 2026-12-15: "in realized sales tab ... add a column for cut number and
    cut % for all the sales"). A sale from before the timed cuts (2026-12-15 01:46) has no "cuts", one with no such row
    none of these. The row's copy key and blend too ("key", "blend": buyers.keep_realized's table of every sale).
    An equipment copy's own hours in the store too ("listed_h": the row's, and from that opening to the sale): the tab's
    count by the item's units gave a Skull Earrings with 4 cuts 0.0 h, its 7.8 on a copy gone without a sale logged."""
    ups = sorted(((r["at"], r["rows"]) for r in _jsonl(os.path.join(root, "logs", "list_rule.jsonl"))
                  if isinstance(r, dict) and isinstance(r.get("at"), (int, float)) and isinstance(r.get("rows"), list)),
                 key=lambda x: x[0], reverse=True)
    opens = sorted(t for t in (_secs(r.get("opened_at")) for r in _jsonl(os.path.join(root, "logs", "store_listed.jsonl"))) if t)
    out = []
    for s in sales:
        s, t, units = dict(s), _secs(s.get("at")), int(s.get("units") or 1)
        each = round((s.get("paid") or 0) / max(units, 1))
        mine = lambda q: (q.get("item_id") == s.get("item_id") and q.get("price") == each   # noqa: E731
                          and (not q.get("serial") or not s.get("serial") or serial_key(q["serial"]) == serial_key(s["serial"])))
        at, row = next(((at, q) for at, rows in ups if t is not None and t - CUTS_BACK_S <= at <= t for q in rows if mine(q)),
                       (None, None))
        if row:
            s.update({k: v for k, v in (("key", row.get("key")), ("blend", row.get("fair")), ("full", row.get("at_fair")))
                      if v is not None})
        if row and row.get("cuts") is not None and row.get("at_fair"):
            s["cuts"] = row["cuts"]
            k = bisect.bisect_right(opens, at)
            if row.get("kind") == "equip" and row.get("serial") and row.get("listed_h") is not None and k < len(opens) and opens[k] <= t:
                s["listed_h"] = round(row["listed_h"] + (t - opens[k]) / 3600, 2)
        out.append(s)
    return out


def online_spans(since, root=ROOT):
    """The stretches logged in since `since` (unix s), from the runner's logs/online.json (online.py)."""
    import online
    now = time.time()
    try:
        with open(os.path.join(root, "logs", "online.json"), encoding="utf-8") as f:
            recs = json.load(f)
    except (OSError, ValueError):
        recs = {}
    rec = recs.get(online._key()) or (next(iter(recs.values())) if len(recs) == 1 else {})
    sp = [[a, b if b is not None else now] for a, b in (rec.get("spans") or [])]
    if rec.get("in") and sp:
        sp[-1][1] = now
    return [[max(a, since), b] for a, b in sp if b >= since]


def _jsonl(path):
    """The lines of a JSON-lines log that read ([] without it)."""
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    return out


def _secs(t):
    """Unix seconds of a log's time (ISO, local when it names no zone, or a number), or None."""
    if t is None or t == "":
        return None
    if isinstance(t, (int, float)):
        return float(t)
    try:
        return datetime.fromisoformat(str(t).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def listed_spans(root=ROOT, since=None, now=None, units=False):
    """Our store's listings as [item_id, name, from, to] (unix s) since `since` (owner, 2026-12-02: "a metric of listed
    hours. so it logs the length of time the item is actually listed for"): each opening's rows
    (logs/store_listed.jsonl, store_policy.save_open_rows; the store open now from logs/store_open_rows.json too), each
    item from the opening until the first of: the store closed (logs/store_closed.jsonl), the next opening, logged out
    (logs/online.json), its units all sold (logs/store_sales.jsonl), now. -> (spans, the first opening logged, or None:
    nothing logged yet). units: each span with a fifth number, the item's units in the store as it opened (the Buyers
    tab gives each unit held its own listed hours by them: buyers.lots_of; owner, 2026-12-09)."""
    now = time.time() if now is None else now
    since = now - LOG_DAYS * 86400 if since is None else since
    logs = os.path.join(root, "logs")
    opens = {}
    for r in _jsonl(os.path.join(logs, "store_listed.jsonl")) + _jsonl(os.path.join(logs, "store_open_rows.json")):
        t = _secs(r.get("opened_at"))
        if t is not None and isinstance(r.get("rows"), list):
            opens[round(t)] = r["rows"]   # (the same opening in both: one)
    if not opens:
        return [], None
    times = sorted(opens)
    ends = sorted(t for t in (_secs(r.get("closed_at")) for r in _jsonl(os.path.join(logs, "store_closed.jsonl"))) if t)
    try:   # (logged out: the store went with it)
        with open(os.path.join(logs, "online.json"), encoding="utf-8") as f:
            for rec in json.load(f).values():
                sp = rec.get("spans") or []
                ends += [b for k, (_, b) in enumerate(sp) if b is not None and (k < len(sp) - 1 or not rec.get("in"))]
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    ends.sort()
    sales = list((t, r.get("item_id"), r.get("name"), int(r.get("units") or 1))
                   for r in _jsonl(os.path.join(logs, "store_sales.jsonl")) for t in [_secs(r.get("at"))] if t)
    sales.sort(key=lambda x: x[0])   # (by time only: an item id and a name of None don't compare)
    sale_at = [x[0] for x in sales]
    spans = []
    for k, t0 in enumerate(times):
        end = times[k + 1] if k + 1 < len(times) else now
        i = bisect.bisect_right(ends, t0)
        if i < len(ends):
            end = min(end, ends[i])
        if end <= since:
            continue
        items, names = {}, {}
        for r in opens[t0]:
            n = int(r.get("quantity") or 0)
            if r.get("sold") or n <= 0:
                continue
            key = r.get("item_id") if r.get("item_id") is not None else r.get("item_name")
            it = items.setdefault(key, {"item_id": r.get("item_id"), "name": r.get("item_name"), "units": 0, "to": end,
                                        "opened": 0, "rows": 0})
            it["units"] += n
            it["opened"] += n
            it["rows"] += 1
            names.setdefault(r.get("item_name"), it)
        for t, iid, name, n in sales[bisect.bisect_left(sale_at, t0):bisect.bisect_left(sale_at, end)]:
            it = items.get(iid) or names.get(name)
            if it is not None and it["to"] == end:
                it["units"] -= n
                if it["units"] <= 0:   # (all its units sold: no longer in the store)
                    it["to"] = t
        for it in items.values():
            a, b = max(t0, since), min(it["to"], now)
            if b > a:
                # (units: the units as it opened, and the store's slots it still fills: two copies of an equipment
                #  piece are two slots, one span; owner, 2026-12-09: "why does listed shop show 16/18 when we listed
                #  all 18/18" (two Mebas, two Arc Staffs); a stack's units sold one by one keep its slot)
                spans.append([it["item_id"], it["name"], round(a), round(b)]
                             + ([it["opened"], min(it["rows"], max(it["units"], 0))] if units else []))
    return spans, float(times[0])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--hours", type=float, default=168, help="orders done in the last this many hours")
    ap.add_argument("--redo", action="store_true", help="judge the orders already judged too")
    ap.add_argument("--dry", action="store_true", help="print, don't post")
    ap.add_argument("--orders", help="a JSON list of buy_orders rows instead of asking the server")
    ap.add_argument("--root", default=ROOT, help="the runner's folder (its captures/packets and logs)")
    ap.add_argument("--selfcheck", action="store_true")
    a = ap.parse_args()
    if a.selfcheck:
        return selfcheck()
    import sync_client
    import traders
    cfg = sync_client.load_config()
    machine, account = cfg.get("machine"), traders.account()
    if a.orders:
        orders = [o for o in json.load(open(a.orders)) if o.get("claimed_by") == machine]
    else:
        orders = sync_client.get(cfg, f"/api/buyers/todo?machine={machine}&hours={a.hours}&all={int(a.redo)}",
                                 timeout=60)["orders"]
    orders = [o for o in orders if ns(o["done_at"]) < (time.time() - 60) * 1e9]   # (its last messages on disk first)
    verdicts = []
    if orders:
        lo = min(ns(o.get("claimed_at") or o["created_at"]) for o in orders) - 5e9
        hi = max(ns(o.get("done_at") or o["created_at"]) for o in orders) + PAD_S * 1e9
        ev = events(recordings(lo, hi, os.path.join(a.root, "captures", "packets")), lo, hi)
        at = [e[0] for e in ev]
        trips = {}   # (the orders claimed together: one trip, for own_buy)
        for o in orders:
            trips.setdefault((o.get("claimed_at"), o.get("seller")), []).append(o)
        for o in orders:
            i = bisect.bisect_left(at, ns(o.get("claimed_at") or o["created_at"]) - 3e9)
            j = bisect.bisect_right(at, ns(o.get("done_at") or o["created_at"]) + PAD_S * 1e9)
            v = judge(o, ev[i:j], account, trips.get((o.get("claimed_at"), o.get("seller"))))
            for k in ("entered_at", "bought_at"):
                v[k] = datetime.fromtimestamp(v[k] / 1e9, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-4] + "Z" if v[k] else None
            verdicts.append(v)
    since = time.time() - SPAN_H * 3600
    body = {"machine": machine, "account": account, "verdicts": verdicts, "since": since,
            "buys": log_rows(os.path.join(a.root, "logs", "buys.jsonl"), BUY_KEYS, lambda r: r.get("outcome") == "bought"),
            "sales": with_cuts(with_serials(log_rows(os.path.join(a.root, "logs", "store_sales.jsonl"), SALE_KEYS + ("row",)),
                                             a.root), a.root),
            "online": online_spans(since, a.root), "active": active_spans(since, os.path.join(a.root, "logs"))}
    import sell_ok   # (what the owner OK'd selling at 5M or more: in Stock, not under Held, Others; owner, 2026-12-24)
    body["sell_ok"] = [[r.get("item_id"), r.get("serial"), r.get("at")] for r in sell_ok.read(os.path.join(a.root, "sell_ok.json"))]
    sp, body["listed_since"] = listed_spans(a.root, units=True)
    # (the units beside the spans, not in them: a server before them reads each span as four numbers and drops the key)
    body["listed"], body["listed_units"], body["listed_rows"] = [s[:4] for s in sp], [s[4] for s in sp], [s[5] for s in sp]
    for f in glob.glob(os.path.join(a.root, "logs", "inputs-*.txt")):   # (a day a file: 3 days kept)
        if os.path.getmtime(f) < time.time() - 3 * 86400:
            os.remove(f)
    if a.dry:
        for v in verdicts:
            print(json.dumps(v))
        print(f"{len(verdicts)} verdicts; online {sum(b - a for a, b in body['online']) / 3600:.1f} h, active "
              f"{sum(b - a for a, b in body['active']) / 3600:.2f} h in the last {SPAN_H} h; listed "
              f"{sum(s[3] - s[2] for s in body['listed']) / 3600:.1f} item-hours in {len(body['listed'])} spans")
        return
    got = sync_client.post(cfg, "/api/buyers/report", body, timeout=60)
    print(f"{time.strftime('%H:%M:%S')} posted {len(verdicts)} verdicts: {got}")
    try:   # (the whispers our account got, for the Whispers tab: never in the way of the report)
        import whispers
        new = whispers.send(cfg, a.root, machine, account)
        if new:
            print(f"{time.strftime('%H:%M:%S')} {new} new whispers sent")
    except Exception as e:
        print(f"{time.strftime('%H:%M:%S')} whispers not sent, again next time: {e!r}")


def selfcheck():
    assert spans_from_seconds([1, 2, 3, 20, 31, 50]) == [[1, 4], [20, 32], [50, 51]]
    import tempfile   # kick: nothing at its first call or with no change; a new sale starts the service; none found: nothing
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "logs"))
        sales, started, looks = os.path.join(d, "logs", "store_sales.jsonl"), [], []
        find = lambda r: looks.append(r) or "mm-buyer-report-8.service"   # noqa: E731
        _kick.update(m=None, unit=None, looked=None)
        assert kick(d, 0, find, started.append) is None and kick(d, 1, find, started.append) is None and not looks
        open(sales, "a").write("{}\n")
        assert kick(d, 2, find, started.append) == "mm-buyer-report-8.service" and started == ["mm-buyer-report-8.service"]
        os.utime(sales, (5, 5))
        assert kick(d, 3, find, started.append) and len(started) == 2 and looks == [d]   # (looked up once)
        _kick.update(m=None, unit=None, looked=None)
        kick(d, 4, lambda r: None, started.append)
        os.utime(sales, (6, 6))
        assert kick(d, 5, lambda r: None, started.append) is None and len(started) == 2
    _kick.update(m=None, unit=None, looked=None)
    o = {"id": 1, "created_at": "2026-12-02T00:00:00Z", "done_at": "2026-12-02T00:00:30Z", "seller": "S",
         "result": "not bought: the money account can't afford it"}
    assert judge(o, [])["verdict"] == "no_mesos"
    o["result"] = "not seen: the shop or the offer wasn't there"
    assert judge(o, [])["verdict"] == "no_packets"
    for turned_down in ("not an item we buy (trade_items.buy_ids; the sending PC hasn't pulled the list?)",   # (5103)
                        "an equipment copy bringing 10,206 at our list (at 8,999, fair 19,800), under 40,000: not worth "
                        "a trip", "a throwing-star set at 84% of fair (3,222,222, fair 3,837,042): stars are bought only "
                        "at 60% of fair or under for now (the star ceiling of 2026-12-08)"):
        o["result"] = turned_down   # (the buyer's own no before a trip: not tried, never a missed buy, buyers.TURNED_DOWN)
        assert judge(o, [])["verdict"] == "not_tried", turned_down
    # own_buy: Illusionists in TwilySpark's shop, 2026-12-07 00:35 (slots from 0): the Syringe (slot 4) first, the
    # Slippers (3), then three identical gloves (0, 1, 5) and the shoes (2); each order its own click, not the last
    g, sh, sy, sl = 1087075, 1077089, 1702260, 1077234
    items = [{"item_id": i, "price": 10000} for i in (g, g, sh, sl, sy, g)]
    buys = [(25.4, 4), (26.8, 3), (28.3, 0), (30.4, 1), (31.7, 2), (33.1, 5)]
    trip = [{"id": n, "item_id": i, "price": 10000, "result": "bought 1 at 10000"}
            for n, i in ((1822, g), (1823, g), (1824, sh), (1825, sl), (1826, sy), (1827, g))]
    got = [own_buy(m, buys, items, trip) for m in trip]
    assert got == [28.3, 30.4, 31.7, 26.8, 25.4, 33.1], got
    assert own_buy(dict(trip[0], slot=2), buys, items, trip) == 30.4   # (its slot, when the order has one)
    two = [(28.3, 0), (33.1, 5)]   # (an identical order not bought doesn't take a click: 1823 the first glove bought)
    lost = [dict(trip[0], result="not bought: sold before the click"), trip[1], trip[5]]
    assert [own_buy(trip[1], two, items, lost), own_buy(trip[5], two, items, lost)] == [28.3, 33.1]
    assert own_buy(trip[1], [(5, 0), (6, 1), (7, 1)], items, trip) == 7   # (a slot bought in two clicks: its last)
    assert own_buy(trip[0], buys, [], trip) == 33.1 and own_buy(trip[0], [], items, trip) is None
    # a shop closed as it opened for us (order 5297): shop not there, not "up, not bought"; the parsers stood in for
    o = {"id": 5297, "created_at": "2026-12-15T05:25:21Z", "claimed_at": "2026-12-15T05:25:22Z", "seller": "StrifeCrow",
         "done_at": "2026-12-15T05:25:37Z", "item_id": 1057200, "price": 8500, "units": 1, "slot": 12,
         "result": "not seen: the shop or the offer wasn't there when the money account looked"}
    t = ns("2026-12-15T05:25:31.484Z")
    ev = [(t, "shop_header", 32, bytes([0x6d, 5, 2]) + bytes(41)), (t + 40e6, "shop_item_list", 32, bytes(14)),
          (t + 80e6, "mini_room_member", 32, bytes([0x6c, 5]) + struct.pack("<III", 3, 0, 0))]
    real = ps.parse_header, ps.parse_items
    ps.parse_header = lambda b: {"seller": "StrifeCrow"}
    ps.parse_items = lambda b: [{"item_id": 1057200, "price": 8500, "bundles": 1, "serial": None}]
    try:
        v = judge(o, ev)
        assert (v["verdict"], v["detail"]) == ("no_shop", "the seller closed the shop 0.08 s after it opened for us, "
                                                          "before our click"), v
        assert judge(o, ev[:2])["verdict"] == "not_bought_inside"   # (open, no close: as before)
        we = (t + 60e6, "shop_buy", 32, struct.pack("<HI", 0, 3) + bytes([0]) + bytes(10))   # (slot 0: the stub list's one item)
        assert judge(o, ev[:2] + [we] + ev[2:])["verdict"] == "not_bought_inside"   # (our click first: as before)
    finally:
        ps.parse_header, ps.parse_items = real
    print("selfcheck: ok")


if __name__ == "__main__":
    main()
