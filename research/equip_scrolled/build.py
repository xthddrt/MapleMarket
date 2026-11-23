"""One row per equipment copy SOLD (central.db sales with the game server's scroll count, `upgrades`): what a scrolled
copy is made of, for fitting its fair price (owner, 2026-11-16: "the fair value of an equipment should be some sort of
function of equip_base_value, additional stats vs base item, scrolls used (success), slots left, scrolls failed, cost
of scrolls succeeded, percent chance of success of scroll that succeeded"; "use the fair price of scrolls at time").

    python research/equip_scrolled/build.py [central/central.db] > rows.jsonl
    python research/equip_scrolled/build.py --listings [central/central.db] > asks.jsonl   # listed copies (asks):
        one per copy (the game server's serial), its latest reading; B and the typical roll still from sales

Per copy:
  N slots (game_items), L left (tooltip "Remaining Enhancements"), k successes (packet `upgrades`), f = N - L - k failed
  which scrolls took: not recorded, so inferred: k scrolls of the item's own families (game_items' "<Type> ... Scroll:
    Lesser/Intermediate/Greater/Chaos", success rate and gains read from the description) whose gains leave the
    smallest clean roll (final stats - the item's base - the gains; weighted per stat by 1/max(1, 10% of base)); ties
    the cheapest expected cost (what reproducing it would cost)
  each one's fair price at the sale (central/fair_web/item/<id>.json, the live fair_simple line, causal, 10-min
    ticks; before its first point: its first point), its cost per success = fair / success rate (Chaos: + the 50%
    destroy risk on a failure: 0.5 x (1 - p) / p x the clean price)
  B  the item's clean price: median of its sales with every slot left (verified stats), >= 3 of them
  roll  the clean copy's stats vs the item's typical clean copy, in equip_value score units (log10 price)
  gain_score  what the scrolls' stat points are worth by equip_value's per-point factors (log10 price)
  final, base  the copy's stats as read and the item's listed base stats ({STR, ..., WATK, CR, ...: value})
  gain  the inferred scrolls' points per stat; ppp  the scroll market's price of one point of each stat the item's
    scrolls raise, at the sale: the cheapest fair / (success rate x points) over its Lesser/Intermediate/Greater;
  tiers  {stat: [[success rate, points, destroys on failure (Chaos)]]} of the item's scrolls
"""
import bisect
import collections
import json
import math
import os
import re
import sqlite3
import statistics
import sys
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import equip_value as EV  # noqa: E402

# canonical stat <- tooltip key / scroll description name / game_items column
TIP = {"STR": "STR", "DEX": "DEX", "INT": "INT", "LUK": "LUK", "MaxHP": "HP", "MaxMP": "MP", "Weapon Attack": "WATK",
       "Magic Attack": "MATK", "Weapon Def.": "WDEF", "Magic Def.": "MDEF", "Accuracy": "ACC", "Evasion": "EVA",
       "Speed": "SPD", "Jump": "JMP", "Critical Rate": "CR", "Critical Damage": "CD"}
DESC = dict(TIP, **{"Max HP": "HP", "Max MP": "MP", "Crit. Rate": "CR", "Crit. Damage": "CD"})
COL = {"STR": "str", "DEX": "dex", "INT": "int", "LUK": "luk", "HP": "max_hp", "MP": "max_mp", "WATK": "weapon_attack",
       "MATK": "magic_attack", "WDEF": "weapon_def", "MDEF": "magic_def", "ACC": "accuracy", "EVA": "evasion",
       "SPD": "speed", "JMP": "jump", "CR": "critical_rate", "CD": "critical_damage"}
BACK = {v: k for k, v in TIP.items()}
ARMOR_PREFIX = {"Bottom": "bottomwear", "Top": "topwear", "Outfit": "overall armor", "Earrings": "earring", "Hat": "hat",
                "Shoes": "shoes", "Gloves": "gloves", "Cape": "cape", "Shield": "shield"}
FAIR_DIR = os.path.join(ROOT, "central", "fair_web", "item")


def serial_key(serial):
    """A copy's serial as every reading of it has it: its first 10 hex digits. The readings of 2026-11-15 to 11-18 hold
    '000000' and those 10 (the serial read 3 bytes early, until packet_shop's fix of 11-18; tools/repair_serials.py was
    never run on them): 86,534 of those are the first 10 of a later reading's serial, and no two of 764,644 full
    serials share theirs (2026-11-22). Until then a copy read in both forms was two copies: 1,027 sales counted the
    copy's own earlier sale as another copy's."""
    if not serial:
        return serial
    return serial[6:] if serial.startswith("000000") else serial[:10]


