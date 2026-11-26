"""Every look at a room in the packet recordings: the shops the server listed when our character came in, each with
its owner's place on the map (x, y), its kind (balloon or booth, by its permit) and its own number (owner, 2026-11-25:
"check our entire log of packets and history of each fm room with all the x, y location of shops and whether its a
bubble or stall").

    python research/spotfind/packet_looks.py OUT.jsonl FOLDER [FOLDER ...]

FOLDER: a checkout's captures/packets (proxy-*.jsonl and .jsonl.gz). One line per map load ("set field") of a Free
Market room: {"f": the recording, "t": seconds, "ch", "room", "dur": seconds until the next map load, "players": the
players the server listed, "shops": [[owner's account, x, y, permit, shop number, seconds after the load it was listed,
seconds after the load its owner left (None: still there), the visitors inside it then]]}. The map's coordinates, not a screen's: the same place is
the same numbers in every look, on every PC, and nothing is cut off at a screen's edge.
"""
import glob
import gzip
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
import packet_numbers  # noqa: E402
import packet_shop  # noqa: E402

KEYS = tuple(f'"opcode": "{hex(n)}"'.encode() for s in packet_numbers.SETS
             for n in (s["server"]["set_field"], s["server"]["user_enter_field"], s["server"]["user_leave_field"]))


def looks(path):
    """The looks of one recording, in time order per connection."""
    cur = {}   # conn -> the look being built
    opener = gzip.open if path.endswith(".gz") else open
    try:
        with opener(path, "rb") as fh:
            for line in fh:
                if not any(k in line for k in KEYS):
                    continue
                try:
                    r = json.loads(line)
                    t, body = r["time_ns"], bytes.fromhex(r["body_hex"])
                except (ValueError, KeyError):
                    continue
                s = packet_numbers.for_time(t)
                op = {v: k for k, v in s["server"].items()}.get(int(r["opcode"], 16))
                lay, conn = s["layout"], r.get("conn")
                if op == "set_field":
                    if conn in cur:
                        yield done(cur.pop(conn), t)
                    try:
                        m = packet_shop.map_id(body)
                    except struct.error:
                        continue
                    if packet_shop.FM_MAP < m <= packet_shop.FM_MAP + 30:
                        cur[conn] = {"f": os.path.basename(path), "t0": t, "ch": packet_shop.channel_of(body),
                                     "room": m - packet_shop.FM_MAP, "players": 0, "shops": {}, "of": {}}
                elif conn in cur and op == "user_enter_field":
                    look = cur[conn]
                    look["players"] += 1
                    shop = packet_shop.parse_shop(body)
                    if shop is not None and shop["x"] is not None:
                        acct = struct.unpack_from("<I", body, lay["enter_account_at"])[0]
                        look["shops"][acct] = [acct, shop["x"], shop["y"], shop["permit"], shop["shop_id"],
                                               round((t - look["t0"]) / 1e9, 2), None, shop["users"]]
                        look["of"][struct.unpack_from("<I", body, lay["enter_character_at"])[0]] = acct
                elif conn in cur and op == "user_leave_field":
                    look = cur[conn]
                    acct = look["of"].get(struct.unpack_from("<I", body, lay["leave_character_at"])[0])
                    if acct in look["shops"] and look["shops"][acct][6] is None:
                        look["shops"][acct][6] = round((t - look["t0"]) / 1e9, 2)
    except (OSError, EOFError):   # (a recording cut short: what was read stands)
        pass
    for look in cur.values():
        yield done(look, None)


def done(look, t_next):
    return {"f": look["f"], "t": round(look["t0"] / 1e9, 2), "ch": look["ch"], "room": look["room"],
            "dur": None if t_next is None else round((t_next - look["t0"]) / 1e9, 2), "players": look["players"],
            "shops": list(look["shops"].values())}


if __name__ == "__main__":
    out, n = sys.argv[1], 0
    with open(out, "w", encoding="utf-8") as fh:
        for folder in sys.argv[2:]:
            tag = os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(folder))))
            for path in sorted(glob.glob(os.path.join(folder, "proxy-*.jsonl*"))):
                if path.endswith("-decoded.jsonl"):
                    continue
                k = 0
                for look in looks(path):
                    look["pc"] = tag
                    fh.write(json.dumps(look, separators=(",", ":")) + "\n")
                    k += 1
                n += k
                print(f"{tag} {os.path.basename(path)}: {k} looks", flush=True)
    print(f"{n} looks -> {out}")
