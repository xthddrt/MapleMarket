"""The buy rule by trading mesos (buy_rule.py; owner, 2026-10-12) and its use in buyer.on_page, on the committed
parameters (research/optimize/mesos_filter_params.json) and made-up pages. No game, no network: orders and clicks are
stubbed. Prints each case and ends with "FAILURES: n"."""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import buy_rule as BR
import buyer
import orders
sent = []
orders.send = lambda order: sent.append(order)        # (never a real order)
orders.sends_orders = lambda: False

MF = json.load(open(os.path.join(ROOT, "research", "optimize", "mesos_filter_params.json"), encoding="utf-8"))
MF.update(trading_mesos=400_000, rule="mesos")
checks = []


def check(name, got, want):
    checks.append((name, got, want))


# ---- the formulas
th = MF["theta"]
mu, nu = BR.mu_nu(400_000, MF)
check("MU, NU at 400k from the constants",
      (round(mu, 3), round(nu, 6)),
      (round(th["mu_hi"] * 4e5 / (4e5 + th["M_half"]), 3), round(th["nu_ref"] * (1e6 / 4e5) ** th["alpha"], 6)))
check("M is capped at m_cap", BR.mu_nu(1e9, MF), BR.mu_nu(MF["m_cap"], MF))


def piece_limit(F, M):
    """The highest price the rule pays for a piece: net - p = (MU + NU p)(D + h), net = what the store's real price
    (buy_rule.store_price, rounded down) nets after the fee."""
    mu_, nu_ = BR.mu_nu(M, MF)
    T = MF["D"] + MF["h_piece"]
    net = (1 - MF["fee"]) * BR.store_price(F, MF["loc"])
    return min(MF["cap"] * F, (net - mu_ * T) / (1 + nu_ * T))


for F, M in ((30_000, 400_000), (100_000, 1_000_000), (10_000, 2_000_000)):
    p = piece_limit(F, M)
    check(f"piece, fair {F:,}, M {M:,}: bought just under its limit {p:,.0f}, not just over",
          (BR.units(MF, False, 1, F, p - 1, 0, M), BR.units(MF, False, 1, F, p + 1, 0, M)), (1, 0))
check("never above cap x fair", BR.units(MF, False, 1, 100_000, 0.76 * 100_000, 0, 3e6), 0)
check("a cheap piece isn't worth a slot with plenty of mesos (fair 10k at 0.40 x fair, M 2M)",
      BR.units(MF, False, 1, 10_000, 4_000, 0, 2e6), 0)
check("...but is with little mesos? no: with little mesos the bar is a deep discount (fair 10k at 0.40, M 100k)",
      BR.units(MF, False, 1, 10_000, 4_000, 0, 1e5), 1)
# stacks: the first unit pays for the slot, more units ride it
F, p = 20_000, 0.65 * 20_000
first, extra = BR.units(MF, True, 1, F, p, 0, 1e6), BR.units(MF, True, 1, F, p, 3, 1e6)
check("scroll at 0.65 x fair (20k), M 1M: no first unit, but an extra unit onto a held stack of 3", (first, extra), (0, 1))
check("a stack offer: units up to s_max - s0", BR.units(MF, True, 50, 20_000, 9_000, 0, 1e6) <= MF["s_max"], True)
check("nothing beyond s_max", BR.units(MF, True, 5, 20_000, 9_000, MF["s_max"], 1e6), 0)
anys = BR.units_any_stack(MF, True, 5, 20_000, 13_000, 1e6)
check("any-stack (order PCs) covers every stack size", all(anys >= BR.units(MF, True, 5, 20_000, 13_000, s, 1e6)
                                                          for s in range(MF["s_max"])), True)

# ---- buyer.on_page with the rule live
SCROLL, NXP = 2040001, 1002186
FEED = {SCROLL: {"item_id": SCROLL, "kind": "stackable", "fair": 20_000.0, "buy_limit": 15_000.0, "sell_at": 20_000.0,
                 "sigma_log10": 0.1, "stock_cap": None, "slot_units": 100, "n_sales": 50},
        NXP: {"item_id": NXP, "kind": "NX piece", "fair": 30_000.0, "buy_limit": 22_500.0, "sell_at": 30_000.0,
              "sigma_log10": 0.08, "stock_cap": None, "slot_units": 1, "n_sales": 50}}
MFB = dict(MF, trading_mesos=1_000_000)          # (the buyer cases at M = 1,000,000)
META = {"snapshot_ms": 0, "buy_filter_slot_gain": 5000, "min_sales": 10, "mesos_filter": MFB}
buyer.traded = lambda item_id: True
buyer.feed = lambda: FEED
buyer._feed["meta"] = META


