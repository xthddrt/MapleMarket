"""run.py's buys under other rules: every rule here bids at or under the simple one, so its buys are among these rows.
    .venv/bin/python research/simple_bid/analyse.py <rows.json>
P&L: 0.97 x the average of the next 3 identical sales (2 or 1 when that is all) less the price, times the units; unsold: no
identical sale after it by the tape's end. On the buy lists only (row "on"): a joke price (Mushroom Spore) makes the rest unreadable."""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import pricing as P  # noqa: E402


def load(path):
    d = json.load(open(path))
    for r in d["rows"]:
        nx = [x[1] for x in r["next"]]
        r["cost"] = r["each"] * r["units"]
        r["pl"] = r["units"] * (0.97 * sum(nx) / len(nx) - r["each"]) if nx else None
    return d, [r for r in d["rows"] if r["on"]]


def live(r):
    """Today's whole rule (12-21), its offers of the hour the tape's first reads."""
    k = r["kind"]
    b = min(r["lower"], r["cl"] or r["lower"])
    b = P.cut(k, b, r["low"])[0]
    bid = P.bid(k, b, r["chance"], r["new"], fair=r["lower"]) * P.sales_share(k, r["n"])
    return r["each"] <= bid and not (r["low"] and r["each"] > P.BUY_LINE * r["low"])


def by_sales(a):
    """0.80 x list x n / (n + a), n the identical sales known."""
    return lambda r: r["each"] <= 0.80 * r["lower"] * r["n"] / (r["n"] + a)


RULES = {"simple": lambda r: True, "live": live, "n/(n+1)": by_sales(1), "n/(n+2)": by_sales(2), "n/(n+3)": by_sales(3), "n/(n+5)": by_sales(5)}


def total(X):
    sold, un = [r for r in X if r["pl"] is not None], [r for r in X if r["pl"] is None]
    lose = [r for r in sold if r["pl"] < 0]
    return {"n": len(X), "spent": sum(r["cost"] for r in X), "pl": sum(r["pl"] for r in sold), "lose": len(lose), "lost": sum(r["pl"] for r in lose),
            "unsold": len(un), "stuck": sum(r["cost"] for r in un)}


if __name__ == "__main__":
    _, R = load(sys.argv[1])
    for lab, X in (("all", R), ("equipment", [r for r in R if r["kind"] == "Equipment"]), ("items", [r for r in R if r["kind"] != "Equipment"])):
        for name, f in RULES.items():
            t = total([r for r in X if f(r)])
            print(f"{lab:10} {name:8} {t['n']:6,} buys, spent {t['spent'] / 1e6:6.0f}M, P&L {t['pl'] / 1e6:6.1f}M, {t['lose']:5,} losers {t['lost'] / 1e6:6.1f}M, "
                  f"{t['unsold']:5,} unsold {t['stuck'] / 1e6:5.1f}M")
