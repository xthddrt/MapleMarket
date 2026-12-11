"""One item's (or one equipment variant's) price history as a chart and a CSV, in one command (owner, 2026-12-11: "can you
build something so its very fast in the future where if i just want the plots for an item or equipment variant we can
get it fast"). Every offer (a bar from first to last seen, a ring when seen once), every sale, our buys, listings and
sales, and the fair: its history for an item (the Fair tab's), the variant's fair now for equipment.

    python tools/item_chart.py "Blue Icarus Cape" --order 4121      the variant of our order 4121 (Buyers tab's Order)
    python tools/item_chart.py "Blue Sauna Robe" --serial 080a0e74   the variant of the copy with that serial (or start)
    python tools/item_chart.py 2040804                               an item by id: every offer and sale, the fair line
    python tools/item_chart.py "Blue Icarus Cape" --days 7           every copy, the last 7 days

Writes research/item_charts/<item>[_<variant>].png and .csv and prints a short summary. The data comes from the server,
read-only (this file is copied to its /tmp and run there with --pull: the item-name index, ~10-60 s for a busy item);
the chart needs matplotlib (re-run under .venv-research when this python has none). Seller names stay on the server:
only "ours" (TRADE_SHIFTS' accounts) is told apart.
"""
import argparse
import csv
import json
import os
import re
import subprocess
import sys
import time

HOST = "ubuntu@maplestory-market.com"
KEY = os.path.expanduser("~/.ssh/maple-lightsail.pem")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESEARCH_PY = os.path.join(os.path.expanduser("~/MapleMarket"), ".venv-research", "bin", "python")
GAP_S = 30 * 3600   # an offer seen again after this long at the same price is a new bar (a shop is re-read once
#                     a day: room_crawler.KNOWN_HOURS 24)


def runs(rows, gap_s=GAP_S):
    """Offers from listing reads [(t_s, price, ident, ours)] in time order: one bar per ident (a serial, else the seller)
    and price while it is seen at least every gap_s: [{"first", "last", "price", "ours", "reads"}]."""
    open_, out = {}, []
    for t, price, ident, ours in rows:
        k = (ident, price, ours)
        r = open_.get(k)
        if r is None or t - r["last"] > gap_s:
            r = open_[k] = {"first": t, "last": t, "price": price, "ours": ours, "reads": 0}
            out.append(r)
        r["last"], r["reads"] = t, r["reads"] + 1
    return out


# ---------- the server side (python3 there, no matplotlib): --pull ----------

