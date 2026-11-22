"""After a game update, before adding its set to packet_numbers.py: do the fields packet_shop reads still sit where it
reads them? An update can move fields inside a message as well as renumber it (2026-11-18: five flags added to every
player's look). Checks every shop message in the recordings with the layout of each message's build:

    .venv/bin/python tools/check_shop_layout.py captures/packets/proxy-<time>.jsonl [...]
    (client-server's recordings work too: ~/client-server/captures/sandbox-5-<stamp>.jsonl)

- item lists (0x579 on 2026-11-18): every one read to its end, no two slots of one item with one serial;
- shop headers: the seller_id is the account number a sign in the room had (the layout's enter_account_at);
- players leaving: a shop owner leaving is found by the character id (leave_character_at = the sign's
  enter_character_at), never by the account number (the sign removal of 2026-11-18's fix);
- serials: none zero, and one copy keeps one serial (the same serial seen again is the same item).
Prints each check with OK or CHECK; exit status 1 if any is CHECK. Read-only. Its numbers' build must be in
packet_numbers.py already (add the set on a branch, run this, then commit).
"""
import collections
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import packet_numbers  # noqa: E402
import packet_shop as ps  # noqa: E402


def measure(paths):
    c, unknown = collections.Counter(), collections.Counter()
    accounts, owner_of, items_of = set(), {}, collections.defaultdict(set)   # serial -> item ids
    for path in paths:
        feed = ps.Feed("/nonexistent")
        for line in ps.open_recording(path):
            if not any(k in line for k in ps.LINE_KEYS):
                continue
            try:
                r = json.loads(line)
                feed._take(r, path)   # (follows the build each connection names)
            except ps.BAD_LINE:
                continue
            if r.get("kind") != "message" or r.get("direction") != "server_to_client":
                continue
            numbers = feed.numbers or packet_numbers.for_time(r["time_ns"])
            op, body = ps._MSG_NAMES[numbers["name"]][0].get(int(r["opcode"], 16)), bytes.fromhex(r["body_hex"])
            layout = numbers["layout"]
            try:
                if op == "shop_item_list":
                    c["item lists"] += 1
                    try:
                        slots = ps.parse_items(body)
                    except ps.Unknown as e:
                        unknown[str(e)] += 1
                        continue
                    c["item lists read"] += 1
                    for s in slots:
                        if s["serial"]:
                            c["serials"] += 1
                            c["zero serials"] += s["serial"] == "0" * 16
                            items_of[s["serial"]].add(s["item_id"])
                elif op == "shop_header" and len(body) > 2 and body[2] == 2:
                    if len(body) < 14:
                        c["shop entries refused (a short answer: a full shop; not checked)"] += 1
                        continue
                    if struct.unpack_from("<I", body, 10)[0] != 3:
                        c["rooms entered that aren't shops (trades, games: not checked)"] += 1
                        continue
                    c["shop headers"] += 1
                    c["shop headers: seller_id a signs account"] += ps.parse_header(body)["seller_id"] in accounts
                elif op == "user_enter_field" and ps.parse_shop(body) is not None:
                    account = struct.unpack_from("<I", body, layout["enter_account_at"])[0]
                    accounts.add(account)
                    owner_of[struct.unpack_from("<I", body, layout["enter_character_at"])[0]] = account
                elif op == "user_leave_field":
                    who = struct.unpack_from("<I", body, layout["leave_character_at"])[0]
                    c["shop owners leaving, by character"] += who in owner_of
                    c["players leaving whose id is a signs account"] += who in accounts
            except (ps.Unknown, struct.error, IndexError):
                c[f"{op}: not readable"] += 1
    c["serials of two or more items"] = sum(len(v) > 1 for v in items_of.values())
    c["distinct serials"] = len(items_of)
    return c, unknown


def verdicts(c):
    """[(ok, text)] for the measured counts."""
    out = [(c["item lists"] > 0 and c["item lists read"] == c["item lists"],
            f"item lists read to their end: {c['item lists read']} / {c['item lists']}"),
           (c["shop headers"] > 0 and c["shop headers: seller_id a signs account"] >= 0.9 * c["shop headers"],
            f"shop headers whose seller_id is a sign's account: {c['shop headers: seller_id a signs account']} / "
            f"{c['shop headers']} (a shop opened before its room's signs were recorded has none)"),
           (c["shop owners leaving, by character"] > 0 and c["players leaving whose id is a signs account"] == 0,
            f"shop owners leaving found by the character id: {c['shop owners leaving, by character']}; by the account "
            f"number: {c['players leaving whose id is a signs account']} (must be 0; none leaving: record longer)"),
           (c["zero serials"] == 0, f"zero serials: {c['zero serials']} of {c['serials']}"),
           (c["serials of two or more items"] <= 0.01 * max(c["distinct serials"], 1),
            f"serials seen on two or more different items: {c['serials of two or more items']} of "
            f"{c['distinct serials']} (a new character's starter set shares one; many more: the serial moved)")]
    out += [(False, f"{k}: {v}") for k, v in c.items() if k.endswith("not readable")]
    return out


def _selfcheck():
    good = collections.Counter({"item lists": 10, "item lists read": 10, "shop headers": 10,
                                "shop headers: seller_id a signs account": 10, "shop owners leaving, by character": 2,
                                "serials": 50, "distinct serials": 50})
    assert all(ok for ok, _ in verdicts(good))
    moved = good + collections.Counter({"players leaving whose id is a signs account": 1})
    assert not all(ok for ok, _ in verdicts(moved))
    starters = good + collections.Counter({"serials of two or more items": 1, "distinct serials": 100})
    assert all(ok for ok, _ in verdicts(starters))
    print("check_shop_layout self-check: ok")


def main(paths):
    if paths == ["--selfcheck"]:
        return _selfcheck()
    c, unknown = measure(paths)
    results = verdicts(c)
    for ok, text in results:
        print(("OK     " if ok else "CHECK  ") + text)
    for why, n in unknown.most_common():
        print(f"         not read: {n} x {why}")
    return 0 if all(ok for ok, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main([os.path.expanduser(p) for p in sys.argv[1:]]))