def ms(iso):
    return int(datetime.fromisoformat(iso).timestamp() * 1000)


def load_scrolls(db):
    """[(family lower, scroll id, tier, p, {stat: gain})]"""
    out = []
    for iid, name, desc in db.execute("SELECT item_id, name, description FROM game_items WHERE name LIKE '% Scroll: %'"):
        m = re.search(r"Success rate\s*:\s*(\d+)%,\s*(.*?)(?:\\n|\n|$)", desc or "")
        if not m:
            continue
        gains = {}
        for part in m.group(2).split(","):
            g = re.match(r"\s*(.+?)\s*\+(\d+)", part)
            if g and g.group(1) in DESC:
                gains[DESC[g.group(1)]] = int(g.group(2))
        fam, tier = name.split(" Scroll: ")
        out.append((fam.lower(), str(iid), tier, int(m.group(1)) / 100, gains))
    return out


class Fair:
    """An item's fair_simple price at a time (the exported line), else its median sale price."""
    def __init__(self, db):
        self.cache, self.db, self.prices = {}, db, None

    def at(self, iid, t):
        if iid not in self.cache:
            path = os.path.join(FAIR_DIR, f"{iid}.json")
            line = json.load(open(path))["fair"] if os.path.exists(path) else []
            if self.prices is None:   # (every item's sale prices in one read: sales has no item_id index, 37 ms an item)
                self.prices = collections.defaultdict(list)
                for i, p in self.db.execute("SELECT item_id, unit_price FROM sales WHERE unit_price > 0"):
                    self.prices[i].append(p)
            med = self.prices.get(int(iid), []) if str(iid).isdigit() else []
            self.cache[iid] = ([r[0] for r in line], [r[1] for r in line], statistics.median(med) if med else None)
        ts, fs, med = self.cache[iid]
        if not ts:
            return med
        return fs[max(bisect.bisect_right(ts, t) - 1, 0)]   # (the last point at or before t; 5 million calls a run)


def assign(D, base, k, opts):
    """The k scrolls (with repetition) of opts [(id, tier, p, gains, cost)] that best explain the stat gains D over
    base: (penalty, cost, [option index...]) or None. Penalty = sum |clean roll| / max(1, 10% of base)."""
    stats = sorted({s for o in opts for s in o[3]} | set(D))
    w = {s: 1 / max(1.0, 0.1 * base.get(s, 0)) for s in stats}
    # dp: {(gain tuple): (cost, picks)} after using exactly n scrolls; options in order (combinations with repetition)
    layer = {(tuple(0 for _ in stats), 0): (0.0, ())}   # key: (gains, last option index used)
    for _ in range(k):
        nxt = {}
        for (g, last), (c, picks) in layer.items():
            for j in range(last, len(opts)):
                o = opts[j]
                g2 = tuple(x + o[3].get(s, 0) for x, s in zip(g, stats))
                key, c2 = (g2, j), c + o[4]
                if key not in nxt or c2 < nxt[key][0]:
                    nxt[key] = (c2, picks + (j,))
        layer = nxt
    best = None
    for (g, _), (c, picks) in layer.items():
        pen = sum(w[s] * abs(D.get(s, 0) - x) for s, x in zip(stats, g))
        if best is None or (round(pen, 6), c) < (round(best[0], 6), best[1]):
            best = (pen, c, list(picks))
    return best