def pull(item, order, serial, days):
    import sqlite3
    sys.path.insert(0, "/srv/market/app")
    os.environ.setdefault("MARKET_ROOT", "/srv/market/data")
    import equip_feed
    from central_server import TRADE_SHIFTS
    data = "/srv/market/data"
    c = sqlite3.connect(f"file:{data}/central.db?mode=ro", uri=True)
    ops = sqlite3.connect(f"file:{data}/ops.db?mode=ro", uri=True)
    ours = set(TRADE_SHIFTS)
    if order:
        got = ops.execute("SELECT item_id, serial FROM buy_orders WHERE id = ?", (order,)).fetchone()
        if not got:
            return {"error": f"no order {order}"}
        item, serial = str(got[0]), got[1]
    if item.isdigit():
        hit = c.execute("SELECT item_id, name FROM game_items WHERE item_id = ?", (int(item),)).fetchall()
    else:
        hit = c.execute("SELECT item_id, name FROM game_items WHERE name = ? COLLATE NOCASE", (item,)).fetchall() or \
              c.execute("SELECT item_id, name FROM game_items WHERE name LIKE ? LIMIT 20", (f"%{item}%",)).fetchall()
    if len(hit) != 1:
        return {"error": f"{len(hit)} items match {item!r}", "matches": hit}
    iid, name = hit[0]
    key = stats = None
    if serial:
        row = c.execute("SELECT stats, serial FROM listings WHERE serial >= ? AND serial < ? AND stats IS NOT NULL "
                        "ORDER BY id DESC LIMIT 1", (serial, serial + "~")).fetchone()
        if not row:
            return {"error": f"no listing with serial {serial}"}
        stats, serial = json.loads(row[0]), row[1]
        key = equip_feed.copy_key(stats)
    since = f"-{float(days)} days"
    offers = []
    for at, price, bundle, seller, st, ser in c.execute(
            "SELECT julianday(s.scanned_at), l.price, l.bundle_size, s.seller, l.stats, l.serial FROM listings l "
            "JOIN scans s ON s.id = l.scan_id WHERE l.item_name = ? AND l.item_id = ? AND l.price IS NOT NULL "
            "AND julianday(s.scanned_at) >= julianday('now', ?) ORDER BY l.id", (name, iid, since)):
        if key and equip_feed.copy_key(st) != key:
            continue
        offers.append(((at - 2440587.5) * 86400, price / max(1, bundle or 1), ser or f"seller:{hash(seller)}", seller in ours))
    offers.sort()
    sales = [{"t": (t - 2440587.5) * 86400, "price": p, "ours": s in ours, "units": q or 1}
             for t, p, s, st, q in c.execute(
                 "SELECT julianday(seen_at), unit_price, seller, stats, quantity FROM sales WHERE item_name = ? AND item_id = ? "
                 "AND unit_price IS NOT NULL AND julianday(seen_at) >= julianday('now', ?) ORDER BY id", (name, iid, since))
             if not key or equip_feed.copy_key(st) == key]
    buys = []
    for t, price, fair, ser, oid in ops.execute(
            "SELECT julianday(COALESCE(done_at, created_at)), price, fair, serial, id FROM buy_orders WHERE item_id = ? "
            "AND result LIKE 'bought%' AND julianday(created_at) >= julianday('now', ?)", (iid, since)):
        if key:
            seen = c.execute("SELECT DISTINCT stats FROM listings WHERE serial = ? AND stats IS NOT NULL", (ser,)).fetchall()
            if not ser or key not in {equip_feed.copy_key(st) for st, in seen}:   # (its stats at any read: scrolled later)
                continue
        buys.append({"t": (t - 2440587.5) * 86400, "price": price, "fair": fair, "order": oid})
    fair_now, fair_hist = None, []
    if key:
        table = json.load(open(f"{data}/equip_deviation_web/equip_feed.json"))
        p = equip_feed.price_held((table.get("items") or {}).get(str(iid)), key, None, None)
        fair_now = p and p.get("sell")
    elif iid >= 2_000_000:   # (not equipment: the Fair tab's history)
        try:
            for line in open(f"{data}/fair_web/hist/{iid}.jsonl"):
                fair_hist += [[f[0] / 1000, f[1]] for f in json.loads(line).get("f", [])]
        except OSError:
            pass
        cut = time.time() - float(days) * 86400
        fair_hist = [f for f in fair_hist if f[0] >= cut]
        fair_now = fair_hist[-1][1] if fair_hist else None
    return {"item_id": iid, "name": name, "key": key, "serial": serial, "days": days, "offers": runs(offers),
            "sales": sales, "buys": buys, "fair_now": fair_now, "fair_hist": fair_hist, "at": time.time()}


# ---------- here: fetch, summarize, plot ----------

def fetch(args):
    remote = "/tmp/item_chart_pull.py"
    subprocess.run(["scp", "-q", "-i", KEY, os.path.abspath(__file__), f"{HOST}:{remote}"], check=True)
    want = _q(json.dumps([args.item, args.order, args.serial, args.days]))
    out = subprocess.run(["ssh", "-i", KEY, HOST, f"cd /srv/market/app && sudo -u market nice python3 {remote} --pull {want}"],
                         capture_output=True, text=True, timeout=600)
    if out.returncode:
        raise SystemExit(f"the server's pull failed:\n{out.stderr[-1500:]}")
    return json.loads(out.stdout)


def _q(s):
    return "'" + s.replace("'", "'\\''") + "'"


def variant_name(key):
    if not key:
        return ""
    stats, left = json.loads(key)
    return ", ".join(f"{n} {v}" for n, v in sorted(stats, key=lambda s: -s[1])) + f", {left} slots left"


