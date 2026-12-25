"""The Gear tab: the dearest set of equipment a class can wear at each level, by our fair (owner, 2026-12-25: "What is the
most expensive item per slot per class? Based on items with at least 1 sale that is highest fair ... if it's overall then you
cant do top and bottom and if it's 2h item you can't do 1h item and shield ... a progression chart based on per level what is
the set of the best, total stats and each individual pieces stats and total cost"; "Just add that as a new tab in the
website"). Read from the buyers' equipment table (equip_feed.json: every copy with a sale) and game_items; no NX.

    python gear.py      its self-check
"""
import json

import equip_feed as EF
import variants

# class -> (its req_job bit, the stat it hits with, its attack). The owner said "mage" and "magician" (one class here) and no
# Bowman: all five are on the tab. A Beginner wears what every class can
CLASSES = {"Warrior": (1, "STR", "WATK"), "Mage": (2, "INT", "MATK"), "Bowman": (4, "DEX", "WATK"), "Thief": (8, "LUK", "WATK"),
           "Beginner": (0, "STR", "WATK")}
SLOTS = {"Weapon": "Weapon", "Shield": "Shield", "Cap": "Hat", "Accessory": "Earrings", "Longcoat": "Overall", "Coat": "Top",
         "Pants": "Bottom", "Glove": "Gloves", "Shoes": "Shoes", "Cape": "Cape"}   # game_items.sub_category -> the slot
# Never worn with a shield. Claws, spears and polearms too, though the game's files give most of them the one-handed slot: 0 of
# 124 players wore one with a shield, 44 of 50 with a dagger did (the buyers seen in Brahma's store to 2026-12-07)
TWO_HANDED = ("Two-handed", "Bow", "Crossbow", "Claw", "Spear", "Polearm")
BOWS = ("Bow", "Crossbow")   # (a Bowman's weapon: else a whip and a 9M shield come to more than any bow)
MAIN = ("STR", "DEX", "INT", "LUK")
COLS = ("item_id", "name", "sub_category", "item_type", "req_level", "req_job", "req_str", "req_dex", "req_int", "req_luk")


def items(db):
    """{item id: its game_items row} of the regular equipment."""
    return {r[0]: dict(zip(COLS, r)) for r in db.execute(
        f"SELECT {', '.join(COLS)} FROM game_items WHERE category = 'Equip' AND NOT COALESCE(is_cash, 0)")}


def suits(cls, g, stats):
    """Whether a piece is one the class would wear: its own class's always; one that several classes can wear, only when no
    other stat is 3 or more over the class's own, no other stat is what it asks for most, and its attack is the class's kind.
    (Else every class's dearest overall is the 21 DEX robe, and a Warrior's dagger asks for 100 LUK.)"""
    bit, main, attack = CLASSES[cls]
    if bit and g["req_job"] == bit:
        return True
    if cls == "Bowman" and g["sub_category"] == "Weapon" and g["item_type"] not in BOWS:
        return False
    other = "MATK" if attack == "WATK" else "WATK"
    asks = {m: g["req_" + m.lower()] or 0 for m in MAIN}
    return (max(stats.get(m, 0) for m in MAIN) - stats.get(main, 0) < 3 and max(asks.values()) <= asks[main]
            and stats.get(other, 0) <= stats.get(attack, 0))


def fair_of(groups, vk):
    """A copy's fair as the Variants tab shows it, or None. One over twice its last sale and both its medians is a smoothed
    fair left behind (nothing came in to move it since; 79 of 28,703 on 2026-12-25, a 17,000 mail at 50.9M): its unsmoothed."""
    p, g = EF.price_held(groups, vk, None, None), groups[vk]
    if not p or not p.get("blend") or p.get("near"):
        return None
    fair = p["blend"]
    if g.get("bl") and g.get("bl0") and fair > 2 * max(g["s"][-1][0], p.get("s_med") or 0, g.get("q") or 0):
        fair *= g["bl0"] / g["bl"]
    return round(fair)


def pieces(table, info):
    """[{slot, item, name, key, lvl, fair, sales (the table keeps the newest 60), stats, left, two}] of every copy with a sale
    and a fair, the dearest first."""
    out = []
    for iid, groups in ((table or {}).get("items") or {}).items():
        g = info.get(int(iid))
        slot = g and SLOTS.get(g["sub_category"])
        if not slot:
            continue
        for vk in groups:
            fair = fair_of(groups, vk) if groups[vk].get("s") else None
            if fair:
                stats, left = json.loads(vk)
                out.append({"slot": slot, "item": int(iid), "name": g["name"], "key": f"{iid}|{vk}", "lvl": g["req_level"] or 0,
                            "fair": fair, "sales": len(groups[vk].get("s0") or ()) + len(groups[vk]["s"]), "stats": dict(stats), "label": variants.label(vk), "left": left,
                            "two": slot == "Weapon" and (g["item_type"] or "").startswith(TWO_HANDED)})
    return sorted(out, key=lambda p: -p["fair"])


def best_set(ps):
    """The dearest set out of pieces (the dearest first): an overall or a top and a bottom, a two-handed weapon or a
    one-handed one and a shield, whichever come to more; no slot left empty for it (a shield alone, dearer than the bow)."""
    top = {}
    for p in ps:
        top.setdefault("Two" if p["two"] else p["slot"], p)

    def dearer(*sides):
        side = max(sides, key=lambda side: (all(s in top for s in side), sum(top[s]["fair"] for s in side if s in top)))
        return [top[s] for s in side if s in top]
    worn = dearer(["Two"], ["Weapon", "Shield"]) + dearer(["Overall"], ["Top", "Bottom"])
    return worn + [top[s] for s in ("Hat", "Earrings", "Gloves", "Shoes", "Cape") if s in top]


