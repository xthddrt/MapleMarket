"""Loaders for the missed-large-deals assessment. Data (local only, never in the repo): /home/bob/missed-large-2026-12-13/.
All times here are epoch seconds (UTC). Regina (CST) = UTC-6: the game's and the owner's clock."""
import csv, gzip, json, sys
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
