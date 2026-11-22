"""After a game update renumbers the messages: old number -> new number for every message, from a client-server
recording before the update and one after (owner, 2026-11-18: "there should be enough data to remap everything now").

    .venv/bin/python tools/remap_packets.py BEFORE.jsonl [...] -- AFTER.jsonl [...] [--md out.md]
        [--renumbering out.json --from 2026-11-18T00:00:00-06:00 --build 0x6afd0604]
        [--confirm S:0x456=0x452:"why" ...]

--confirm: a placement checked by hand (by content, pairing, timing), kept with its reason; it wins over the rest.
Messages client-server names that the recording before didn't have are placed by runs only (the run around them).

--renumbering writes client-server's traffic/renumbering/<date>.json: each message's number after the update -> its
number before ("from": when the update's numbers start; its names, traffic/protocol.py, stay in the numbers before).

The game's message list keeps its order; an update adds or removes entries, so the numbers move in runs, each by one
amount (2026-11-18: server 0..0xac +0, 0xad..0xfe -1, 0x10e..0x183 -3, 0x18c..0x26f -4, 0x279..0x2bb -3, ...).
1. Shape: each message before is scored against the ones 10 below to 5 above it after: its lengths, the 4 bytes after
   the number, its rate. A clear best (score >= 0.6, 0.15 ahead of the next; or >= 0.45, 0.3 ahead) is "matched";
   only with at least MIN_N messages on both sides.
2. Runs: a message between two matched ones that moved by the same amount moved by that amount too ("run"). The
   list keeps its order, so a shape match whose shift differs from both its neighbours', which agree, is dropped (it
   would land on a neighbour's number: C 0xbc, S 0x4d on 2026-11-18) and placed by the run; and below the lowest
   match, if that one didn't move, nothing did.
3. Content: a message still open is matched by 4-byte pieces of its bodies that the candidates share (the same NPCs,
   items, names on both days), when one candidate shares far more ("content"); else it stays unknown.
Names come from client-server's traffic/protocol.py (its numbers are the ones before the update) when it's there.
Read-only: writes nothing but --md and --renumbering.
"""
import collections
import gzip
import json
import os
import sys

MIN_SCORE, MIN_LEAD = 0.6, 0.15
CLEAR_SCORE, CLEAR_LEAD = 0.45, 0.3   # (or a clear winner: player movement's bodies vary, 0.52 against 0.02 next)
MIN_N = 5             # fewer on either side: too few to judge by shape (one empty body fits anything: S 0x40-0x42)
SAMPLES = 300


def read(paths):
    """{(direction 'S'/'C', number): {"n", "len": Counter, "b4": Counter, "bodies": [first SAMPLES]}}, hours."""
    feat = collections.defaultdict(lambda: {"n": 0, "len": collections.Counter(), "b4": collections.Counter(),
                                            "bodies": []})
    first = last = None
    for path in paths:
        for line in (gzip.open(path, "rb") if path.endswith(".gz") else open(path, "rb")):
            if b'"message"' not in line[:40]:
                continue
            try:
                r = json.loads(line)
                d = "S" if r["direction"] == "server_to_client" else "C"
                op, b = int(r["opcode"], 16), bytes.fromhex(r["body_hex"])
            except (ValueError, KeyError, TypeError):
                continue   # (a cut or odd line)
            f = feat[(d, op)]
            f["n"] += 1
            f["len"][len(b)] += 1
            f["b4"][b[2:6]] += 1
            if len(f["bodies"]) < SAMPLES:
                f["bodies"].append(b)
            first, last = first or r["time_ns"], r["time_ns"]
    return dict(feat), max((last - first) / 3.6e12, 1e-6) if first else 1e-6


def _overlap(a, b):
    sa, sb = sum(a.values()), sum(b.values())
    return sum(min(a[k] / sa, b.get(k, 0) / sb) for k in a)


def shape_score(fa, ha, fb, hb):
    ra, rb = fa["n"] / ha, fb["n"] / hb
    return 0.45 * _overlap(fa["len"], fb["len"]) + 0.35 * _overlap(fa["b4"], fb["b4"]) + 0.2 * min(ra, rb) / max(ra, rb)


def _grams(bodies):
    return {b[i:i + 4] for b in bodies for i in range(2, len(b) - 3)
            if b[i:i + 4].count(0) <= 1 and len(set(b[i:i + 4])) > 2}


