"""The fight's first swing, by the machine's own pace (new-to-fm/maple_island.py: swing_now, screen_closing; owner,
2026-12-10, mini-8 :7: "the character still runs into the snail a little too much ... adjust the logic a touch to make it
not run into the mob as often"). That run's first hits landed at 48 px median (21 of 48 under 40; ~65 meant): its swing's
message came 0.16 s after the deciding look, not ATTACK_LEAD_S's 0.12, and with looks ~0.15 s apart a walk in closed
~23 px between two, past the 80 px cap at one and too near at the next (83, then 48).

    python tests/test_island_approach.py      ends with FAILURES: n
"""
import os
import sys
import warnings

warnings.filterwarnings("ignore")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "new-to-fm"))
import maple_island as mi  # noqa: E402

LEAD, LOOK = 0.17, 0.15      # (mini-8 :7, 2026-12-10: the measured lead, the looks' pace)
WALK = mi.WALK_PX_S
first = lambda seq, closing, lead=LEAD, look=LOOK, standing=False: next(   # noqa: E731
    (d for d in seq if mi.swing_now(d, closing, lead, look, standing)), None)
before = lambda d, closing: d <= min(mi.REACH_AHEAD, mi.START_PX + closing * mi.ATTACK_LEAD_S)   # noqa: E731

checks = [
    ("walking in, mini-8's looks 134, 107, 83, 60: the old rule swung at 60 (37 px at the swing), now at 83",
     ([d for d in (134, 107, 83, 60) if before(d, WALK)][:1], first((134, 107, 83, 60), WALK)), ([60], 83)),
    ("... where that swing starts: ~57 px, not ~34",
     (round(83 - WALK * LEAD), round(60 - WALK * LEAD)), (57, 34)),
    ("walking in, looks every 0.15 s: never a swing that starts beyond reach (where it'll be, not the look's)",
     max(d - WALK * LEAD for d in range(40, 200) if mi.swing_now(d, WALK, LEAD, LOOK, False)) <= mi.REACH_AHEAD, True),
    ("... and a look early only when the next would start it nearer than LATE_PX",
     [d for d in range(40, 200) if mi.swing_now(d, WALK, LEAD, LOOK, False)
      and d - WALK * LEAD > mi.START_PX and d - WALK * (LEAD + LOOK) >= mi.LATE_PX], []),
    ("standing, a snail coming at 43 px/s the packets don't tell of (the screen's): swung at 72, not 65",
     (first(range(90, 40, -1), 43, standing=True), [d for d in range(90, 40, -1) if before(d, 0)][:1]), (72, [65])),
    ("standing, one that doesn't come: swung at from STILL_REACH_PX (no walk in to it from 66-75)",
     (first(range(90, 40, -1), 0, standing=True), first(range(90, 40, -1), 0, standing=False)),
     (mi.STILL_REACH_PX, mi.START_PX)),
    ("a quick machine (lead 0.12, looks 0.05 s): walking in as before, give or take the cap (83 for 80)",
     first(range(120, 40, -1), WALK, 0.12, 0.05), 83),
    ("screen_closing: 110, 104, 97, 90 over 0.45 s: 44 px/s",
     round(mi.screen_closing([(0.0, 110), (0.15, 104), (0.3, 97), (0.45, 90)])), 44),
    ("... another mob taken for it (a jump over 60 px): from the jump on",
     round(mi.screen_closing([(0.0, 300), (0.15, 104), (0.3, 97), (0.45, 90)])), 47),
    ("... a mob on the other side, a look with none, under 0.2 s, or going away: 0",
     (mi.screen_closing([(0.0, -110), (0.3, 90)]), mi.screen_closing([(0.0, 110), (0.3, None)]),
      mi.screen_closing([(0.3, 95), (0.45, 90)]), mi.screen_closing([(0.0, 90), (0.3, 110)])), (0.0, 0.0, 0.0, 0.0)),
    ("... a reading's jump within 60 px is no speed past CLOSING_MAX",
     mi.screen_closing([(0.0, 150), (0.2, 95)]) <= mi.CLOSING_MAX, True),
]

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)
