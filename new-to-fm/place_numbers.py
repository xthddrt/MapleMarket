"""The island's message numbers for a new game build, from a recording of it (owner, 2026-12-10: "make it robust so future
patches it can still functional or be easily made functional"; new-to-fm/README.md, "After a game update").

    python new-to-fm/place_numbers.py RECORDING...          what each island name's number is in the recording's build
    python new-to-fm/place_numbers.py --learn RECORDING...  the recordings' shapes into data/island_shapes.json (only
                                                            builds packet_numbers.py knows the island numbers of)

The recording: captures/packets/proxy-*.jsonl[.gz] made with RECORD_ALL (packet_proxy.py), as new_to_fm.py makes it for a
build without island numbers (its fm stage then plays maple_island.probe: swings, steps, pick-ups on Snail Hunting
Ground I). A recording made without RECORD_ALL holds only numbers already known: nothing to place from.

How: a game update moves the message list in runs (packet_numbers.py: S 0x3c4..0x46f -8 on 12-09), but a message's body
keeps its layout, so its lengths stay (mob_enter 313 bytes, mob_hp 11, pick_up 36, ...). Each name's lengths, kept in
data/island_shapes.json (lengths and counts only: no bodies, nothing of an account), are matched against every message
of the same side near its last known number (-WINDOW_BELOW..+WINDOW_ABOVE). A clear best match is "placed"; a close second
is "unsure" (both shown), and no match "not seen" (the recording didn't have it: the probe never makes NPC dialog, AP or
SP; those come from a run's own fm stage with RECORD_ALL on, as it reaches them). The answer is a suggestion to check
and put in packet_numbers.py's new set, with the shifts it implies (one run, one shift: a lone odd one wants a look).
Read-only, but for --learn.
"""
import collections
import gzip
import json
import os
import sys

KIT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(KIT))
sys.path.insert(0, KIT)
import island_numbers as isn  # noqa: E402
import packet_numbers  # noqa: E402

SHAPES = isn.SHAPES
WINDOW_BELOW, WINDOW_ABOVE = 40, 16   # (an update moved them -10..+0 so far, 2026-11-18..12-09)
MIN_SCORE, MIN_LEAD = 0.6, 0.15
MAX_COUNT = 5000                      # (counts kept per name in the shapes: enough to weigh, small enough to keep)


def read(paths):
    """{build: {(side, number): Counter of body lengths}}, side 'server'/'client', by each connection's build line."""
    out = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    build = {}
    for path in paths:
        for line in (gzip.open(path, "rt") if path.endswith(".gz") else open(path)):
            try:
                if line.startswith('{"kind": "build"'):
                    r = json.loads(line)
                    build[r["conn"]] = int(r["build"], 16) if r.get("build") else None
                elif line.startswith('{"kind": "message"'):
                    r = json.loads(line)
                    side = "server" if r["direction"] == "server_to_client" else "client"
                    out[build.get(r["conn"])][(side, int(r["opcode"], 16))][len(r["body_hex"]) // 2] += 1
            except (ValueError, KeyError, TypeError):
                continue   # (a cut line)
    return out


def load_shapes():
    try:
        with open(SHAPES) as f:
            return {k: collections.Counter({int(n): c for n, c in v["len"].items()}) for k, v in json.load(f).items()}
    except FileNotFoundError:
        return {}


def overlap(a, b):
    sa, sb = sum(a.values()), sum(b.values())
    return sum(min(a[k] / sa, b.get(k, 0) / sb) for k in a) if sa and sb else 0.0


def last_known(side, name):
    """The newest number packet_numbers.py has for a name (where to look around), and that set's name."""
    for s in packet_numbers.SETS:
        if name in s.get(side, {}):
            return s[side][name], s["name"]
    return None, None


def place(msgs, shapes, names=None):
    """[(side, name, verdict, number or None, shift, [(score, number)...])] for every island name (or `names`)."""
    rows = []
    for side in isn.SIDES:
        for name in (names or isn.names(side)):
            if name not in isn.names(side):
                continue
            ref, _ = last_known(side, name)
            shape = shapes.get(f"{side} {name}")
            if ref is None or not shape:
                rows.append((side, name, "no reference", None, None, []))
                continue
            cands = sorted(((round(overlap(shape, c), 2), op) for (sd, op), c in msgs.items()
                            if sd == side and ref - WINDOW_BELOW <= op <= ref + WINDOW_ABOVE), reverse=True)
            cands = [c for c in cands if c[0] > 0.2][:3]
            if not cands or cands[0][0] < MIN_SCORE:
                rows.append((side, name, "not seen", None, None, cands))
            elif len(cands) > 1 and cands[0][0] - cands[1][0] < MIN_LEAD:
                rows.append((side, name, "unsure", cands[0][1], cands[0][1] - ref, cands))
            else:
                rows.append((side, name, "placed", cands[0][1], cands[0][1] - ref, cands))
    return rows


def learn(by_build, shapes):
    """The shapes of every island name in recordings of builds whose numbers are known, added to `shapes`."""
    learnt = collections.Counter()
    for build, msgs in by_build.items():
        have = isn.for_build(build)
        for (side, name), op in have.items():
            c = msgs.get((side, op))
            if c:
                key = f"{side} {name}"
                merged = shapes.get(key, collections.Counter()) + c
                total = sum(merged.values())
                if total > MAX_COUNT:   # (scaled down, its proportions kept)
                    merged = collections.Counter({n: max(1, v * MAX_COUNT // total) for n, v in merged.items()})
                shapes[key] = merged
                learnt[key] += sum(c.values())
    return learnt


def main(argv):
    learn_mode = "--learn" in argv
    paths = [a for a in argv if a != "--learn"]
    if not paths:
        sys.exit(__doc__)
    by_build, shapes = read(paths), load_shapes()
    if learn_mode:
        got = learn(by_build, shapes)
        with open(SHAPES, "w") as f:
            json.dump({k: {"len": {str(n): c for n, c in sorted(v.items())}} for k, v in sorted(shapes.items())}, f,
                      indent=1)
            f.write("\n")
        for k, n in sorted(got.items()):
            print(f"  {k}: {n} messages")
        print(f"{SHAPES}: {len(shapes)} names" if got else "nothing learnt (no build of these has island numbers)")
        return
    for build, msgs in by_build.items():
        known = packet_numbers.for_build(build)
        print(f"== build {build:#x}" if build is not None else "== build unknown", "(packet_numbers.py: " +
              (f"set {known['name']})" if known else "no set)"), f"{sum(sum(c.values()) for c in msgs.values())} messages")
        rows = place(msgs, shapes)
        for side, name, verdict, op, shift, cands in rows:
            ref, rname = last_known(side, name)
            now = isn.for_build(build).get((side, name))
            was = f"{ref:#x} ({rname})" if ref is not None else "-"
            got = f"{op:#x} ({shift:+d})" if op is not None else "-"
            check = "" if now is None else ("  = its set's" if now == op else f"  (its set says {now:#x})")
            alts = ", ".join(f"{o:#x} {s}" for s, o in cands)
            print(f"  {side:6} {name:17} {verdict:12} {got:14} was {was:22} [{alts}]{check}")
        placed = {(s, n): op for s, n, v, op, _, _ in rows if v == "placed"}
        if placed:
            print("  for packet_numbers.py's new set (check each, then new-to-fm/README.md's steps):")
            for side in isn.SIDES:
                line = ", ".join(f'"{n}": {op:#X}'.replace("0X", "0x") for (s, n), op in placed.items() if s == side)
                if line:
                    print(f"    {side}: {line}")


if __name__ == "__main__":
    main(sys.argv[1:])
