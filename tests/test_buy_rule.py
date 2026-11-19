"""The retired margin rule (buy_rule.USE_S_CURVE off; the live rule since 2026-11-19 is the S-curve:
tests/test_buy_s_curve.py). The buy rule by trading mesos (buy_rule.py; owner, 2026-10-12) and its use in buyer.on_page, on the committed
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
MF.update(trading_mesos=400_000, rule="mesos", loc=BR.SAVED["loc"])   # (the store's price: what the buyer counts)
BR.USE_S_CURVE = False   # (the margin rule and its triggers, kept in buy_rule.py behind the switch: the S-curve, live
                         #  since 2026-11-19, is tests/test_buy_s_curve.py)
RATIO0, BR.RATIO_BUY = BR.RATIO_BUY, None   # (the margin rule's own limits first: the 0.60 trigger is checked at the end)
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
S_UNDER = int(BR.limit_price(MF, True, 20_000, 1e6)) - 100    # (prices just under the trigger's limit, so the
N_UNDER = int(BR.limit_price(MF, False, 30_000, 1e6)) - 100   #  cases follow the slot charges when they change)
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
FEED[NXP]["sigma_log10"] = 0.3   # (a wide sigma: the over-limit offer is only ~1.4 sd under fair, so the sigma trigger stays out)
out = dry([item(NXP, int(lim) - 50), item(NXP, int(lim) + 500, pos=1)])
FEED[NXP]["sigma_log10"] = 0.08
check("buyer, rule live: NX piece under the rule's limit is a would-buy, over it isn't even logged",
      [(r["slot"], r["units"], r["skipped"], r["rule"]) for r in out], [(1, 1, None, "mesos")])
out = dry([item(SCROLL, S_UNDER, qty=20)])
check("buyer: a scroll stack offer the rule takes: the whole 20 (no unit limit)",
      [(r["units"], r["skipped"]) for r in out], [(20, None)])
out = dry([item(SCROLL, S_UNDER, qty=3)], sends=True)
check("order PC: a scroll under the trigger's limit is ordered",
      ([(r["skipped"]) for r in out], len(sent) == 1 and sent[0]["units"] >= 1), ([None], True))
check("units_trigger: a scroll under the limit -> the whole offer (no limit); over -> 0; an NX piece under its limit -> 1",
      (BR.units_trigger(MF, True, 100, 20_000, S_UNDER, 1e6), BR.units_trigger(MF, True, 100, 20_000, 19_000, 1e6),
       BR.units_trigger(MF, False, 1, 30_000, N_UNDER, 1e6)),
      (100, 0, 1))
# ---- the trigger of 2026-10-16 (owner: slot charge A x [1 + (sqrt(M / 2M) - 1) x max(0, 1 - fair / 100k)], A 9,000 a
# piece / 2,000 a scroll unit; k 0.20 at any M; cap 0.80 x fair)
net = lambda F: 0.97 * BR.store_price(F, MF["loc"])
check("k is K_REF at any trading mesos (no longer looser with more)", (BR.k_of(5e5), BR.k_of(2e6), BR.k_of(4e6)),
      (BR.K_REF,) * 3)
check("slot charge (owner, 2026-10-17: no sqrt(M) growth): A at any mesos and fair",
      tuple(round(BR.slot_charge(st, M, F)) for st, M, F in ((True, 2e6, 5_000), (False, 2e6, 30_000), (True, 4e6, 0),
                                                              (False, 4e6, 0), (True, 4e6, 50_000), (False, 4e6, 100_000),
                                                              (True, 6e6, 250_000))),
      (BR.A_SCROLL_UNIT, BR.A_PIECE, BR.A_SCROLL_UNIT, BR.A_PIECE, BR.A_SCROLL_UNIT, BR.A_PIECE, BR.A_SCROLL_UNIT))
_ck = BR.limit_price(MF, False, 329_999, 3e6)
check("the Choco Candy Cookie (fair 329,999): bought just under its limit at 3M and 4M (100k+ fair: the same at any "
      "mesos), not just over",
      (BR.is_buy(MF, False, 329_999, _ck - 100, 3e6), BR.is_buy(MF, False, 329_999, _ck - 100, 4e6),
       BR.is_buy(MF, False, 329_999, _ck + 100, 3e6)), (True, True, False))
for M in (2e6, 4e6):
    for F in (5_000, 20_000, 100_000):
        for st in (True, False):
            a = BR.A_SCROLL_UNIT if st else BR.A_PIECE
            lim_ = BR.limit_price(MF, st, F, M)
            check(f"{'scroll' if st else 'NX piece'} fair {F:,} at {M / 1e6:.0f}M: the limit is (net - {a:,.0f}) / (1 + K_REF), capped at "
                  "0.80 x fair, 0 when the margin can't pay the slot (no 0.35 floor, owner 2026-10-17)", round(lim_, 6),
                  round(max(0.0, min(0.80 * F, (net(F) - a) / (1 + BR.K_REF))), 6))
            if lim_ > 2:
                check(f"{'scroll' if st else 'NX piece'} fair {F:,} at {M / 1e6:.0f}M: bought just under the limit, not just over",
                      (BR.is_buy(MF, st, F, lim_ - 1, M), BR.is_buy(MF, st, F, lim_ + 1, M)), (True, False))
d = lambda st, F, M: 1 - BR.limit_price(MF, st, F, M) / F   # (the discount off fair needed)
check("owner 2026-10-17: the discount needed is the same at any mesos (no sqrt(M) growth; scrolls and NX)",
      tuple(round(d(st, F, 2e6), 9) == round(d(st, F, M), 9) for st in (True, False) for F in (20_000, 60_000, 300_000)
            for M in (3e6, 4e6, 6e6)), (True,) * 18)
check("... and falls as fair rises (scrolls 10k / 20k / 50k / 300k at 3M)",
      d(True, 10_000, 3e6) > d(True, 20_000, 3e6) > d(True, 50_000, 3e6) > d(True, 300_000, 3e6), True)
check("owner 2026-10-17: no 0.35 floor: a cheap NX piece (fair 10k, its margin can't pay the 9,000 slot charge) is not "
      "bought even at 65% off; nor nearly free",
      (BR.is_buy(MF, False, 10_000, 3_500, 2e6), BR.is_buy(MF, False, 10_000, 100, 2e6)), (False, False))
check("cap 0.80 x fair (owner, 2026-10-14): a 1M-fair scroll's limit is its own (0.97 x 0.92 / (1 + K_REF)) or 0.80, the "
      "lower; above 0.80 never",
      (round(BR.limit_price(MF, True, 1_000_000, 2e6) / 1_000_000, 2), BR.is_buy(MF, True, 1_000_000, 810_000, 1e5)),
      (round(min(0.80, (0.97 * BR.store_price(1_000_000, MF["loc"]) - BR.A_SCROLL_UNIT) / (1 + BR.K_REF) / 1_000_000), 2), False))
lowFEED = dict(FEED)
lowFEED[NXP] = dict(FEED[NXP], n_sales=5)
buyer.feed = lambda: lowFEED
out = dry([item(NXP, N_UNDER)])
check("buyer: the 10-sale minimum still applies", [r["skipped"][:12] for r in out], ["fewer than 1"])
buyer.feed = lambda: FEED
META_LIMIT = dict(META, mesos_filter=dict(MFB, rule="limit"))
buyer._feed["meta"] = META_LIMIT
out = dry([item(NXP, 22_000), item(NXP, 23_000, pos=1)])
_old = out
buyer._feed["meta"] = META
check("a feed whose mesos_filter says rule 'limit' changes nothing: the saved rule decides (owner 2026-10-17: no fallback)",
      [(r["slot"], r["skipped"]) for r in _old], [(r["slot"], r["skipped"]) for r in dry([item(NXP, 22_000), item(NXP, 23_000, pos=1)])])
buyer._feed["meta"] = META
out = dry([item(NXP, int(lim) + 500)])   # (sigma 0.08: the same over-limit offer is ~5.3 sd under fair)
check("buyer, sigma trigger: the over-limit NX offer at -5.3 sd is a would-buy (OWNER_DECISIONS 38)", len(out), 1)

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
buyer.on_page([item(SCROLL, S_UNDER, qty=3)], 0, None, (0, 0), "Tester", 1)
check("live: a scroll just under the trigger's limit (20k fair) is bought", len(tries) == 1 and tries[0][1] >= 1,
      True)
import time
buyer._bought = [(time.time(), SCROLL, 8)]
buyer.on_page([item(SCROLL, S_UNDER, qty=3)], 0, None, (0, 0), "Tester", 1)
check("live, 8 held: the same answer (no stock count in the decision)", len(tries) == 2 and tries[1][1] >= 1, True)
rec = [json.loads(x) for x in open(buyer.BUY_LOG, encoding="utf-8")][-1]
check("live log has the rule's numbers (the saved parameters)", (rec["rule"], rec["rule_k"], rec["rule_M"]),
      ("mesos", BR.K_REF, buyer.trading_mesos(BR.SAVED)))
os.remove(buyer.BUY_LOG)

# -4 standard deviations or more below fair (and at or under 0.75 x fair; 0.8 until 2026-11-17): always a buy (owner, 2026-11-16; -3 on
# 2026-11-15, -4 before, OWNER_DECISIONS 38)
SAV = dict(BR.SAVED)
F_S, SIG = 10_000, 0.05                  # a cheap scroll: the margin rule never buys it near -4 sd (slot charge)
p4, p39 = F_S * 10 ** (-4.05 * SIG), F_S * 10 ** (-3.9 * SIG)
check("the trigger is at -4 sd", BR.SIGMA_BUY, -4.0)
check("a cheap scroll at -4.05 sd (0.63 x fair; the ratio trigger is off in these checks): not a buy by the margin rule, a buy by the "
      "sigma trigger",
      (BR.is_buy(SAV, True, F_S, p4, 4e6), BR.is_buy(SAV, True, F_S, p4, 4e6, SIG), BR.units_trigger(SAV, True, 7, F_S, p4, 4e6, SIG)),
      (False, True, 7))
check("... at -3.9 sd (0.64 x fair): not a buy (neither)", (BR.is_buy(SAV, True, F_S, p39, 4e6, SIG)), False)
F_N, SIGN = 1_000_000, 0.02              # a tight-sigma NX item: -4 sd is only 0.83 x fair
pn = F_N * 10 ** (-4.0 * SIGN - 1e-9)
check("a tight-sigma NX item at -4 sd but 0.83 x fair (over SIGMA_BUY_MAX_RATIO 0.75): not bought (owner, 2026-11-15)",
      (round(pn / F_N, 2), BR.SIGMA_BUY_MAX_RATIO, BR.sigma_buy(F_N, pn, SIGN), BR.units_trigger(SAV, False, 3, F_N, pn, 4e6, SIGN)),
      (0.83, 0.75, False, 0))
SIGW = 0.01                               # tighter still: -4 sd is 0.91 x fair; at 0.75 x fair it is -12.5 sd
check("... at 0.75 x fair (and -4 sd or more): bought, 1 piece; at 0.76 x fair: not",
      (BR.sigma_buy(F_N, 0.75 * F_N, SIGW), BR.units_trigger(SAV, False, 3, F_N, 0.75 * F_N, 4e6, SIGW),
       BR.sigma_buy(F_N, 0.76 * F_N, SIGW)), (True, 1, False))
BR.SIGMA_BUY_MAX_RATIO, MAXR0 = None, BR.SIGMA_BUY_MAX_RATIO
check("... SIGMA_BUY_MAX_RATIO None: -4 sd alone", BR.sigma_buy(F_N, pn, SIGN), True)
BR.SIGMA_BUY_MAX_RATIO = MAXR0
check("no sigma known: the margin rule alone", BR.is_buy(SAV, True, F_S, p4, 4e6, None), False)
check("sd_below", round(BR.sd_below(100, 10 ** 1.8, 0.05), 6), -4.0)

# 0.65 x fair or under: always a buy too (owner, 2026-10-17: "if -4 std or 0.6 or less price/fair ratio then you auto
# buy"; 2026-11-15: 0.70; 2026-11-16: "... AND 0.65 or less")
BR.RATIO_BUY = RATIO0
check("the ratio trigger is on at 0.65", BR.RATIO_BUY, 0.65)
check("the cheap NX piece the margin rule never buys (fair 10k): bought at 0.35 x fair now",
      BR.is_buy(MF, False, 10_000, 3_500, 1e6), True)
check("a cheap scroll at 0.60 x fair, no sigma known: the margin rule wouldn't, the ratio trigger buys the whole offer",
      (BR.limit_price(SAV, True, F_S, 4e6) < 0.6 * F_S, BR.is_buy(SAV, True, F_S, 0.6 * F_S, 4e6),
       BR.units_trigger(SAV, True, 5, F_S, 0.6 * F_S, 4e6)), (True, True, 5))
check("... at 0.65 x fair: a buy; at 0.66 x fair: not (neither trigger, nor the margin)",
      (BR.is_buy(SAV, True, F_S, 0.65 * F_S, 4e6), BR.is_buy(SAV, True, F_S, 0.66 * F_S, 4e6)), (True, False))
check("an NX piece at 0.60 x fair: bought, 1 piece", (BR.is_buy(SAV, False, 50_000, 30_000, 4e6),
                                                     BR.units_trigger(SAV, False, 2, 50_000, 30_000, 4e6)), (True, 1))
check("either trigger: -4.05 sd at 0.63 (sigma) and 0.60 (ratio) both buy",
      (BR.is_buy(SAV, True, F_S, p4, 4e6, SIG), BR.is_buy(SAV, True, F_S, 0.6 * F_S, 4e6, SIG)), (True, True))
check("ratio_buy: no fair or no price, no buy", (BR.ratio_buy(0, 100), BR.ratio_buy(100, 0)), (False, False))

bad = 0
# ---- a Lesser stat scroll's own slot charge (owner, 2026-10-18, OWNER_DECISIONS 46: "split lesser scrolls out as another
# slot hour price. and give it 3k instead of the 6k everything else has")
check("slot charge: a Lesser scroll unit 3,000; a Greater / Intermediate one 6,000; an NX piece 15,000 whatever its name",
      tuple(BR.slot_charge(st, 4e6, 20_000, nm) for st, nm in
            ((True, "Dagger Attack Scroll: Lesser"), (True, "Dagger Attack Scroll: Greater"),
             (True, "Hat Accuracy Scroll: Intermediate"), (False, "Something: Lesser"))),
      (3_000.0, 6_000.0, 6_000.0, 15_000.0))
check("... a name not known or cut short ('...: Les...'): the scroll charge, never the cheaper one",
      (BR.slot_charge(True, 4e6, 20_000), BR.slot_charge(True, 4e6, 20_000, "Dagger Attack Scroll: Les...")), (6_000.0, 6_000.0))
F_L = 150_000   # (both limits over 0.70 x fair: under it the ratio trigger buys either name)
lim_l, lim_g = BR.limit_price(SAV, True, F_L, 4e6, "Dagger Attack Scroll: Lesser"), BR.limit_price(SAV, True, F_L, 4e6)
mid = (lim_l + lim_g) / 2
check("a Lesser scroll's limit is (6,000 - 3,000) / (1 + cushion) higher; an offer between the two limits is a buy as a "
      "Lesser only (is_buy, units_trigger)",
      (round(lim_l - lim_g), BR.is_buy(SAV, True, F_L, mid, 4e6, name="Dagger Attack Scroll: Lesser"),
       BR.is_buy(SAV, True, F_L, mid, 4e6, name="Dagger Attack Scroll: Greater"),
       BR.units_trigger(SAV, True, 4, F_L, mid, 4e6, None, "Dagger Attack Scroll: Lesser"),
       BR.units_trigger(SAV, True, 4, F_L, mid, 4e6, None, "Dagger Attack Scroll: Greater")),
      (round(3_000 / (1 + BR.K_REF)), True, False, 4, 0))
import buyer   # noqa: E402
buyer.sr.GAME_ITEMS = {"Dagger Attack Scroll: Lesser": [(2043300, 0, 0, 1)]}
buyer._GAME_NAME.clear()
check("the buyer names an item by its id (a listing's name cut short still gets the Lesser charge); unknown id: the name",
      (buyer.game_name(2043300, "Dagger Attack Scroll: Les..."), buyer.game_name(999, "As read"), buyer.game_name(None, "x")),
      ("Dagger Attack Scroll: Lesser", "As read", "x"))

for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