def item(item_id, price, qty=1, pos=0):
    return {"item_name": str(item_id), "item_id": item_id, "price": price, "bundle_size": 1, "quantity": qty, "sold": 0,
            "name_checked": True, "price_checked": True, "item_id_checked": True, "position": pos}


def dry(items, sends=False):
    log = tempfile.NamedTemporaryFile(delete=False, suffix=".jsonl").name
    buyer.DRY_LOG, buyer._held = log, {}
    buyer.settings = lambda: (False, False)
    orders.sends_orders = lambda: sends
    buyer.sr.CURRENT_SIGN = (400, 300) if sends else None
    sent.clear()
    buyer.on_page(items, 0, None, (0, 0), "Tester", 1)
    out = [json.loads(x) for x in open(log, encoding="utf-8")]
    os.remove(log)
    orders.sends_orders = lambda: False
    return out


lim = BR.limit_price(MFB, False, 30_000, buyer.trading_mesos(MFB))   # (the trigger, at the M the buyer uses)
out = dry([item(NXP, int(lim) - 50), item(NXP, int(lim) + 500, pos=1)])
check("buyer, rule live: NX piece under the rule's limit is a would-buy, over it isn't even logged",
      [(r["slot"], r["units"], r["skipped"], r["rule"]) for r in out], [(1, 1, None, "mesos")])
out = dry([item(SCROLL, 9_000, qty=20)])
check("buyer: a scroll stack offer the rule takes: the whole 20 (no unit limit)",
      [(r["units"], r["skipped"]) for r in out], [(20, None)])
out = dry([item(SCROLL, 12_500, qty=3)], sends=True)
check("order PC: a scroll under the trigger's limit is ordered",
      ([(r["skipped"]) for r in out], len(sent) == 1 and sent[0]["units"] >= 1), ([None], True))
check("units_trigger: a scroll under the limit -> the whole offer (no limit); over -> 0; an NX piece under its limit -> 1",
      (BR.units_trigger(MF, True, 100, 20_000, 12_500, 1e6), BR.units_trigger(MF, True, 100, 20_000, 19_000, 1e6),
       BR.units_trigger(MF, False, 1, 30_000, 15_000, 1e6)),
      (100, 0, 1))
# ---- the trigger of 2026-10-16 (owner: slot charge A x [1 + (sqrt(M / 2M) - 1) x max(0, 1 - fair / 100k)], A 9,000 a
# piece / 2,000 a scroll unit; k 0.20 at any M; cap 0.80 x fair)
net = lambda F: 0.97 * BR.store_price(F, MF["loc"])
check("k is 0.20 at any trading mesos (no longer looser with more)", (BR.k_of(5e5), BR.k_of(2e6), BR.k_of(4e6)),
      (0.2, 0.2, 0.2))
check("slot charge: A at 2M at any fair; at 4M x sqrt(2) for the cheapest, x (1 + 0.414 x 0.5) at 50k, A at 100k+",
      tuple(round(BR.slot_charge(st, M, F)) for st, M, F in ((True, 2e6, 5_000), (False, 2e6, 30_000), (True, 4e6, 0),
                                                              (False, 4e6, 0), (True, 4e6, 50_000), (False, 4e6, 100_000),
                                                              (True, 6e6, 250_000))),
      (2_000, 9_000, round(2_000 * 2 ** 0.5), round(9_000 * 2 ** 0.5), round(2_000 * (1 + (2 ** 0.5 - 1) * 0.5)), 9_000,
       2_000))
check("owner 2026-10-16: the Choco Candy Cookie at 242,000 (fair 329,999) is bought at 3M and 4M",
      (BR.is_buy(MF, False, 329_999, 242_000, 3e6), BR.is_buy(MF, False, 329_999, 242_000, 4e6)), (True, True))
for M in (2e6, 4e6):
    for F in (5_000, 20_000, 100_000):
        for st in (True, False):
            a = (2_000 if st else 9_000) * (1 + ((M / 2e6) ** 0.5 - 1) * max(0.0, 1 - F / 100_000))
            lim_ = BR.limit_price(MF, st, F, M)
            check(f"{'scroll' if st else 'NX piece'} fair {F:,} at {M / 1e6:.0f}M: the limit is (net - {a:,.0f}) / 1.2, capped at "
                  "0.80 x fair, never under 0.35 x fair", round(lim_, 6), round(max(0.35 * F, min(0.80 * F, (net(F) - a) / 1.2)), 6))
            if lim_ > 2:
                check(f"{'scroll' if st else 'NX piece'} fair {F:,} at {M / 1e6:.0f}M: bought just under the limit, not just over",
                      (BR.is_buy(MF, st, F, lim_ - 1, M), BR.is_buy(MF, st, F, lim_ + 1, M)), (True, False))
