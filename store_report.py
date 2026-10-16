"""The money account's buy vs sell ledger (owner, 2026-10-12: "actively tracking the buy vs sell profit as more data come
and we use all data"): everything bought (logs/buys.jsonl) and every store session (logs/store_sessions.jsonl), the
rates store_policy.py decides with now, and its recent decisions (logs/store_policy.jsonl).

    .venv\\Scripts\\python.exe store_report.py [--decisions 10]
"""
import argparse
import json
import os

import store_policy as P


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--decisions", type=int, default=10)
    args = ap.parse_args(argv)

    t = P.buy_totals()
    print("BUYING (every traded-item buy since live buying began"
          + (f", {t['since'][:16]})" if t["since"] else ")"))
    print(f"  {t['hours']:.1f} h of buying, {t['deals']} deals, {t['units']} units, {t['spent']:,.0f} mesos spent, "
          f"{t['margin']:,.0f} margin booked (at our store price, after the fee)")
    if t["hours"]:
        print(f"  per hour of buying: {t['margin'] / t['hours']:,.0f} margin, {t['spent'] / t['hours']:,.0f} mesos spent, "
              f"{t['deals'] / t['hours']:.1f} deals")

    try:
        sessions = [json.loads(l) for l in open(P.SESSIONS, encoding="utf-8") if l.strip()]
    except OSError:
        sessions = []
    print(f"\nSELLING ({len(sessions)} store session(s) recorded)")
    hours = sum(s.get("hours") or 0 for s in sessions)
    real = sum(s["realized_profit"] for s in sessions)
    pred = sum(s["predicted_profit"] for s in sessions)
    for s in sessions:
        print(f"  {s['opened_at'][5:16]} -> {s['closed_at'][11:16]}: {s.get('units_sold', s.get('sold'))} units sold, "
              f"{s['realized_profit']:,} profit vs {s['predicted_profit']:,} predicted")
        for x in s.get("sold") or [] if isinstance(s.get("sold"), list) else []:
            print(f"      {x['name'][:34]:34} x{x['units']} at {x['price']:,} (cost {x['cost_each']:,}): {x['profit']:,}")
    if hours:
        print(f"  per hour of store: {real / hours:,.0f} profit realized ({hours:.1f} h)")
    print(f"  real / predicted so far: {real:,} / {pred:,}; the store speed used (k_S, with its prior): {P.k_store():.2f}")

    r, c = P.buy_rates(t)
    print(f"\nNOW: buying is worth r = {r:,.0f}/h with enough cash (c = {c:,.0f} mesos/h); "
          f"switching costs {P.T_OPEN_H} h to open a store, {P.T_CLOSE_H} h to close one")
    try:
        dec = [json.loads(l) for l in open(P.DECISIONS, encoding="utf-8") if l.strip()][-args.decisions:]
    except OSError:
        dec = []
    if dec:
        print(f"\nLAST {len(dec)} DECISIONS")
        for d in dec:
            vs = d.get("v_store", d.get("v_store_if_opened"))
            print(f"  {d['at'][5:16]} in {d['mode']}: store {vs:,}/h vs buy {d['v_buy']:,}/h, cash {d['cash']} -> {d['decision']}")


if __name__ == "__main__":
    main()