def remap(before, hb, after, ha, also=(), confirmed=None):
    """{(d, old): (new or None, how)} for every message seen before the update, and for `also` (numbers named
    elsewhere but not seen before: by runs only); `confirmed` {(d, old): (new, why)} placements checked by hand."""
    shape = {}
    for (d, op), f in before.items():
        if f["n"] < MIN_N:
            continue
        cands = sorted(((shape_score(f, hb, after[(d, op + k)], ha), k) for k in range(-10, 6)
                        if (d, op + k) in after and after[(d, op + k)]["n"] >= MIN_N), reverse=True)
        lead = cands[0][0] - cands[1][0] if len(cands) > 1 else cands[0][0] if cands else 0
        if cands and (cands[0][0] >= MIN_SCORE and lead >= MIN_LEAD or cands[0][0] >= CLEAR_SCORE and lead >= CLEAR_LEAD):
            shape[(d, op)] = cands[0][1]
    for d in ("S", "C"):   # (an isolated shift inside a run: a wrong match)
        ops = sorted(o for dd, o in shape if dd == d)
        bad = [o for i, o in enumerate(ops) if 0 < i < len(ops) - 1
               and shape[(d, ops[i - 1])] == shape[(d, ops[i + 1])] != shape[(d, o)]]
        for o in bad:
            del shape[(d, o)]
    out = {}
    lowest = {d: min((o for dd, o in shape if dd == d), default=None) for d in ("S", "C")}
    for (d, op), f in sorted(before.items()):
        if lowest[d] is not None and op < lowest[d] and shape[(d, lowest[d])] == 0:
            out[(d, op)] = (op, f"below {lowest[d]:#x}, which didn't move")
            continue
        if (d, op) in shape:
            out[(d, op)] = (op + shape[(d, op)], "matched")
            continue
        lo = max((o for dd, o in shape if dd == d and o < op), default=None)
        hi = min((o for dd, o in shape if dd == d and o > op), default=None)
        if lo is not None and hi is not None and shape[(d, lo)] == shape[(d, hi)]:
            out[(d, op)] = (op + shape[(d, lo)], f"run {lo:#x}..{hi:#x}")
            continue
        g = _grams(f["bodies"])
        # (shared pieces, the shape breaking ties: 2026-11-18's NPC messages share their NPCs with a neighbour too)
        shared = sorted(((len(g & _grams(after[(d, op + k)]["bodies"])) / max(1, len(g))
                          + shape_score(f, hb, after[(d, op + k)], ha), k) for k in range(-10, 6)
                         if (d, op + k) in after), reverse=True)
        if g and shared and shared[0][0] >= 1.2 and (len(shared) < 2 or shared[0][0] - shared[1][0] >= 0.3):
            out[(d, op)] = (op + shared[0][1], "content")
        else:
            out[(d, op)] = (None, "unknown")
    for d, op in sorted(set(also) - set(before)):
        if lowest[d] is not None and op < lowest[d] and shape[(d, lowest[d])] == 0:
            out[(d, op)] = (op, f"below {lowest[d]:#x}, which didn't move, not seen before")
            continue
        lo = max((o for dd, o in shape if dd == d and o < op), default=None)
        hi = min((o for dd, o in shape if dd == d and o > op), default=None)
        if lo is not None and hi is not None and shape[(d, lo)] == shape[(d, hi)]:
            out[(d, op)] = (op + shape[(d, lo)], f"run {lo:#x}..{hi:#x}, not seen before")
        else:
            out[(d, op)] = (None, "unknown, not seen before")
    for key, (new, why) in (confirmed or {}).items():
        out[key] = (new, f"checked: {why}")
    taken = {}
    for key, (new, how) in sorted(out.items()):   # (two old numbers on one new one: neither is known)
        if new is not None:
            taken.setdefault((key[0], new), []).append(key)
    for keys in taken.values():
        if len(keys) > 1:
            for k in keys:
                if not out[k][1].startswith("checked"):
                    out[k] = (None, f"unknown: {', '.join(f'{o:#x}' for _, o in keys)} land on one number")
    return out


def runs(table):
    """[(d, first old, last old, shift)]: consecutive known messages that moved by one amount."""
    out = []
    for (d, op), (new, _) in sorted(table.items()):
        if new is None:
            continue
        if out and out[-1][0] == d and out[-1][3] == new - op:
            out[-1][2] = op
        else:
            out.append([d, op, op, new - op])
    return [tuple(r) for r in out]


def _names():
    try:
        sys.path.insert(0, os.path.expanduser("~/client-server"))
        from traffic import protocol
        return {k: v[0] for k, v in protocol.PURPOSE.items()} | {k: v[0] for k, v in protocol.NAMES.items()}
    except ImportError:
        return {}


