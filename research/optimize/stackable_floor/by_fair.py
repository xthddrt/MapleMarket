from base import *
print("last scan", M["last"])
print("list price check:", list_price(47682), list_price(5996), BR.LIST_AT)
for day in range(3):
    t1 = LAST - day * 24 * H; t0 = t1 - 24 * H
    off = offers(t0, t1)
    S = [o for o in off if o["kind"] == "S"]
    P = [o for o in off if o["kind"] != "S"]
    pb = [o for o in P if piece_buy(o)]
    print(f"\n=== the 24 h ending {day} day(s) before the last scan: {len(off):,} offers; stackable {len(S):,} offers, "
          f"{sum(o['units'] for o in S):,} units, {sum(o['units']*o['each'] for o in S):,.0f} mesos asked; "
          f"pieces bought by the live rule {len(pb)} in {len({o['scan'] for o in pb})} shop visits")
    print(f"{'rule':26} {'offers':>6} {'units':>7} {'mesos spent':>12} {'profit@list':>12} {'ROI':>6} {'items':>5} {'shop visits':>11} {'+pieces':>8}")
    for name, (lo, minf) in RULES.items():
        b = [o for o in S if stack_buy(o, lo, minf)]
        spent = sum(o["units"] * o["each"] for o in b)
        prof = sum(o["units"] * (0.97 * list_price(o["F"]) - o["each"]) for o in b)
        trips = {o["scan"] for o in b}
        print(f"{name:26} {len(b):6,} {sum(o['units'] for o in b):7,} {spent:12,.0f} {prof:12,.0f} {100*prof/max(spent,1):5.0f}% "
              f"{len({o['iid'] for o in b}):5} {len(trips):11} {len(trips | {o['scan'] for o in pb}):8}")
    if day == 0:
        for name, (lo, minf) in RULES.items():
            print(f"\n  {name}: by fair")
            print(f"  {'fair':8} {'seen offers':>11} {'seen units':>10} {'bought':>6} {'units':>7} {'spent':>11} {'profit@list':>12} {'items':>5} {'visits':>6}")
            for k, lab in enumerate(BL):
                s = [o for o in S if band(o["F"]) == k]
                b = [o for o in s if stack_buy(o, lo, minf)]
                print(f"  {lab:8} {len(s):11,} {sum(o['units'] for o in s):10,} {len(b):6,} {sum(o['units'] for o in b):7,} "
                      f"{sum(o['units']*o['each'] for o in b):11,.0f} {sum(o['units']*(0.97*list_price(o['F'])-o['each']) for o in b):12,.0f} "
                      f"{len({o['iid'] for o in b}):5} {len({o['scan'] for o in b}):6}")
