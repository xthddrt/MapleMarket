"""Every store our scrapers opened, with who was inside it then (the store-entered message, decoded whole by
client-server's traffic/fields_s_shops.py): visits.jsonl. One line: [pc, file, t, ch, room, x, y, shop number, owner's
account, rows it can hold, rows, rows sold out, [[account, character, job, creation day, worn items, cash items, pet]]]
(the members after the owner: the buyers inside, our own scraper among them)."""
import glob, gzip, json, os, struct, sys
sys.path.insert(0, os.path.expanduser("~/client-server"))
sys.path.insert(0, sys.argv[2])
from traffic import fields, fields_s_shops  # noqa: F401
import packet_numbers, packet_shop

def run(path, tag, out):
    cur, n, bad = {}, 0, 0
    op = gzip.open if path.endswith(".gz") else open
    try:
        with op(path, "rb") as fh:
            for line in fh:
                if b'"server_to_client"' not in line:
                    continue
                try:
                    r = json.loads(line); t = r["time_ns"]; body = bytes.fromhex(r["body_hex"])
                except (ValueError, KeyError):
                    continue
                s = packet_numbers.for_time(t)
                name = {v: k for k, v in s["server"].items()}.get(int(r["opcode"], 16))
                conn = r.get("conn")
                if name == "set_field":
                    try: m = packet_shop.map_id(body)
                    except struct.error: cur.pop(conn, None); continue
                    cur[conn] = {"ch": packet_shop.channel_of(body), "room": m - packet_shop.FM_MAP, "at": {}}
                elif name == "user_enter_field" and conn in cur:
                    shop = packet_shop.parse_shop(body)
                    if shop and shop["x"] is not None:
                        cur[conn]["at"][struct.unpack_from("<I", body, s["layout"]["enter_account_at"])[0]] = (shop["x"], shop["y"])
                elif name == "shop_header" and conn in cur and len(body) > 40 and body[2] == 2:
                    h = fields.parse("S", 0x57A, body)
                    if not h or "parse_error" in h or "unparsed_hex" in h or h.get("result") or "visitors" not in h:
                        bad += 1; continue
                    c = cur[conn]
                    if not 1 <= c["room"] <= 20: continue
                    xy = c["at"].get(h["owner_account_id_secret"], (None, None))
                    vis = [[v["account_id_secret"], v["character_id"], v["look"]["job"], v["look"]["creation_day"], len(v["look"]["equipped"]),
                            len(v["look"]["cash_equipped"]), v["look"]["pet"]] for v in h["visitors"][1:] if v["look"]]
                    out.write(json.dumps([tag, os.path.basename(path), round(t / 1e9, 2), c["ch"], c["room"], xy[0], xy[1], h["object_id"],
                                          h["owner_account_id_secret"], h["capacity"], len(h["items"]), sum(1 for i in h["items"] if i["bundles"] == 0), vis],
                                         separators=(",", ":")) + "\n")
                    n += 1
    except (OSError, EOFError):
        pass
    return n, bad

if __name__ == "__main__":
    tot = 0
    with open(sys.argv[1], "w") as out:
        for folder in sys.argv[3:]:
            tag = os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(folder))))
            for path in sorted(glob.glob(os.path.join(folder, "proxy-*.jsonl*"))):
                if path.endswith("-decoded.jsonl"): continue
                n, bad = run(path, tag, out); tot += n
                print(f"{tag} {os.path.basename(path)}: {n} visits, {bad} not decoded", flush=True)
    print(tot, "visits")
