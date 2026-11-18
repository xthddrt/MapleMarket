"""After a game update renumbers the messages: old number -> new number for every message, from a client-server
recording before the update and one after (owner, 2026-11-18: "there should be enough data to remap everything now").

    .venv/bin/python tools/remap_packets.py BEFORE.jsonl [...] -- AFTER.jsonl [...] [--md out.md]

The game's message list keeps its order; an update adds or removes entries, so the numbers move in runs, each by one
amount (2026-11-18: server 0..0xac +0, 0xad..0xfe -1, 0x10e..0x183 -3, 0x18c..0x26f -4, 0x279..0x2bb -3, ...).
1. Shape: each message before is scored against the ones 10 below to 5 above it after: its lengths, the 4 bytes after
   the number, its rate. A clear best (score >= 0.6, 0.15 ahead of the next) is "matched".
2. Runs: a message between two matched ones that moved by the same amount moved by that amount too ("run").
3. Content: a message still open is matched by 4-byte pieces of its bodies that the candidates share (the same NPCs,
   items, names on both days), when one candidate shares far more ("content"); else it stays unknown.
Names come from client-server's traffic/protocol.py (its numbers are the ones before the update) when it's there.
Read-only: writes nothing but --md.
"""
import collections
import json
import os
import sys

MIN_SCORE, MIN_LEAD = 0.6, 0.15
SAMPLES = 300


def read(paths):
    """{(direction 'S'/'C', number): {"n", "len": Counter, "b4": Counter, "bodies": [first SAMPLES]}}, hours."""
    feat = collections.defaultdict(lambda: {"n": 0, "len": collections.Counter(), "b4": collections.Counter(),
                                            "bodies": []})
    first = last = None
    for path in paths:
        for line in open(path, "rb"):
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


def remap(before, hb, after, ha):
    """{(d, old): (new or None, how)} for every message seen before the update."""
    shape = {}
    for (d, op), f in before.items():
        cands = sorted(((shape_score(f, hb, after[(d, op + k)], ha), k) for k in range(-10, 6) if (d, op + k) in after),
                       reverse=True)
        if cands and cands[0][0] >= MIN_SCORE and (len(cands) < 2 or cands[0][0] - cands[1][0] >= MIN_LEAD):
            shape[(d, op)] = cands[0][1]
    out = {}
    for (d, op), f in sorted(before.items()):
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
              ("S", 0x25): f(1, 7, b"\0\0\0\0")}
    after = {("S", 0x10): f(50, 10, b"aaaa"), ("S", 0x1d): f(50, 20, b"bbbb"), ("S", 0x2d): f(50, 30, b"cccc"),
             ("S", 0x22): f(1, 9, b"zzzz")}
    t = remap(before, 1, after, 1)
    assert t[("S", 0x10)] == (0x10, "matched") and t[("S", 0x20)] == (0x1d, "matched"), t
    assert t[("S", 0x25)] == (0x22, "run 0x20..0x30"), t
    assert runs(t) == [("S", 0x10, 0x10, 0), ("S", 0x20, 0x30, -3)], runs(t)
    print("remap_packets self-check: ok")


def main(argv):
    if argv == ["--selfcheck"]:
        return _selfcheck()
    md = None
    if "--md" in argv:
        i = argv.index("--md")
        md, argv = argv[i + 1], argv[:i] + argv[i + 2:]
    if "--" not in argv:
        sys.exit(__doc__)
    i = argv.index("--")
    before, hb = read(argv[:i])
    after, ha = read(argv[i + 1:])
    table, names = remap(before, hb, after, ha), _names()
    lines = ["| dir | before | after | how | name |", "|---|---|---|---|---|"]
    for (d, op), (new, how) in sorted(table.items()):
        lines.append(f"| {d} | {op:#x} | {'?' if new is None else f'{new:#x}'} | {how} | {names.get((d, op), '')} |")
    head = ["| dir | before | shift |", "|---|---|---|"] + [
        f"| {d} | {a:#x}..{b:#x} | {s:+d} |" for d, a, b, s in runs(table)]
    text = "\n".join(head + [""] + lines) + "\n"
    if md:
        open(md, "w").write(text)
    print(text)
    known = sum(new is not None for new, _ in table.values())
    print(f"{known} of {len(table)} messages placed; {len(table) - known} unknown")


if __name__ == "__main__":
    main(sys.argv[1:])