d = lambda st, F, M: 1 - BR.limit_price(MF, st, F, M) / F   # (the discount off fair needed)
check("owner 2026-10-16: under 100k fair the discount needed rises with mesos, the more the cheaper (scrolls and NX alike)",
      tuple(x for st in (True, False) for x in (d(st, 10_000 if st else 30_000, 2e6) < d(st, 10_000 if st else 30_000, 4e6),
            d(st, 10_000 if st else 30_000, 4e6) - d(st, 10_000 if st else 30_000, 2e6) > d(st, 60_000, 4e6) - d(st, 60_000, 2e6) > 0)),
      (True, True, True, True))
check("... and at 100k+ fair it's the same at any mesos (scrolls and NX)",
      tuple(round(d(st, F, 2e6), 9) == round(d(st, F, M), 9) for st in (True, False) for F in (100_000, 300_000)
            for M in (3e6, 4e6, 6e6)), (True,) * 12)
check("... and falls as fair rises (scrolls 5k / 10k / 50k / 300k at 3M)",
      d(True, 5_000, 3e6) > d(True, 10_000, 3e6) > d(True, 50_000, 3e6) > d(True, 300_000, 3e6), True)
check("owner 2026-10-16: 65% off fair is always a buy: a cheap NX piece (fair 10k, its margin can't pay the 9,000 slot "
      "charge) at 3,500 at 2M and 6M, a 5k scroll at 1,750 at 6M; 3,501 not",
      (BR.limit_price(MF, False, 10_000, 2e6), BR.is_buy(MF, False, 10_000, 3_500, 2e6), BR.is_buy(MF, False, 10_000, 3_500, 6e6),
       BR.is_buy(MF, True, 5_000, 1_750, 6e6), BR.is_buy(MF, False, 10_000, 3_501, 2e6)), (3_500.0, True, True, True, False))
check("cap 0.80 x fair (owner, 2026-10-14): a 1M-fair scroll's own limit (~76%) isn't cut off; above 0.80 never",
      (round(BR.limit_price(MF, True, 1_000_000, 2e6) / 1_000_000, 2), BR.is_buy(MF, True, 1_000_000, 810_000, 1e5)),
      (0.76, False))
lowFEED = dict(FEED)
lowFEED[NXP] = dict(FEED[NXP], n_sales=5)
buyer.feed = lambda: lowFEED
out = dry([item(NXP, 10_000)])
check("buyer: the 10-sale minimum still applies", [r["skipped"][:12] for r in out], ["fewer than 1"])
buyer.feed = lambda: FEED
META_LIMIT = dict(META, mesos_filter=dict(MFB, rule="limit"))
buyer._feed["meta"] = META_LIMIT
out = dry([item(NXP, 22_000), item(NXP, 23_000, pos=1)])
check("rule 'limit': back to buy_limit (22,500) + slot filter", [(r["slot"], r["skipped"]) for r in out], [(1, None)])
buyer._feed["meta"] = META

# live (the money account): stack s0 from what it bought; clicks stubbed
tries = []
buyer.buy_row = lambda hwnd, anchor, pos, bundles=1, price=None, left=None, expect=None: tries.append((pos, bundles)) or "bought"
buyer._buy_fast = buyer.buy_row   # (a buy trigger buys at a buy order's speed, owner 2026-10-16: the same stub)
buyer.read_mesos = lambda frame, anchor: 5_000_000
buyer.sr.grab = lambda hwnd: None
buyer._stopped = lambda: None
buyer.BUY_LOG = tempfile.NamedTemporaryFile(delete=False, suffix=".jsonl").name
buyer.settings = lambda: (True, False)
buyer._bought = []
buyer.on_page([item(SCROLL, 12_500, qty=3)], 0, None, (0, 0), "Tester", 1)
check("live: a 0.625 x fair scroll is bought (under the trigger's limit, 12,882 for a 20k fair)", len(tries) == 1 and tries[0][1] >= 1,
      True)
import time
buyer._bought = [(time.time(), SCROLL, 8)]
buyer.on_page([item(SCROLL, 12_500, qty=3)], 0, None, (0, 0), "Tester", 1)
check("live, 8 held: the same answer (no stock count in the decision)", len(tries) == 2 and tries[1][1] >= 1, True)
rec = [json.loads(x) for x in open(buyer.BUY_LOG, encoding="utf-8")][-1]
check("live log has the rule's numbers", (rec["rule"], rec["rule_k"], rec["rule_M"]), ("mesos", 0.2, 1_000_000.0))
os.remove(buyer.BUY_LOG)

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
