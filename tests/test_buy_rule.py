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


lim = piece_limit(30_000, 1_000_000)
out = dry([item(NXP, int(lim) - 50), item(NXP, int(lim) + 500, pos=1)])
check("buyer, rule live: NX piece under the rule's limit is a would-buy, over it isn't even logged",
      [(r["slot"], r["units"], r["skipped"], r["rule"]) for r in out], [(1, 1, None, "mesos")])
out = dry([item(SCROLL, 9_000, qty=20)])
check("buyer: a scroll stack offer the rule takes: the whole 20 (no unit limit)",
      [(r["units"], r["skipped"]) for r in out], [(20, None)])
out = dry([item(SCROLL, 13_000, qty=3)], sends=True)
check("order PC: a scroll good as if 3 were held is ordered",
      ([(r["skipped"]) for r in out], len(sent) == 1 and sent[0]["units"] >= 1), ([None], True))
check("units_trigger: a scroll good as if 3 were held -> the whole offer (no limit); not good -> 0; a piece as before",
      (BR.units_trigger(MF, True, 100, 20_000, 13_000, 1e6), BR.units_trigger(MF, True, 100, 20_000, 19_000, 1e6),
       BR.units_trigger(MF, False, 1, 30_000, 15_000, 1e6)),
      (100, 0, BR.units(MF, False, 1, 30_000, 15_000, 0, 1e6)))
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
buyer.read_mesos = lambda frame, anchor: 5_000_000
buyer.sr.grab = lambda hwnd: None
buyer._stopped = lambda: None
buyer.BUY_LOG = tempfile.NamedTemporaryFile(delete=False, suffix=".jsonl").name
buyer.settings = lambda: (True, False)
buyer._bought = []
buyer.on_page([item(SCROLL, 13_000, qty=3)], 0, None, (0, 0), "Tester", 1)
check("live, none held: the 0.65 x fair scroll is bought (decided as if 3 were held)", len(tries) == 1 and tries[0][1] >= 1,
      True)
import time
buyer._bought = [(time.time(), SCROLL, 8)]
buyer.on_page([item(SCROLL, 13_000, qty=3)], 0, None, (0, 0), "Tester", 1)
check("live, 8 held: the same answer (no stock count in the decision)", len(tries) == 2 and tries[1][1] >= 1, True)
rec = [json.loads(x) for x in open(buyer.BUY_LOG, encoding="utf-8")][-1]
check("live log has the rule's numbers", (rec["rule"], rec["rule_s0"], rec["rule_M"]), ("mesos", 3, 1_000_000.0))
os.remove(buyer.BUY_LOG)

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