def _selfcheck():
    def f(n, length, b4):
        return {"n": n, "len": collections.Counter({length: n}), "b4": collections.Counter({b4: n}),
                "bodies": [bytes(2) + b4 + bytes(4)]}
    before = {("S", 0x10): f(50, 10, b"aaaa"), ("S", 0x20): f(50, 20, b"bbbb"), ("S", 0x30): f(50, 30, b"cccc"),
              ("S", 0x25): f(1, 7, b"\0\0\0\0"), ("S", 0x27): f(1, 9, b"zzzz")}   # (0x27: once, fits 0x22 by shape)
    after = {("S", 0x10): f(50, 10, b"aaaa"), ("S", 0x1d): f(50, 20, b"bbbb"), ("S", 0x2d): f(50, 30, b"cccc"),
             ("S", 0x22): f(1, 9, b"zzzz")}
    t = remap(before, 1, after, 1)
    assert t[("S", 0x10)] == (0x10, "matched") and t[("S", 0x20)] == (0x1d, "matched"), t
    assert t[("S", 0x25)] == (0x22, "run 0x20..0x30") and t[("S", 0x27)] == (0x24, "run 0x20..0x30"), t
    assert runs(t) == [("S", 0x10, 0x10, 0), ("S", 0x20, 0x30, -3)], runs(t)
    r = renumbering(t, "2026-11-18T00:00:00-06:00", None, "x")
    assert r["S"] == {"0x10": "0x10", "0x1d": "0x20", "0x22": "0x25", "0x24": "0x27", "0x2d": "0x30"} and r["C"] == {}, r
    assert r["how"] == {"S": {"0x22": "run 0x20..0x30", "0x24": "run 0x20..0x30"}}, r["how"]
    t = remap(before, 1, after, 1, also=[("S", 0x28), ("S", 0x40)], confirmed={("S", 0x50): (0x4c, "pairs with 0x4b")})
    assert t[("S", 0x28)] == (0x25, "run 0x20..0x30, not seen before") and t[("S", 0x40)][0] is None, t
    assert t[("S", 0x50)] == (0x4c, "checked: pairs with 0x4b"), t
    # an isolated shift between two agreeing neighbours is dropped; below the lowest unmoved match, nothing moved
    b2 = {**before, ("S", 0x24): f(50, 24, b"dddd"), ("S", 0x5): f(1, 5, b"eeee")}
    a2 = {**after, ("S", 0x26): f(50, 24, b"dddd")}
    t = remap(b2, 1, a2, 1)
    assert t[("S", 0x24)] == (0x21, "run 0x20..0x30") and t[("S", 0x5)] == (0x5, "below 0x10, which didn't move"), t
    print("remap_packets self-check: ok")


def renumbering(table, since, build, source):
    """client-server's renumbering file: {"from", "build", "source", "S": {after: before}, "C": {...}}."""
    out = {"from": since, "build": build, "source": source, "S": {}, "C": {}, "how": {}}
    for (d, op), (new, how) in sorted(table.items()):
        if new is not None:
            out[d][f"0x{new:x}"] = f"0x{op:x}"
            if how != "matched":   # (how each one not matched by its shape was placed)
                out["how"].setdefault(d, {})[f"0x{new:x}"] = how
    return out


def _option(argv, name):
    if name not in argv:
        return None, argv
    i = argv.index(name)
    return argv[i + 1], argv[:i] + argv[i + 2:]


def main(argv):
    if argv == ["--selfcheck"]:
        return _selfcheck()
    md, argv = _option(argv, "--md")
    renum, argv = _option(argv, "--renumbering")
    since, argv = _option(argv, "--from")
    build, argv = _option(argv, "--build")
    confirmed = {}
    while "--confirm" in argv:
        spec, argv = _option(argv, "--confirm")   # S:0x456=0x452:why
        d, rest = spec.split(":", 1)
        pair, why = rest.split(":", 1)
        old, new = pair.split("=")
        confirmed[(d, int(old, 16))] = (int(new, 16), why)
    if renum and not since:
        sys.exit("--renumbering needs --from (when the update's numbers start, e.g. 2026-11-18T00:00:00-06:00)")
    if "--" not in argv:
        sys.exit(__doc__)
    i = argv.index("--")
    before, hb = read(argv[:i])
    after, ha = read(argv[i + 1:])
    names = _names()
    table = remap(before, hb, after, ha, also=names, confirmed=confirmed)
    lines = ["| dir | before | after | how | name |", "|---|---|---|---|---|"]
    for (d, op), (new, how) in sorted(table.items()):
        lines.append(f"| {d} | {op:#x} | {'?' if new is None else f'{new:#x}'} | {how} | {names.get((d, op), '')} |")
    head = ["| dir | before | shift |", "|---|---|---|"] + [
        f"| {d} | {a:#x}..{b:#x} | {s:+d} |" for d, a, b, s in runs(table)]
    text = "\n".join(head + [""] + lines) + "\n"
    if md:
        open(md, "w").write(text)
    if renum:
        source = "tools/remap_packets.py (MapleMarket): " + " ".join(os.path.basename(p) for p in argv if p != "--")
        with open(renum, "w") as f:
            json.dump(renumbering(table, since, build, source), f, indent=1)
            f.write("\n")
    print(text)
    known = sum(new is not None for new, _ in table.values())
    print(f"{known} of {len(table)} messages placed; {len(table) - known} unknown")


if __name__ == "__main__":
    main(sys.argv[1:])
