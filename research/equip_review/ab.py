"""Proposals A and B beside proposal 1 (no unsold-copy cap) on review.py's replay (owner, 2026-12-09: "test A and B and
show me what it looks like"):
  A  the chance it sells on the sales N as of the variant's newest sale, not faded to now: equip_feed.price's own
     n_new (the median window's), N x 2^((now - newest sale) / F.HALF_MS); the bid flat between sales
  B  no chance term: bid = S(list fair) x list fair
  C  A on the fair, not on our list fair: no cut to another seller's cheaper ask (under 10 sales) in the bid; the
     store's list price, MIN_FAIR and the profit check keep it (owner, 2026-12-09: "Test C"). An offer's fair: the
     higher of its own list fair and the hour's fair (shortcut: the hour's table fair counts the offering seller's own
     sales, price() leaves them out; they differ only when that seller sold this variant)
Each under the 12.5% line as the replay recorded it. Adds bidA, bidB, bidC to each line point and A, B, C to each offer (0 no,
1 buys, 2 under its bid but refused by the line). The newest sale: the variant's newest sale read by then, ours too
(shortcut: the table's "nt" is the newest sale its last run counted, up to an hour behind; this takes the exact one).

    .venv/bin/python research/equip_review/ab.py <review.json> <out.json>
"""
import bisect
import json
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path[:0] = [REPO]
import buy_rule as BR  # noqa: E402
import equip_feed as EF  # noqa: E402
import fair_formula as F  # noqa: E402

LINE = 0.875


def bid(sell, ch):
    base = sell * ch
    return EF.share(base) * base


def n_of(ch):
    """The sales N back from a chance N / (N + A)."""
    return EF.CHANCE_A * ch / (1 - ch) if ch < 1 else 1e9


def main(src, out):
    d = json.load(open(src))
    for v in d["variants"]:
        ts = sorted(s[0] for s in v["sales"])
        newest = lambda t: ts[bisect.bisect_right(ts, t) - 1] if bisect.bisect_right(ts, t) else None   # noqa: E731
        lines = [r for r in v["line"] if r[1] is not None]
        lt = [r[0] for r in lines]
        base_ok = EF.BASE_ANY_FAIR.get(v["item"]) == v["key"].split("|", 1)[1]
        for r in v["line"]:
            if r[1] is None:
                r += [None, None, None]
                continue
            at, sell, N = r[0], r[2], r[7]
            nt = newest(at)
            na = N * 2 ** (max(0.0, at - nt) / F.HALF_MS) if nt else N
            r += [round(bid(sell, na / (na + EF.CHANCE_A))), round(bid(sell, 1.0)), round(bid(r[1], na / (na + EF.CHANCE_A)))]
        for o in v["offers"]:
            if o[2] is None or o[7] is None:
                o += [0, 0, 0]
                continue
            t, price, sell, ch, low = o[0], o[1], o[7], o[8], o[9]
            ok = (sell >= EF.MIN_FAIR or base_ok) and BR.lot_pays(False, sell, price)
            nt = newest(t)
            na = n_of(ch) * 2 ** (max(0.0, t - nt) / F.HALF_MS) if nt else n_of(ch)
            line_no = low is not None and price > LINE * low
            li = bisect.bisect_right(lt, t) - 1
            fair = max(sell, lines[li][1]) if li >= 0 else sell
            for b in (bid(sell, na / (na + EF.CHANCE_A)), bid(sell, 1.0), bid(fair, na / (na + EF.CHANCE_A))):
                yes = ok and price <= b
                o.append(int(yes) + int(yes and line_no))
    json.dump(d, open(out, "w"), separators=(",", ":"))
    n = lambda i, c: sum(1 for v in d["variants"] for o in v["offers"] if len(o) > i and o[i] == c)   # noqa: E731
    print(f"offers taken, line included: proposal 1 {n(10, 1)}, A {n(11, 1)}, B {n(12, 1)}, C {n(13, 1)} "
          f"(refused by the line: {n(10, 2)}, {n(11, 2)}, {n(12, 2)}, {n(13, 2)})")


if __name__ == "__main__":
    main(*sys.argv[1:3])