def main():
    asks = "--listings" in sys.argv
    args = [a for a in sys.argv[1:] if a != "--listings"]
    db = sqlite3.connect(f"file:{args[0] if args else os.path.join(ROOT, 'central', 'central.db')}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    gi = {r["item_id"]: r for r in db.execute("SELECT * FROM game_items WHERE category = 'Equip' AND is_cash = 0 "
                                               "AND upgrade_slots > 0")}
    scrolls = load_scrolls(db)
    fair = Fair(db)

    def fams(typ):
        pre = ARMOR_PREFIX.get(typ, typ.lower())
        return [s for s in scrolls if s[0].startswith(pre + " ")]

    sales = [r for r in db.execute("SELECT id, item_id, stats, unit_price, seen_at, upgrades FROM sales WHERE stats_checked = 1 "
                                   "AND stats IS NOT NULL AND unit_price > 0 AND item_id IS NOT NULL")
             if r["item_id"] in gi]
    # the item's clean price and typical clean score
    clean_p, clean_s = {}, {}
    for r in sales:
        s = json.loads(r["stats"])
        if EV._value(s, "Remaining Enhancements") == gi[r["item_id"]]["upgrade_slots"]:
            clean_p.setdefault(r["item_id"], []).append(r["unit_price"])
            sc = EV.score(s)
            if sc is not None:
                clean_s.setdefault(r["item_id"], []).append(sc)
    if asks:
        latest = {}
        for r in db.execute("SELECT l.id, l.item_id, l.stats, l.price AS unit_price, s.scanned_at AS seen_at, l.upgrades, "
                            "l.serial FROM listings l JOIN scans s ON s.id = l.scan_id WHERE l.stats_checked = 1 AND "
                            "l.stats IS NOT NULL AND l.price > 0 AND l.serial IS NOT NULL AND l.upgrades IS NOT NULL "
                            "ORDER BY s.scanned_at"):
            if r["item_id"] in gi:
                latest[r["serial"]] = r
        targets = list(latest.values())
    else:
        targets = sales
    n_out = 0
    for r in targets:
        iid, g = r["item_id"], gi[r["item_id"]]
        s = json.loads(r["stats"])
        N, L, k = g["upgrade_slots"], EV._value(s, "Remaining Enhancements"), r["upgrades"]
        if L is None or k is None or L > N or k > N - L or not s.get("Type") or len(clean_p.get(iid, [])) < 3:
            continue
        t = ms(r["seen_at"])
        B = statistics.median(clean_p[iid])
        base = {c: (g[COL[c]] or 0) for c in COL}
        final = {TIP[key]: v["value"] for key, v in s.items() if key in TIP and isinstance(v, dict)
                 and isinstance(v.get("value"), (int, float))}
        D = {c: final.get(c, 0) - base[c] for c in COL if final.get(c, 0) or base[c]}
        picks, pen, opts = [], 0.0, []
        for fam, sid, tier, p, gains in fams(s["Type"]):
            c = fair.at(sid, t)
            if c is None:
                continue
            cost = c / p + (0.5 * (1 - p) / p * B if tier == "Chaos" else 0)
            opts.append((sid, tier, p, gains, cost, c, fam))
        # the scroll market's price of one point of each stat: the cheapest expected cost per point (no Chaos)
        ppp, tiers = {}, {}
        for o in opts:
            for st, x in o[3].items():
                tiers.setdefault(st, []).append([o[2], x, o[1] == "Chaos"])
                if o[1] != "Chaos":
                    ppp[st] = min(ppp.get(st, math.inf), o[5] / (o[2] * x))
        if k:
            if not opts:
                continue
            a = assign(D, base, k, [(o[0], o[1], o[2], o[3], o[4]) for o in opts])
            if a is None:
                continue
            pen, _, picks = a
        took = [opts[j] for j in picks]
        gain = {}
        for o in took:
            for st, x in o[3].items():
                gain[st] = gain.get(st, 0) + x
        clean_stats = {key: ({"value": v["value"] - gain.get(TIP[key], 0)} if key in TIP and isinstance(v, dict) else v)
                       for key, v in s.items()}
        sc_final, sc_clean = EV.score(s), EV.score(clean_stats)
        typ = statistics.median(clean_s[iid]) if len(clean_s.get(iid, [])) >= 3 else None
        print(json.dumps({
            "sale_id": r["id"], "item_id": iid, "name": g["name"], "type": s["Type"], "t": t, "price": r["unit_price"],
            "N": N, "L": L, "k": k, "f": N - L - k, "B": B, "n_clean": len(clean_p[iid]),
            "roll": None if typ is None or sc_clean is None else sc_clean - typ,
            "gain_score": None if sc_final is None or sc_clean is None else sc_final - sc_clean,
            "penalty": round(pen, 3),
            "final": final, "base": {c: v for c, v in base.items() if v}, "gain": gain, "ppp": ppp, "tiers": tiers,
            "scrolls": [{"id": o[0], "family": o[6], "tier": o[1], "p": o[2], "fair": o[5], "cost": o[4]} for o in took],
        }))
        n_out += 1
    print(f"{n_out} rows", file=sys.stderr)


if __name__ == "__main__":
    main()
