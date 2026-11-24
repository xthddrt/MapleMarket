"""research/optimize/export_equip_deviation.py on a made-up model output: the Equipment deviation tab's rows (one per
listed copy of the last 24 h, our own offers / time-limited / unpriced copies left out, sd from the copy's own sigma,
no seller name anywhere) and the Fair tab's factors (owner, 2026-11-17). Offline.

    .venv-research/bin/python tests/test_equip_deviation.py      ends with FAILURES: n
"""
import json
import os
import sys

import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "research", "optimize"))
import export_equip_deviation as E  # noqa: E402

HR = 3600 * 1000
T = 1_800_000_000_000
row = lambda i, t, price, final, left, seller=None, q=False: {"id": i, "item": 1, "name": "Work Gloves", "t": T + t * HR, "price": price,
                                                              "N": 5, "L": left, "final": final, "seller": seller, **({"q": True} if q else {})}
rows = [row(1, -30, 1000, {"WDEF": 6}, 5), row(2, -2, 1100, {"WDEF": 6}, 5),                 # two sales (one in the window)
        row(-1, -1, 500, {"WDEF": 6, "WATK": 6}, 2, "SecretSeller", True),                   # listed: half of fair
        row(-2, -1, 100, {"WDEF": 6}, 5, "Thrifty", True),                                   # our own offer
        row(-3, -1, 100, {"WDEF": 6}, 5, "SecretSeller", True),                              # time-limited
        row(-4, -1, 100, {"WDEF": 5}, 5, "SecretSeller", True),                              # the model has no price
        row(-5, -40, 100, {"WDEF": 6}, 5, "SecretSeller", True)]                             # first seen before the window
for r, c, k in zip(rows, (0, 0, 1, 0, 0, 2, 0), ("s1", "s2", "q1", "q2", "q3", "q4", "q5")):
    r["cell"], r["serial"] = c, k
rows[1]["seller"] = "OtherSeller"
real = np.array([not r.get("q") for r in rows])


class FakeD:   # (what evidence() and item_sales() read of cells.Data)
    finals = {1: [({"WDEF": 6}, 5), ({"WDEF": 6, "WATK": 6}, 2), ({"WDEF": 5}, 5)]}
    ak = [(np.zeros(0), np.zeros(0, bool))] * 7
m = {"rows": rows, "real": real, "typ": {1: {"WDEF": 6.0}}, "seg": np.array([0, 0, 3, 0, 0, 1, 0]), "y": np.log10([r["price"] for r in rows]),
     "fair": np.array([3.0, 3.0, 3.0, 3.0, 3.0, np.nan, 3.0]), "base": np.array([3.0, 3.0, 2.0, 3.0, 3.0, 3.0, 3.0]),
     "src": np.array(["sales", "sales", "formula", "sales", "sales", "formula", "sales"]), "ns": np.array([0, 1, 0, 2, 2, 0, 2]),
     "na": np.zeros(7, int), "sigma": np.full(7, np.log10(2) / 2),
     "info": {-1: ("linux", 3, 7, None, T), -2: ("linux", 1, 1, None, T), -3: ("linux", 1, 1, "2026-12-01", T), -4: ("linux", 1, 1, None, T),
              -5: ("linux", 1, 1, None, T - 40 * HR)},
     "listing": {11: 2, 12: 2, 13: 5},
     "D": FakeD(), "F": np.full(7, 3.2), "G": np.full(7, 3.0), "nb": {2: np.array([0, 1])}, "lo": np.full(7, -np.inf),
     "hi": np.full(7, np.inf), "lo_c": np.full(7, -1), "hi_c": np.full(7, -1), "asks_used": np.zeros(7, bool),
     # (what the model returns since the ladder and the ident rule of 2026-11-20 / 21; no copy here has 3 identical sales)
     "ident": np.zeros(7, bool), "rule3": np.full(7, np.nan), "start": np.zeros(7), "wa": np.zeros(7),
     "S": np.full(7, np.nan), "A": np.full(7, np.nan), "S5": np.full(7, np.nan)}
m["lo"][2], m["lo_c"][2] = 3.1, 0     # (a worse copy's sales lift the formula's 1,000 to 1,259)
m["D"].ak = list(m["D"].ak)
m["D"].ak[2] = (np.log10([900.0, 1000.0, 1200.0, 400.0]), np.array([False, False, False, True]))
m["asks_used"][2] = True
d = E.build(m)
R = [dict(zip(d["cols"], r)) for r in d["rows"]]
checks = [("two rows, the listed copy and the window's sale: our own, the time-limited, the unpriced and the one from before the window are left out",
           (len(R), d["meta"]["n"], d["meta"]["n_timed"], d["meta"]["n_unpriced"]), (2, 2, 1, 1)),
          ("the row: price 500 against fair 1,000 with sigma log10(2)/2 is 2 sd under; from the formula; 1 sale of the item in 24 h",
           [(r["item"], r["copy"], r["kind"], r["price"], r["fair"], r["sd"], r["src"], r["s24"], r["pc"], r["ch"], r["rm"]) for r in R],
           [("Work Gloves", "+6 WATK · 2/5 slots", "slots left", 500, 1000, -2.0, "formula", 1, "linux", 3, 7),
            ("Work Gloves", "normal stats · 5/5 slots", "clean", 1100, 1000, 0.28, "sales", 1, None, None, None)]),   # (the sale of the last 24 h)
          ("the seller's name is in the export (owner, 2026-11-17: \"you don't hide seller\")", (R[0]["seller"], R[0]["shop"]), ("SecretSeller", None)),
          ("copy_label: a normal clean copy", E.copy_label(rows[0], {"WDEF": 6.0}), "normal stats · 5/5 slots"),
          ("evidence: the asks used (the same seller's left out), the clean price, the formula, the moved price and the 2 nearby sales",
           R[0]["ev"], {"a": [900, 1000, 1200], "an": 3, "ap": 919, "wa": 0.0, "b": 100, "f": 1585, "g": 1000, "nb": [0, 1]}),
          ("the item's sales for the page: time order, price, cell, anonymous seller and copy numbers; each cell's label",
           (d["sales"]["1"], d["cells"]["1"]),
           ([[T - 30 * HR, 1000, 0, -1, 0, None, None, None, None, None], [T - 2 * HR, 1100, 0, 0, 1, "OtherSeller", None, None, None, None]],
            ["normal stats · 5/5 slots", "+6 WATK · 2/5 slots", "-1 WDEF · 5/5 slots"])),
          ("the cheapest identical copy another seller listed (the same seller's 400 left out)", R[0]["c1"], 900),
          ("the offer's own numbers: item, cell, the seller's and the copy's anonymous numbers (not among the sales')",
           (R[0]["iid"], R[0]["cell"], R[0]["sn"], R[0]["kn"]), (1, 1, -1, -1))]
d2 = E.build(m, details={2: ("Cheap gloves", 7, 3, T - 3 * HR)}, shops={2: "All must go"})
checks.append(("with the snapshot's details: the offer's shop, and each sale's shop, channel, room and earliest sale time",
               (dict(zip(d2["cols"], d2["rows"][0]))["shop"], d2["sales"]["1"][1][5:]),
               ("All must go", ["OtherSeller", "Cheap gloves", 7, 3, T - 3 * HR])))
sale, listing = E.factors(m)
checks.append(("factors: fair / the clean price, with the source; every reading of a listed copy; none for the unpriced one",
               (sale, listing), ({1: (1.0, "sales"), 2: (1.0, "sales")}, {11: (10.0, "formula"), 12: (10.0, "formula")})))

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