def build(every, info, least=1):
    """{class: [{lvl, cost, stats (the set's sum), set: [pieces]}]}: a step at every level the set changes. every: pieces();
    least: only copies with that many sales (owner, 2026-12-25: "a filter for min number of sales")."""
    every, out = [p for p in every if p["sales"] >= least], {}
    for cls, (bit, _, _) in CLASSES.items():
        can = [p for p in every if (not info[p["item"]]["req_job"] or info[p["item"]]["req_job"] & bit)]
        fit = [p for p in can if suits(cls, info[p["item"]], p["stats"])]
        # (a slot with nothing of the class's own at a level: whatever it can wear, a Mage's weapon before the first wand)
        steps = []
        for lvl in sorted({p["lvl"] for p in can}):
            ok = [p for p in fit if p["lvl"] <= lvl]
            have = {p["slot"] for p in ok}
            worn = best_set(ok + [p for p in can if p["lvl"] <= lvl and p["slot"] not in have])
            if steps and [p["key"] for p in worn] == [p["key"] for p in steps[-1]["set"]]:
                continue
            total = {}
            for p in worn:
                for n, v in p["stats"].items():
                    total[n] = total.get(n, 0) + v
            steps.append({"lvl": lvl, "cost": sum(p["fair"] for p in worn), "set": worn,
                          "stats": variants.label(json.dumps([list(total.items()), 0]))})
        out[cls] = steps
    return out


def selfcheck():
    T = 1_800_000_000_000
    row = lambda i, name, sub, kind="", lvl=0, job=0, **req: {**dict.fromkeys(COLS, 0), "item_id": i, "name": name,   # noqa: E731
                                                              "sub_category": sub, "item_type": kind, "req_level": lvl, "req_job": job, **req}
    sold = lambda price, **more: {"s": [[price, "a", "x", T]], "a": [], "q": price, "nq": 1.0, "nqt": T, **more}   # noqa: E731
    key = lambda left=0, **st: json.dumps([[[n, v] for n, v in sorted(st.items())], left])   # noqa: E731
    info = {r["item_id"]: r for r in (
        row(1, "Sword", "Weapon", "One-handed Sword"), row(2, "Lid", "Shield"), row(3, "Claw", "Weapon", "Claw", 10, 8),
        row(4, "Robe", "Longcoat", lvl=30), row(5, "Top", "Coat", lvl=30), row(6, "Pants", "Pants"), row(7, "Wand", "Weapon", "Wand", 8, 2),
        row(8, "Dagger", "Weapon", "Dagger", 50, 9, req_str=45, req_luk=100), row(9, "Bow", "Weapon", "Bow", 10, 4))}
    table = {"items": {"1": {key(WATK=17): sold(100)}, "2": {key(WDEF=40): sold(500)}, "3": {key(WATK=20): sold(550), key(WATK=21): sold(700)},
                       "4": {key(DEX=21, STR=1): sold(9000), key(LUK=9): sold(800), key(STR=9): sold(300)},
                       "5": {key(WDEF=9): sold(200)}, "6": {key(WDEF=5): sold(150)}, "7": {key(MATK=30, WATK=20): sold(50)},
                       "8": {key(WATK=80): sold(5000)}, "9": {key(WATK=30): sold(60)}, "99": {key(WDEF=1): sold(1)}}}
    got = {c: [(s["lvl"], [p["name"] for p in s["set"]]) for s in steps] for c, steps in build(pieces(table, info), info).items()}
    assert got["Thief"] == [(0, ["Sword", "Lid", "Pants"]), (10, ["Claw", "Pants"]), (30, ["Claw", "Robe"]), (50, ["Dagger", "Lid", "Robe"])], got
    assert got["Warrior"] == [(0, ["Sword", "Lid", "Pants"]), (30, ["Sword", "Lid", "Top", "Pants"])], got   # (350 over a 300 robe; no 100 LUK dagger)
    assert got["Mage"][1] == (8, ["Wand", "Lid", "Pants"]), got   # (its own weapon as soon as there is one, a dearer sword or not)
    assert got["Bowman"] == [(0, ["Sword", "Lid", "Pants"]), (10, ["Bow", "Pants"]), (30, ["Bow", "Robe"])], got
    last = build(pieces(table, info), info)["Thief"][1]
    assert last["cost"] == sum(p["fair"] for p in last["set"]) and last["stats"] == "WATK 21, WDEF 5", last
    vk = key(WDEF=1)   # (a smoothed fair left at 100 times what it sold and stands for: not taken; 1.2 times: taken)
    assert fair_of({vk: sold(1000, bl=100_000.0, bl0=1000.0)}, vk) < 1100 < fair_of({vk: sold(1000, bl=1200.0, bl0=1000.0)}, vk)
    table["items"]["3"][key(WATK=20)].update(s=[[550, "a", "x", T], [550, "b", "y", T]], s0=[[550, "c", "z", T]])
    twice = build(pieces(table, info), info, 3)["Thief"]   # (the claw of 3 sales, not the dearer one of 1)
    assert [(s["lvl"], [(p["name"], p["sales"]) for p in s["set"]]) for s in twice] == [(10, [("Claw", 3)])], twice
    assert build(pieces(None, info), info)["Mage"] == []
    return True


if __name__ == "__main__":
    print("gear self-check", "ok" if selfcheck() else "FAIL")
