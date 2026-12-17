"""A buy order's trip (shop_reader.RUSH) at the fastest people's pace, never faster (owner, 2026-11-30: "slowed down to
what is concievably the fastest human consistently can do ... the top 90 percentile fast human"; order 523's inputs on
:8 measured by xinput): glides by RUSH_GLIDE, a look (RUSH_LOOK_S) before an unplaced click and before the channel's
keys, a rest of RUSH_HOVER_S on a placed point, keys held RUSH_KEY_S, Down then Shift RUSH_DROP_GAP_S apart. The
scraper's own pace (no RUSH) unchanged. Offline: the inputs and the clock faked.

    python tests/test_rush_pace.py      ends with FAILURES: n
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import shop_reader as sr  # noqa: E402
import channel  # noqa: E402
import room_mover as rm  # noqa: E402

clock, events, pos = [0.0], [], [[0, 0]]


def sleep(s):
    clock[0] += max(0.0, s)


def log(what):
    events.append((round(clock[0], 4), what))


sr.time.sleep = sleep   # (one time module: every module's sleeps go on the fake clock)
g = sr.gio
g.cursor_pos = lambda: tuple(pos[0])
g.set_cursor_pos = lambda x, y: (pos.__setitem__(0, [x, y]), log(("move", x, y)))
g.key_down = lambda k: log(("down", k))
g.key_up = lambda k: log(("up", k))
g.mouse_down = lambda: log(("press",))
g.mouse_up = lambda: log(("release",))
sr.require_game_in_front = lambda *a: None
sr.client_rect = lambda hwnd: (0, 0, 1366, 768)
sr.GAME_HWND = None
sr.BUYER_PACE[0] = 1.0
checks = []


def glide_s(dist):
    pos[0] = [100, 100]
    events.clear()
    t = clock[0]
    sr.move_mouse(100 + dist, 100, keep_inside=False)
    return clock[0] - t


def at(kind):
    return next(t for t, e in events if e[0] == kind)


sr.RUSH, sr.HUMAN = True, True
for dist, want in ((100, 0.22), (300, 0.35), (580, 0.46)):   # (the distance term since 2026-12-05)
    base = sr.rush_glide_s(dist)
    got = [glide_s(dist) for _ in range(40)]
    checks.append((f"a trip's glide of {dist} px: ~{want} s (0.85-1.15 of it), never the scraper's",
                   (round(base, 2), all(0.85 * base - 0.02 <= x <= 1.15 * base + 0.02 for x in got)), (want, True)))

# an unplaced click: a look before the hand moves, then at least 0.10 s on the point
pos[0] = [100, 100]
events.clear()
t = clock[0]
sr.click(None, 600, 300)
first_move = next(t_ for t_, e in events if e[0] == "move")
checks.append(("a trip's click: a look of 0.15-0.22 s before the hand moves",
               sr.RUSH_LOOK_S[0] <= first_move - t <= sr.RUSH_LOOK_S[1] + 0.01, True))
last_move = max(t_ for t_, e in events if e[0] == "move")
checks.append(("... and it rests on the point 0.10 s or more before the press", at("press") - last_move >= 0.1, True))

# a placed point (the channel's button, aimed at already): no look, but a rest of 0.06-0.10 s, not 5-15 ms
pos[0] = [600, 300]
events.clear()
t = clock[0]
sr.click(None, 600, 300, double=True, placed=True)
checks.append(("a trip's placed double-click: rests 0.06-0.10 s before the press (was 0.005-0.015)",
               sr.RUSH_HOVER_S[0] <= at("press") - t <= sr.RUSH_HOVER_S[1] + 0.01, True))

# keys held
holds = []
for _ in range(40):
    events.clear()
    sr.press_key("up")
    holds.append(at("up") - at("down"))
checks.append(("a trip's key held 0.055-0.09 s (was 0.04-0.08)",
               all(sr.RUSH_KEY_S[0] - 0.001 <= h <= sr.RUSH_KEY_S[1] + 0.001 for h in holds), True))

# the channel's Esc and Enter: a look first
events.clear()
t = clock[0]
channel._key("enter")
checks.append(("the channel's Enter on a trip: 0.15-0.22 s after the menu is seen (was 0.13 s after Esc's release)",
               sr.RUSH_LOOK_S[0] <= at("down") - t <= sr.RUSH_LOOK_S[1] + 0.01, True))

# the drop: Down, then Shift, never in the same moment
rm.my_dot = lambda f: (0, 0)
rm.packet_dot = lambda: (0, 0)
rm.find_dot = lambda hwnd: (0, 0)
sr.grab = lambda hwnd: None
events.clear()
rm._drop_floor(None, 0)
down = next(t_ for t_, e in events if e == ("down", "down"))
shift = next(t_ for t_, e in events if e == ("down", "shift"))
checks.append(("a trip's drop: Shift 25-60 ms after Down (order 523: the same millisecond)",
               sr.RUSH_DROP_GAP_S[0] <= shift - down <= sr.RUSH_DROP_GAP_S[1] + 0.001, True))

# the scraper (no RUSH, not the buy-order runner): the trip's curve x SCRAPER_GLIDE (owner, 2026-12-05)
sr.RUSH, sr.HUMAN = False, False
base = sr.rush_glide_s(580) * sr.SCRAPER_GLIDE
got = [glide_s(580) for _ in range(20)]
checks.append(("the scraper's glide of 580 px: the trip's curve x SCRAPER_GLIDE",
               all(0.85 * base - 0.02 <= x <= 1.15 * base + 0.02 for x in got), True))
events.clear()
t = clock[0]
channel._key("esc")
checks.append(("the scraper's channel key: no look added", abs(at("down") - t) < 0.001, True))

# Top speed (owner, 2026-12-01): a trip with an order worth 200k+ at TOP_PACE (0.7) of every person-bound time; the press
# held as before (the game's limit); back to the runner's pace once the buying is done
import buyer  # noqa: E402
sr.RUSH, sr.BUYER_PACE[0] = True, 1.075
checks.append(("no trip (its buying done): the runner's own pace", (buyer.top_speed(()), sr.TOP, sr.BUYER_PACE[0]),
               (False, False, 1.075)))
checks.append(("any order, even one of no known profit: top speed, every input x 0.7 (owner, 2026-12-04)",
               (buyer.top_speed([{"expected_profit": 5_000}, {"expected_profit": None}]), sr.TOP, sr.BUYER_PACE[0]),
               (True, True, 0.7)))
base = sr.rush_glide_s(580)
got = sorted(glide_s(580) for _ in range(400))
checks.append(("top speed: a glide of 580 px in 0.7 of the trip's (0.32 s, not 0.46), its slowest 10% slower than before "
               "2026-12-17 (285)", all(0.7 * 0.85 * base - 0.02 <= x <= 0.7 * 1.265 * base + 0.02 for x in got), True))
checks.append(("... typically 1-11% slower than 0.7 of it, the fastest as fast as before, more spread",
               (1.01 <= got[200] / (0.7 * base) <= 1.11, got[0] <= 0.7 * 0.88 * base, got[-1] >= 0.7 * 1.2 * base),
               (True, True, True)))
sr.TOP = False   # (storage goes at RUSH too, not a buy trip: as before)
got = [glide_s(580) for _ in range(200)]
checks.append(("RUSH without a buy trip (storage): the glide's spread as before",
               all(0.7 * 0.85 * base - 0.02 <= x <= 0.7 * 1.15 * base + 0.02 for x in got), True))
sr.TOP = True
pos[0] = [100, 100]
events.clear()
t = clock[0]
sr.click(None, 600, 300)
first_move = next(t_ for t_, e in events if e[0] == "move")
checks.append(("top speed: the look before the hand moves a quick person's, not shortened (owner, 2026-12-05)",
               sr.RUSH_LOOK_S[0] - 0.001 <= first_move - t <= sr.RUSH_LOOK_S[1] + 0.01, True))
holds = []
for _ in range(30):
    events.clear()
    sr.press()
    holds.append(at("release") - at("press"))
checks.append(("top speed: a press held 40 ms or more as before (the game misses shorter ones)", min(holds) >= 0.04 - 2e-4, True))   # (the log rounds to 0.1 ms)
checks.append(("top speed: no calm pauses alone in a shop", buyer._alone(), False))
buyer.after_buy_pause()
checks.append(("the buying done: the runner's own pace back", (sr.TOP, sr.BUYER_PACE[0], sr.RUSH), (False, 1.075, False)))
sr.BUYER_PACE[0] = 1.0

bad = 0
for name, got_, want_ in checks:
    ok = got_ == want_
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"(got {got_!r}, want {want_!r})")
print("FAILURES:", bad)
