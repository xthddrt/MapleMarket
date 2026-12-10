"""new-to-fm's island messages by name, per game build (new-to-fm/island_numbers.py; owner, 2026-12-10: "make it robust so
future patches it can still functional or be easily made functional"). On 12-10 the first new-to-fm after the 12-09
update stopped at once ("map None"): maple_island.py held 11-24's numbers as literals. The bodies here are 12-10's,
recorded on mini-8 :7 with RECORD_ALL (a new character on Snail Hunting Ground I): a snail seen, hit for 18, killed, its
drop picked up by us, our level-2 AP to HP.

    python tests/test_island_numbers.py      ends with FAILURES: n
"""
import collections
import json
import os
import re
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.join(ROOT, "new-to-fm")
sys.path.insert(0, ROOT)
sys.path.insert(0, KIT)
import island_numbers as isn  # noqa: E402
import maple_island as mi  # noqa: E402
import mob_packets as mp  # noqa: E402
import packet_numbers  # noqa: E402
import place_numbers as pn  # noqa: E402
import stat_packets as sp  # noqa: E402

NEW, OLD = 0x6B18B39C, 0x6B04BC71   # (2026-12-09's build, 2026-11-24's)
B = {k: bytes.fromhex(v) for k, v in json.load(open(os.path.join(ROOT, "tests", "fixtures", "island_20261210.json"))).items()}
SIDE = {"attack": "client", "pick_up": "client", "ap_up": "client"}
num = lambda name: isn.for_build(NEW)[(SIDE.get(name, "server"), name)]   # noqa: E731

checks = [
    ("12-09's set has every required island name", isn.missing(NEW), []),
    ("... and of the optional ones lacks only these (not seen yet: place_numbers.py once a run meets them)",
     isn.missing(NEW, isn.OPTIONAL), ["server quest", "client sp_up", "client use_item"]),
    ("... which have no shape to place them by, so RECORD_ALL isn't kept on for them (new_to_fm.numbers_check)",
     [n for n in isn.missing(NEW, isn.OPTIONAL) if n in isn.shaped()], []),
    ("11-24's set has them all", (isn.missing(OLD), isn.missing(OLD, isn.OPTIONAL)), ([], [])),
    ("a build with no set: everything missing, nothing to read",
     (len(isn.missing(0x12345678)), isn.for_build(0x12345678), isn.for_build(None)),
     (sum(len(v) for v in isn.REQUIRED.values()), {}, {})),
    ("12-09 moved them: the island's server run -8, Shanks's dialog -10 (the shop's run), our mob moves and pick-ups -9, "
     "AP -4, the swing +0",
     {n: isn.for_build(NEW)[k] - isn.for_build(OLD)[k] for k in isn.for_build(NEW) for n in [k[1]]
      if k[1] in ("mob_enter", "mob_leave", "mob_hp", "drop_enter", "drop_leave", "mob_control_move", "pick_up",
                  "ap_up", "attack", "npc_talk")},
     {"mob_enter": -8, "mob_leave": -8, "mob_hp": -8, "drop_enter": -8, "drop_leave": -8, "mob_control_move": -9,
      "pick_up": -9, "ap_up": -4, "attack": 0, "npc_talk": -10}),
    ("the bodies keep their layouts: the snail seen, hit, killed; its drop ours and picked up; AP to HP",
     (mp.mob_enter(B["mob_enter"])[1], mp.mob_hp(B["mob_hp"]), mp.mob_leave(B["mob_leave"]),
      mp.attack(B["attack"])[3][0][:2], mp.drop_enter(B["drop_enter"])[2], mp.drop_leave(B["drop_leave"])[1],
      mp.pick_up(B["pick_up"])[2] == mp.drop_enter(B["drop_enter"])[0], sp.ap_spend(B["ap_up"])),
     (2, (3289866, 53), (3289866, 1), (3289866, 18), 4000001, 2, True, [(0x800, 5)])),
    ("the server's bodies carry their own numbers (their first two bytes) as 12-09's set has them",
     {k: struct.unpack_from("<H", B[k])[0] == num(k) for k in ("mob_enter", "mob_leave", "mob_hp", "drop_enter",
                                                                 "drop_leave")},
     {k: True for k in ("mob_enter", "mob_leave", "mob_hp", "drop_enter", "drop_leave")}),
]

# maple_island.State reads by the recording's build line: the same bodies under 12-09's numbers, and none under 11-24's
def state_after(build, lines):
    st = mi.State.__new__(mi.State)
    st.map = st.me = st.name = st.pos = None
    st.login_at = st.map_at = 0
    st.stats, st.top_hp, st.mobs, st.drops, st.quests = {}, 0, {}, {}, []
    st.levelups, st.mine, st.last_t, st.vx, st.left = [], [], 0, 0, False
    st.kills, st.hurt, st.dead, st.hit_x, st.swing, st.hit, st.npc_text = [], [], [], {}, None, None, []
    st.use_build(build)
    for i, (side, name) in enumerate(lines):
        op = struct.unpack_from("<H", B[name])[0] if side == "server" else num(name)
        r = {"kind": "message", "direction": "server_to_client" if side == "server" else "client_to_server", "conn": 1,
             "time_ns": 1796900000 * 10**9 + i * 10**8, "opcode": f"0x{op:x}", "body_hex": B[name].hex()}
        if st.wanted.search(json.dumps(r).encode()[:200]):
            st.apply(r)
    return st


fight = [("server", "mob_enter"), ("client", "attack"), ("server", "mob_hp"), ("server", "mob_leave"),
         ("server", "drop_enter"), ("client", "pick_up"), ("client", "ap_up")]
new, old = state_after(NEW, fight), state_after(OLD, fight)
checks += [
    ("State on 12-09: the snail killed, its drop seen, our swing, pick-up and AP kept for sent()",
     ([m for _, m in new.kills], list(new.drops), sorted({n for _, n, _ in new.mine})),
     ([3289866], [417], ["ap_up", "attack", "pick_up"])),
    ("State with 11-24's numbers on the same messages: only the swing (0xe1 in both) taken, nothing for what it isn't",
     (old.kills, old.drops, [n for _, n, _ in old.mine], old.mobs), ([], {}, ["attack"], {})),
    ("maple_island.py has no message number of its own any more (island_numbers.py's names only)",
     re.findall(r"(?:op ==|op in|sent\()\s*\(?0x[0-9A-Fa-f]+", open(os.path.join(KIT, "maple_island.py")).read()), []),
]

# place_numbers.py: the shapes in git place a shifted copy of 11-24's numbers, and say what it didn't see
shapes = pn.load_shapes()
fake = collections.defaultdict(collections.Counter)
for key, lens in shapes.items():
    side, name = key.split(" ")
    if name in ("mob_hp", "pick_up", "mob_enter"):
        fake[(side, packet_numbers.for_build(OLD)[side][name] - 6)].update(lens)
rows = {(s, n): (v, op) for s, n, v, op, _, _ in pn.place(fake, shapes)}
checks += [
    ("data/island_shapes.json has every required name",
     [f"{s} {n}" for s in isn.SIDES for n in isn.REQUIRED[s] if f"{s} {n}" not in shapes], []),
    ("place_numbers: three moved by -6 placed there, the rest not seen",
     (rows[("server", "mob_hp")], rows[("client", "pick_up")], rows[("server", "mob_enter")][1],
      rows[("server", "drop_enter")][0]),
     (("placed", 0x3EE - 6), ("placed", 0x329 - 6), 0x3C4 - 6, "not seen")),
]

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)
