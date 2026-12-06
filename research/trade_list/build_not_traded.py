"""The not-traded list (owner, 2026-12-06): every non-equipment item seen sold since 2026-11-09 that fails the owner's
rules goes into not_traded.json; anything else not time-limited, untradable or untradable after a trade is traded, items
never seen included ("by nature items we have never seen before if it is not in our not-trade list ... all are
traded"). The rules:
  1. NX: all traded.            2. Etc: fair 20,000+.          3. Stat scrolls: 7-day median price 10,000+ (Gloves
  Attack Scroll: Chaos always).  4. Setup: none (trade_items: never in the trade list, not listed here).
  5. Throwing stars (and bullets): fair 200,000+.             6. Use (not stat scrolls): fair 100,000+.

    python build_not_traded.py static.json tl_items.json fair_items.json ../../not_traded.json
static.json (static.py): {id: [name, group, never-reason, ...]} of every item sold since 11-09; tl_items.json
(build_tab.py): the 7-day stats per item (median_7d); fair_items.json: the fair tab's items.json (live fair).
"""
import json
import sys
from datetime import datetime

ALWAYS = {2040803,   # Gloves Attack Scroll: Chaos (owner: "we trade that even though it hasn't traded in last 7 days")
          4020008}   # Black Crystal Ore (owner, 2026-12-06: "add back black crystore ore from non-traded list")
FAIR_MIN = {"Etc": 20_000, "Use": 100_000, "Throwing Stars": 200_000, "Bullets": 200_000}
MEDIAN_MIN = {"Scroll": 10_000}

static, tl, fairs, out = sys.argv[1:5]
S = json.load(open(static))
med = {r["key"]: r.get("median_7d") for r in json.load(open(tl))["items"] if not r.get("equip")}
fair = {r["key"]: r.get("fair") for r in json.load(open(fairs))["items"]}
excluded = {}
for k, (name, group, never, *_) in S.items():
    if never or int(k) in ALWAYS:
        continue
    if group in FAIR_MIN and (fair.get(k) or 0) < FAIR_MIN[group]:
        excluded[k] = [name, group, f"fair {fair.get(k) or 0:,.0f} under {FAIR_MIN[group]:,}"]
    elif group in MEDIAN_MIN and (med.get(k) or 0) < MEDIAN_MIN[group]:
        excluded[k] = [name, group, f"7-day median {med.get(k) or 0:,.0f} under {MEDIAN_MIN[group]:,}"
                       if med.get(k) else "no sale in 7 days"]
excluded = dict(sorted(excluded.items(), key=lambda kv: int(kv[0])))
json.dump({"made": datetime.now().astimezone().isoformat(timespec="seconds"),
           "rule": "non-equipment items seen sold since 2026-11-09 that fail the owner's rules of 2026-12-06 (this "
                   "file's maker, research/trade_list/build_not_traded.py): never bought; one held that we bought goes "
                   "to an NPC; [name, group, why] each",
           "excluded": excluded}, open(out, "w"), indent=1)
print(len(excluded), "not traded:", {g: sum(1 for v in excluded.values() if v[1] == g) for g in sorted({v[1] for v in excluded.values()})})
