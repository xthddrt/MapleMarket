"""The equipment fair model's "copies to price" (research/equip_scrolled: data.build's queries, cells.Data.real): a listed
copy is priced like a sale from the earlier identical sales, never from itself or its own listing, and never counts as
a sale for anything else (owner, 2026-11-17: the equipment fair model for the website). Offline: a made-up item.

    .venv-research/bin/python tests/test_equip_model.py      ends with FAILURES: n
"""
import json
import math
import os
import sys

import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(REPO, "research", "equip_scrolled"), os.path.join(REPO, "research", "rooms")]
import cells  # noqa: E402
import fundamental as fu  # noqa: E402
import model  # noqa: E402

H = cells.H
st = lambda a, left: json.dumps({"Weapon Attack": {"value": a}, "Remaining Enhancements": {"value": left}})
row = lambda i, t, price, a, left, **kw: dict({
    "id": i, "item": 1, "name": "x", "type": "Gloves", "t": t * H, "price": price, "N": 5, "L": left, "k": None,
    "final": {"WATK": a}, "typical": int(a == 0 and left == 5), "B": {}, "scroll": {}}, **kw)


def data(with_query):
    rows = [row(1, 10, 100, 2, 0), row(2, 20, 200, 2, 0), row(3, 40, 400, 2, 0),      # identical finished copies sold
            row(4, 5, 1000, 0, 5), row(5, 6, 1000, 0, 5), row(6, 7, 1000, 0, 5)]      # clean normal copies sold
    if with_query:   # a copy listed at 30 h for 5 (a listed copy: its own seller and serial), and a clean one at 30 h
        rows += [row(-1, 30, 5, 2, 0, q=True, seller="z", serial="q1"), row(-2, 30, 7, 0, 5, q=True, seller="z", serial="q2")]
    d = {"rows": rows, "typ": {1: {"WATK": 0}}, "fams": {"Gloves": [{"stat": "WATK", "unit": 1}]}}
    keys = {i: (f"seller{i}", f"s{i}") for i in range(1, 7)}
    listings = [(1, st(2, 0), 5, "q1", 29 * H, "z|1|1", "z"),        # the copy's own listing: never its quote
                (1, st(2, 0), 6, "q9", 29 * H, "z|1|1", "z")]        # its seller's other identical copy
    return cells.Data(d, listings, keys, {})


checks = []
D, D0 = data(True), data(False)
q = [i for i, r in enumerate(D.rows) if r.get("q")]
S, n = D.sales_comp(seller=False, serial=False)
checks.append(("the listed copy is priced from the 2 earlier identical sales (100 and 200), not the later one, not itself",
               (int(n[q[0]]), round(float(S[q[0]]), 6)), (2, round((2 + math.log10(200)) / 2, 6))))
A, na = D.ask_comp(10, seller=False)
checks.append(("its own listing and its seller's other identical copy are not its quotes", int(na[q[0]]), 0))
checks.append(("with the seller's they would be (the other copy only: its own never)", int(D.ask_comp(10)[1][q[0]]), 1))
S0, n0 = D0.sales_comp(seller=False, serial=False)
checks.append(("the sales' own comparables are the same with and without the listed copies",
               [(int(a), None if np.isnan(b) else round(float(b), 6)) for a, b in zip(n[:6], S[:6])],
               [(int(a), None if np.isnan(b) else round(float(b), 6)) for a, b in zip(n0, S0)]))
checks.append(("a listed copy never counts as a sale: real is False for it only", list(D.real), [True] * 6 + [False] * 2))
b, b0 = fu.clean_price(D), fu.clean_price(D0)
checks.append(("the clean price: from the clean normal SALES (1,000), the listed clean copy at 7 changes nothing",
               ([round(float(x), 6) for x in b[:3]], round(float(b[q[0]]), 6)), ([round(float(x), 6) for x in b0[:3]], 3.0)))
lo, hi = fu.bounds(D)
lo0, hi0 = fu.bounds(D0)
checks.append(("rule 3's bounds of the sales are the same with and without the listed copies",
               (list(np.round(lo[:6], 6)), list(np.round(hi[:6], 6))), (list(np.round(lo0, 6)), list(np.round(hi0, 6)))))
checks.append(("model.source: 5+ sales, 1-4 sales, asks, formula", list(model.source(np.array([7, 2, 0, 0]), np.array([0, 3, 4, 0]))), [0, 1, 2, 3]))

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
