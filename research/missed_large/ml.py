"""Loaders for the missed-large-deals assessment. Data (local only, never in the repo): /home/bob/missed-large-2026-12-13/.
All times here are epoch seconds (UTC). Regina (CST) = UTC-6: the game's and the owner's clock."""
import csv, gzip, json, sys, collections, bisect
from datetime import datetime, timezone
sys.path.insert(0, "/home/bob/MapleMarket/.claude/worktrees/four-fair")
D = "/home/bob/missed-large-2026-12-13/"
BIG = 250_000
csv.field_size_limit(10 ** 8)

def ts(s):
    """ISO text (Z or an offset) -> epoch seconds; None for empty."""
    if not s: return None
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()

def cst(t, fmt="%m-%d %H:%M"):
    return datetime.fromtimestamp(t - 6 * 3600, timezone.utc).strftime(fmt) if t else ""

def scans(since=None):
    """A generator over the month's shop reads, oldest first (1.46M: never list() them all, that is over 1 GB; pass
    since = epoch seconds to keep the tail, e.g. the last 9 days = 470k rows): tuples
    (id, t, channel, room, seller name as read, seller_id, shop_id, machine). seller_id / shop_id are None on older reads."""
    for r in csv.reader(gzip.open(D + "scans_all.csv.gz", "rt", newline="")):
        t = ts(r[1])
        if since is not None and t < since: continue
        yield (int(r[0]), t, int(r[3]) if r[3] else None, int(r[4]) if r[4] else None, r[5], int(r[6]) if r[6] else None,
               int(r[7]) if r[7] else None, r[9])

def crawls(name):
    """One day's room visits and the shops they listed. name: 'crawls_25h' (12-12 13:19 .. 12-13 13:22 CST) or
    'crawls_1209' (12-08 08:57 .. 12-09 09:00 CST). Returns (visits, shops): visits = dicts id, t, t_end, channel, room,
    found (signs on screen), logged (shops opened and read in this visit), n_server (shops the game listed in the room),
    known (of those, already read before), machine, sorted by t; shops = dicts channel, room, owner_id (the seller id),
    shop_id, title, first, last (first / last visit that listed it), n (visits that listed it), times (its first 40
    listing times)."""
    V, S = [], []
    for r in csv.reader(gzip.open(D + name + ".csv.gz", "rt", newline="")):
        if r[0] == "C":
            V.append({"id": int(r[1]), "t": ts(r[2]), "t_end": ts(r[3]), "channel": int(r[4]), "room": int(r[5]), "found": int(r[6] or 0),
                      "logged": int(r[7] or 0), "n_server": int(r[8]) if r[8] else None, "known": int(r[9]) if r[9] else None, "machine": r[10]})
        else:
            S.append({"channel": int(r[1]), "room": int(r[2]), "owner_id": int(r[3]) if r[3] else None, "shop_id": int(r[4]) if r[4] else None,
                      "title": r[5], "first": ts(r[6]), "last": ts(r[7]), "n": int(r[8]), "times": [ts(x) for x in r[9].split("|") if x]})
    V.sort(key=lambda v: v["t"])
    return V, S

def edge():
    """Every offer the buy rule takes (the 'market edge'), since 12-05: dicts with seller (name), item_id, name, kind,
    each (price a unit), units, fair, channel, room, first_seen, last_seen, sold_at (epoch s), why ('' = read unsold,
    so ordered; else the reason no order went out, nearly always 'sold before we read it'), ep (expected profit: what
    our store nets at its list price less the price, buy_rule.list_profit)."""
    import buy_rule
    out = []
    for e in json.load(open(D + "edge_offers.json")):
        e = dict(e); e["first_seen"], e["last_seen"], e["sold_at"] = ts(e["first_seen"]), ts(e["last_seen"]), ts(e["sold_at"])
        e["ep"] = buy_rule.list_profit(e["fair"], e["each"], e["units"]) if e.get("fair") else 0.0
        e["why"] = e.get("why") or ""
        out.append(e)
    return out

def orders():
    """Every buy order since 11-12 with its packet verdict: dicts with id, created (epoch s), seen (the scraper's read),
    done, claimed, channel, room, seller, seller_id, item_id, item_name, price, units, fair, ep (expected_profit),
    machine (the scraper), claimed_by / for_account (the buyer), result (text), verdict (bought, sold_before,
    sold_inside, no_shop, full, gone, too_old, no_packets, not_tried, not_bought_inside, or None), entered / bought (when
    the buyer entered the shop / bought), sold_after_s, outcome (bought / missed: <verdict> / skipped / open)."""
    verd = {v["order_id"]: v for v in json.load(open(D + "order_verdicts.json"))}
    out = []
    for o in json.load(open(D + "buy_orders.json")):
        v = verd.get(o["id"]) or {}; r = o.get("result") or ""
        d = {k: o.get(k) for k in ("id", "channel", "room", "seller", "seller_id", "item_id", "item_name", "price", "bundle_size", "units", "fair",
                                   "machine", "claimed_by", "for_account", "result", "status", "purpose", "slot", "retries", "raced_by", "passed_by")}
        d.update(created=ts(o["created_at"]), seen=ts(o.get("seen_at")), done=ts(o.get("done_at")), claimed=ts(o.get("claimed_at")),
                 ep=o.get("expected_profit") or 0.0, verdict=v.get("verdict"), detail=v.get("detail"), entered=ts(v.get("entered_at")),
                 bought=ts(v.get("bought_at")), sold_after_s=v.get("sold_after_s"), buyer_pc=v.get("machine"))
        d["outcome"] = ("bought" if (r.startswith("bought") or v.get("verdict") == "bought") else "missed: " + v["verdict"] if v.get("verdict")
                        else "skipped" if r.startswith("skipped") else "missed: " + r[:30] if r else o["status"])
        out.append(d)
    return out
