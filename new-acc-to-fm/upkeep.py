"""A new character's upkeep as the owner did it from level 1 to 9 on 2026-11-27 (owner: "increasing skill points and
AP to dex. and healing when your health is low. and the way you put items in the quickslot to heal"; recording
captures/level15/seg2e-20261127-141154, findings in the side-session notes logic3-upkeep.md):

  - every level-up: all AP to DEX in one go: `s`, the double-arrow button by DEX ("How many AP ... DEX?", 5 filled in),
    OK, `s` (C 0x13b: DEX x5);
  - every level-up: 1 SP: Nimble Feet (1002) x3, Recovery (1001) x3, Three Snails (1000) after: `k`, the double-arrow by
    the skill ("How many SP ...", 1), OK or Enter (C 0x13d);
  - Eggs (2010002, +60 HP, quest 1009's reward) bound to key 1 once there are some: Key Bindings (\\) and the Item window
    (`i`, Use tab) open, the Egg, key 1, CONFIRM (C 0x199: scancode 2, type 2, the item); the skills likewise to Ctrl
    (Nimble Feet) and ` (Recovery);
  - an Egg (key 1) when HP is at or below HEAL_AT of the most HP seen (the owner: 23/98, 34/146, and once 76/146 in a
    fight).

Only --show for now: what it would do over a recording, next to what the owner did. Presses nothing.

    python new-acc-to-fm/upkeep.py --show [recording]
"""
import argparse
import datetime
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import stat_packets as sp

SKILL_ORDER = [1002] * 3 + [1001] * 3 + [1000] * 3   # (the owner's, levels 2-10)
HEAL_AT = 0.3
EGG = 2010002


def show(rec):
    ts = lambda t: datetime.datetime.fromtimestamp(t / 1e9).strftime("%T")
    stats, top_hp, sp_done, healed_at = {}, 0, 0, 0
    for r in map(json.loads, open(os.path.join(rec, "packets-decoded.jsonl"))):
        b, c, op, t = bytes.fromhex(r["body_hex"]), r["direction"].startswith("c"), r["opcode"], r["time_ns"]
        if op == "0x7e" and not c:
            x = sp.stat_changed(b)
            stats.update(x)
            top_hp = max(top_hp, x.get("max_hp", 0), x.get("hp", 0))
            if "level" in x:
                print(f"{ts(t)} level {x['level']}: would spend AP: DEX +{x['ap']}; SP: skill {SKILL_ORDER[sp_done]}")
                sp_done += 1
            if "hp" in x and x["hp"] <= HEAL_AT * top_hp and t - healed_at > 2e9:
                healed_at = t
                print(f"{ts(t)} HP {x['hp']}/{top_hp}: would press 1 (Egg)")
        elif c and op == "0x13b":
            print(f"{ts(t)}   owner: AP {[(hex(m), n) for m, n in sp.ap_spend(b)]}")
        elif c and op == "0x13d":
            print(f"{ts(t)}   owner: SP {sp.skill_up(b)}")
        elif c and op == "0x110":
            print(f"{ts(t)}   owner: used {sp.item_use(b)} at HP {stats.get('hp')}/{top_hp}")
        elif c and op == "0x199":
            print(f"{ts(t)}   owner: key bindings {sp.key_map(b)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--show", action="store_true", required=True)
    ap.add_argument("recording", nargs="?",
                    default=sorted(glob.glob(os.path.join(ROOT, "captures", "level15", "seg2e-*")))[-1])
    show(ap.parse_args().recording)