def fmt(p):
    return f"{p:,.0f}"


def summary(d):
    now, day = d["at"], 86400
    live = [o for o in d["offers"] if not o["ours"] and now - o["last"] < day]
    lines = [f"{d['name']} ({d['item_id']})" + (f" — {variant_name(d['key'])}" if d["key"] else " — every copy"),
             f"  {len(d['offers'])} offers, {len(d['sales'])} sales, {len(d['buys'])} our buys in {d['days']:g} days; "
             f"fair now {fmt(d['fair_now']) if d['fair_now'] else '—'}",
             "  cheapest offers seen in the last 24 h: " + (", ".join(fmt(o["price"]) for o in sorted(live, key=lambda o: o["price"])[:5]) or "none"),
             "  last sales: " + (", ".join(f"{fmt(s['price'])}{' (ours)' if s['ours'] else ''} {time.strftime('%b %d %H:%M', time.localtime(s['t']))}"
                                          for s in d["sales"][-6:]) or "none")]
    if d["buys"]:
        lines.append("  our buys: " + ", ".join(f"#{b['order']} {fmt(b['price'])} (fair then {fmt(b['fair'] or 0)})" for b in d["buys"][-6:]))
    return "\n".join(lines)


def plot(d, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt
    from datetime import datetime
    from matplotlib.lines import Line2D
    from matplotlib.ticker import FuncFormatter
    BLUE, ORANGE, GRAY, INK, INK2, SURF = "#2a78d6", "#eb6834", "#b9b8b1", "#0b0b0b", "#52514e", "#fcfcfb"
    T = lambda s: datetime.fromtimestamp(s)   # noqa: E731  (this PC's time: Regina)
    prices = sorted([s["price"] for s in d["sales"] if not s["ours"]] + [o["price"] for o in d["offers"]])
    ref = d["fair_now"] or (prices[len(prices) // 2] if prices else 1)
    ymax = max([3 * ref] + [s["price"] for s in d["sales"]] + [b["price"] for b in d["buys"]]) * 1.05
    fig, ax = plt.subplots(figsize=(13, 5.6), facecolor=SURF)
    ax.set_facecolor(SURF)
    dropped = 0
    for o in d["offers"]:
        if o["price"] > ymax:
            dropped += 1
            continue
        col = ORANGE if o["ours"] else GRAY
        if o["last"] > o["first"]:
            ax.plot([T(o["first"]), T(o["last"])], [o["price"]] * 2, color=col, lw=3, solid_capstyle="round", zorder=5 if o["ours"] else 2)
        else:
            ax.plot([T(o["first"])], [o["price"]], marker="o", ms=5, mfc="none", mec=col, mew=1.2, zorder=2)
    few = len(d["sales"]) <= 12
    for s in d["sales"]:
        if s["ours"]:
            ax.plot([T(s["t"])], [s["price"]], "*", ms=15, color=ORANGE, mec=SURF, mew=1.5, zorder=6)
        else:
            ax.plot([T(s["t"])], [s["price"]], "o", ms=8 if few else 5, color=BLUE, mec=SURF, mew=1.5 if few else 0.8, zorder=4)
        if few:
            ax.annotate(fmt(s["price"]), (T(s["t"]), s["price"]), xytext=(6, -14), textcoords="offset points", fontsize=8, color=INK2)
    for b in d["buys"]:
        ax.plot([T(b["t"])], [b["price"]], "D", ms=7, color=ORANGE, mec=SURF, mew=1.5, zorder=6)
        if len(d["buys"]) <= 8:
            ax.annotate(f"#{b['order']} bought {fmt(b['price'])}", (T(b["t"]), b["price"]), xytext=(-6, 6),
                        textcoords="offset points", ha="right", fontsize=8, color=INK)
    if d["fair_hist"]:
        ax.plot([T(f[0]) for f in d["fair_hist"]], [f[1] for f in d["fair_hist"]], color=INK, lw=1.5, zorder=3)
    if d["fair_now"]:
        ax.axhline(d["fair_now"], color=INK2, lw=1, ls=(0, (4, 3)), zorder=1)
        ax.annotate(f"fair now: {fmt(d['fair_now'])}", (0.005, d["fair_now"]), xycoords=("axes fraction", "data"),
                    xytext=(0, 4), textcoords="offset points", fontsize=9, color=INK2)
    ax.set_ylim(0, ymax)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x / 1e6:g}M" if ymax >= 2e6 else f"{x / 1e3:g}k"))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax.grid(axis="y", color="#e6e5e0", lw=0.8)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.set_title(f"{d['name']}" + (f" — {variant_name(d['key'])}" if d["key"] else " — every copy") +
                 f"  ·  last {d['days']:g} days, Regina time", loc="left", fontsize=12, color=INK)
    if dropped:
        ax.text(1.0, 1.01, f"{dropped} offers over {fmt(ymax)} not shown", transform=ax.transAxes, ha="right", va="bottom",
                fontsize=8, color=INK2)
    h = [Line2D([], [], color=GRAY, lw=3, label="offer (bar: seen from–to; ring: seen once)"),
         Line2D([], [], marker="o", ls="", color=BLUE, ms=7, label="sale"),
         Line2D([], [], color=ORANGE, lw=3, marker="*", ms=11, label="ours: bought (diamond), listed (bar), sold (star)")]
    if d["fair_hist"]:
        h.append(Line2D([], [], color=INK, lw=1.5, label="fair over time"))
    if d["fair_now"]:
        h.append(Line2D([], [], color=INK2, lw=1, ls=(0, (4, 3)), label="fair now"))
    fig.legend(handles=h, loc="lower center", ncol=3, frameon=False, fontsize=9)
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    fig.savefig(path, dpi=110, facecolor=SURF)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("item", nargs="?", help="item name (or part of it) or item id")
    ap.add_argument("--order", type=int, help="our buy order's number: its copy's variant")
    ap.add_argument("--serial", help="a copy's serial (or its start): its variant")
    ap.add_argument("--days", type=float, default=30)
    ap.add_argument("--pull", help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.pull:   # (on the server)
        print(json.dumps(pull(*json.loads(a.pull))))
        return
    if not a.item and not a.order:
        ap.error("an item or --order")
    try:
        import matplotlib  # noqa: F401
    except ImportError:
        if os.path.exists(RESEARCH_PY) and os.path.abspath(sys.prefix) != os.path.dirname(os.path.dirname(RESEARCH_PY)):
            os.execv(RESEARCH_PY, [RESEARCH_PY] + sys.argv)
        raise SystemExit("no matplotlib here (pip install matplotlib, or run with .venv-research)")
    t0 = time.time()
    d = fetch(argparse.Namespace(item=a.item or "", order=a.order, serial=a.serial, days=a.days))
    if d.get("error"):
        raise SystemExit(d["error"] + ("".join(f"\n  {i} {n}" for i, n in d.get("matches", []))))
    out = os.path.join(ROOT, "research", "item_charts")
    os.makedirs(out, exist_ok=True)
    base = os.path.join(out, re.sub(r"\W+", "_", d["name"]).strip("_") + (f"_{(d['serial'] or '')[:8]}" if d["key"] else ""))
    plot(d, base + ".png")
    with open(base + ".csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["what", "time", "until", "price", "ours", "reads_or_order"])
        fmt_t = lambda s: time.strftime("%Y-%m-%d %H:%M", time.localtime(s))   # noqa: E731
        w.writerows(["offer", fmt_t(o["first"]), fmt_t(o["last"]), o["price"], o["ours"], o["reads"]] for o in d["offers"])
        w.writerows(["sale", fmt_t(s["t"]), "", s["price"], s["ours"], ""] for s in d["sales"])
        w.writerows(["our buy", fmt_t(b["t"]), "", b["price"], True, b["order"]] for b in d["buys"])
        w.writerows(["fair", fmt_t(f[0]), "", round(f[1]), "", ""] for f in d["fair_hist"])
    print(summary(d))
    print(f"  {base}.png\n  {base}.csv\n  ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
