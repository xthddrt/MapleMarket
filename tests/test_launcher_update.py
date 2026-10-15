"""After PLAY the launcher may download a patch first, then show PLAY again (owner, 2026-10-15, shown after the
maintenance): account_recover.play waits through the download, clicks PLAY a second time, then takes the game window;
"under maintenance" ends the start at once (Stuck). Offline: the launcher's words, the windows and clicks stubbed."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import account_recover as ar  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


saved = (ar.close_whats_new, ar._front, ar._grab, ar._words, ar._windows, ar._click, ar._shot, ar.time.sleep,
         ar.UPDATE_LOOK_S)
clock = [0.0]
real_time = ar.time.time
ar.time.time = lambda: clock[0]
ar.time.sleep = lambda s: clock.__setitem__(0, clock[0] + s)
ar.UPDATE_LOOK_S = 0
ar.close_whats_new = lambda launcher, log: False
ar._front = lambda h: None
ar._grab = lambda h: ("img", 0, 0)
ar._shot = lambda img, what: None
clicks = []
ar._click = lambda x, y: clicks.append((x, y))

# the launcher's screens in turn: PLAY; a download (0%, 47%, 61%); PLAY again; then the game window
screens = [[("PLAY", 10, 20)]] + [[("0%", 5, 5), ("Downloaded", 9, 9)]] * 3 + [[("47%", 5, 5)]] * 3 + \
          [[("61%", 5, 5), ("Installed", 9, 9)]] * 3 + [[("PLAY", 10, 20)]] + [[]] * 3
seen = {"n": 0}


def words(img):
    i = min(seen["n"], len(screens) - 1)
    seen["n"] += 1
    return screens[i]


ar._words = words
game = {"after": len(screens) - 2}
ar._windows = lambda test: [42] if test(ar.GAME_TITLE) and seen["n"] >= game["after"] else (
    [7] if not test(ar.GAME_TITLE) else [])
logs = []
got = ar.play(7, logs.append)
check("a download after PLAY, then PLAY again: the game window", got, 42)
check("PLAY clicked twice (the second after the update)", len(clicks), 2)
check("the update's progress logged", [l for l in logs if "updating" in l], [
    "  account fix: the launcher is updating the game (0%)", "  account fix: the launcher is updating the game (47%)",
    "  account fix: the launcher is updating the game (61%)"])

# the game under maintenance: PLAY greyed, the launcher says so -> Stuck at once (not 240 s)
screens[:] = [[("PLAY", 10, 20)], [("PLAY", 10, 20), ("The game is currently under maintenance.", 300, 20)]]
seen["n"] = 0
clicks.clear()
ar._windows = lambda test: [] if test(ar.GAME_TITLE) else [7]
start = clock[0]
try:
    ar.play(7, logs.append)
    got = "returned"
except ar.Stuck as e:
    got = str(e)
check("under maintenance: Stuck at once", (got, clock[0] - start < 10),
      ("the game is under maintenance (the launcher's PLAY is greyed)", True))

(ar.close_whats_new, ar._front, ar._grab, ar._words, ar._windows, ar._click, ar._shot, ar.time.sleep,
 ar.UPDATE_LOOK_S) = saved
ar.time.time = real_time
bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
