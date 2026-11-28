"""Tables from eq_r.py's copies: the chance a listed copy sells in its first day and first 3 days, by what was known
when it was listed."""
import pickle, sys
d = pickle.load(open(sys.argv[1], "rb")); rows, end = d["rows"], d["end"]
D = 86400.0
rows = [r for r in rows if r["t0"] <= end - 3 * D]   # (3 days to follow)


def sell(sub, days):
    """Actuarial chance of selling within `days` (a copy last seen unsold before then counts half)."""
    surv = 1.0
    for a in range(days):
        risk = ev = 0.0
        for r in sub:
            A, B = r["t0"] + a * D, r["t0"] + (a + 1) * D
            if (r["ts"] is not None and r["ts"] < A) or (r["ts"] is None and r["tl"] < A):
                continue
            if r["ts"] is not None and r["ts"] < B:
                risk += 1; ev += 1
            else:
                risk += 1 if (r["ts"] is not None or r["tl"] >= B) else 0.5
        surv *= 1 - (ev / risk if risk else 0)
    return 1 - surv


def table(title, splits, base=None):
    print("\n" + title)
    for name, f in splits:
        sub = [r for r in (base or rows) if f(r)]
        if len(sub) >= 40:
            print(f"   {name:44s} {len(sub):7,d} copies | day 1 {100 * sell(sub, 1):5.1f}% | 3 days {100 * sell(sub, 3):5.1f}%")


print(f"{len(rows):,} listed copies with 3 days to follow")
rf = lambda r: r["p0"] / r["f"]
table("A. BY FIRST PRICE / FAIR", [(n, (lambda a, b: lambda r: a <= rf(r) < b)(a, b)) for n, a, b in
      (("under 0.6", 0, .6), ("0.6-0.8", .6, .8), ("0.8-0.95", .8, .95), ("0.95-1.05", .95, 1.05), ("1.05-1.3", 1.05, 1.3), ("1.3-2", 1.3, 2), ("2+", 2, 1e9))])
near = [r for r in rows if 0.8 <= rf(r) < 1.1]
table("B. PRICED 0.8-1.1 OF FAIR, BY IDENTICAL SALES IN THE 3 DAYS BEFORE", [(n, (lambda a, b: lambda r: a <= r["n3"] < b)(a, b)) for n, a, b in
      (("none", 0, 1), ("1-2", 1, 3), ("3-5", 3, 6), ("6-11", 6, 12), ("12+", 12, 1e9))], near)
table("C. PRICED 0.8-1.1 OF FAIR, BY THE NEWEST IDENTICAL SALE'S AGE", [(n, (lambda a, b: lambda r: r["age"] is not None and a <= r["age"] < b)(a, b)) for n, a, b in
      (("under 6 h", 0, .25), ("6-24 h", .25, 1), ("1-3 d", 1, 3), ("3-7 d", 3, 7), ("7 d+", 7, 1e9))], near)
rc = lambda r: r["p0"] / r["c_other"] if r["c_other"] else None
table("D. PRICED 0.8-1.1 OF FAIR, AGAINST THE CHEAPEST IDENTICAL COPY ANOTHER SELLER HAD UP", [
    ("no other copy up", lambda r: r["c_other"] is None),
    ("the cheapest (at or under the other)", lambda r: rc(r) is not None and rc(r) <= 1.0),
    ("up to 10% over the cheapest", lambda r: rc(r) is not None and 1.0 < rc(r) <= 1.1),
    ("10-30% over", lambda r: rc(r) is not None and 1.1 < rc(r) <= 1.3),
    ("30-100% over", lambda r: rc(r) is not None and 1.3 < rc(r) <= 2),
    ("2x+ over", lambda r: rc(r) is not None and rc(r) > 2)], near)
table("E. PRICED 0.8-1.1 OF FAIR, BY HOW MANY IDENTICAL COPIES OTHERS HAD UP", [(n, (lambda a, b: lambda r: a <= r["n_other"] < b)(a, b)) for n, a, b in
      (("0", 0, 1), ("1", 1, 2), ("2-3", 2, 4), ("4-7", 4, 8), ("8+", 8, 1e9))], near)
cheap = [r for r in rows if r["c_other"] is None or rc(r) <= 1.0]
table("F. THE CHEAPEST COPY UP (OR THE ONLY ONE), BY PRICE / FAIR", [(n, (lambda a, b: lambda r: a <= rf(r) < b)(a, b)) for n, a, b in
      (("under 0.6", 0, .6), ("0.6-0.8", .6, .8), ("0.8-0.95", .8, .95), ("0.95-1.05", .95, 1.05), ("1.05-1.3", 1.05, 1.3), ("1.3+", 1.3, 1e9))], cheap)
table("G. PRICED 0.8-1.1 OF FAIR: SALES IN 3 DAYS x CHEAPEST OR NOT", [
    (f"{n}, {m}", (lambda a, b, g: lambda r: a <= r["n3"] < b and g(r))(a, b, g))
    for n, a, b in (("no sale in 3 d", 0, 1), ("1-5 sales", 1, 6), ("6+ sales", 6, 1e9))
    for m, g in (("cheapest or alone", lambda r: r["c_other"] is None or rc(r) <= 1.0), ("10%+ over the cheapest", lambda r: rc(r) is not None and rc(r) > 1.1))], near)
