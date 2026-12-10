"""No restart while the launcher's download moves, and UPDATE pressed where PLAY should be (mini-10 :6, 2026-12-10
00:13-00:41: the 12-09 patch downloading after PLAY, 28% and moving, when the 10-s look at the VPN exit said "reached
nothing": ExitDead, everything restarted, the update cut off; every start after it found UPDATE in PLAY's place, waited
for PLAY and gave up, ALERT account_fix_stuck; owner: "you shouldnt interrupt it and restart it when its downloading"):
- after PLAY, the exit isn't looked at while the % moves, however dead the look says it is: no ExitDead;
- the % standing still DOWNLOAD_STALL_S: the exit looked at again, dead, ExitDead;
- a download that keeps moving past UPDATE_MAX_S is still waited for, then PLAY again when it's done;
- the launcher showing UPDATE where PLAY stands, before PLAY or after it: UPDATE clicked there, the update waited for,
  then PLAY;
- a news card's or a banner's "UPDATE" (lower, or to the right) is never clicked.
Offline: the launcher's words faked from the clock, the clock faked, vpn_dead a stand-in.

    python tests/test_launcher_download_hold.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import account_recover_mac as ar  # noqa: E402
import maintenance  # noqa: E402

W, H = 1024, 720
BASE = [("MapleStory", 112, 126), ("Classic World", 201, 233)]
BANNER = [("V.3", 60, 579), ("UPDATE", 120, 579), ("PATCH", 190, 579), ("NOTES", 250, 579),   # (a card's picture)
          ("Scheduled", 800, 533), ("Game", 860, 533), ("Update", 910, 533)]                    # (a news card)
checks = []


class Clock:
    t = 1000.0

    def time(self):
        return self.t

    def sleep(self, s):
        self.t += s


clock = Clock()
state = {}


def page():
    """The launcher's words now: state["script"](seconds since the start) -> words."""
    return state["script"](clock.t - 1000.0)


def reset(script, dead=True, game_after_play=None):
    clock.t = 1000.0
    state.update(script=script, dead=dead, looks=0, clicks=[], game_at=None, game_after_play=game_after_play,
                 plays=0, log=[])


def vpn_dead():
    state["looks"] += 1
    return state["dead"]


def click(x, y):
    words = page()   # (the page the click was made on, before it changes)
    hit = next((t.strip().upper() for t, wx, wy in words if abs(wx - x) < 3 and abs(wy - y) < 3), None)
    state["clicks"].append((x, y, clock.t - 1000.0, hit))
    if hit == "PLAY":
        state["plays"] += 1
        if state["game_after_play"] is not None and state["plays"] >= state["game_after_play"]:
            state["game_at"] = clock.t + 3


def find_window(title):
    return 77 if state["game_at"] is not None and clock.t >= state["game_at"] else None


def play():
    try:
        got = ar.play(lambda m: state["log"].append(m))
        return got, None, clock.t - 1000.0
    except ar.Stuck as e:
        return str(e), type(e).__name__, clock.t - 1000.0


def clicked(word):
    """The clicks on this word so far: (x, y, seconds since the start, word)."""
    return [c for c in state["clicks"] if c[3] == word]


def pct_page(pct):
    return BASE + BANNER + [(f"{pct}%", 140, 291), ("Downloaded", 210, 281), ("Installed", 210, 299)]


NAMES = ("_launcher_windows", "_front", "_grab", "_words", "_nudge_if_blank", "_click", "_shot", "_google_words", "time",
         "vpn_dead", "_close_popup")
saved = {n: getattr(ar, n) for n in NAMES}
saved_find, saved_activate, saved_list, saved_maint = ar.gio.find_window, ar.gio.activate, ar.gio.list_windows, maintenance.close
try:
    maintenance.close = lambda log: False
    win = {"id": 1, "x": 0, "y": 0, "w": W, "h": H, "owner": "nexon_client.exe", "title": "Nexon Global Launcher"}
    ar._launcher_windows = lambda: [win]
    ar._front = lambda w: None
    ar._grab = lambda ws: (__import__("numpy").zeros((H, W, 3), "uint8"), 0, 0)
    ar._words = lambda img: page()
    ar._nudge_if_blank = lambda *a, **k: None
    ar._click = click
    ar._shot = lambda *a: None
    ar._google_words = lambda: None
    ar._close_popup = lambda wins, popups, log: False
    ar.time = clock
    ar.vpn_dead = vpn_dead
    ar.gio.find_window = find_window
    ar.gio.activate = lambda hwnd: None
    ar.gio.list_windows = lambda *a: []   # (the "no PLAY" note lists windows: no X display here)

    # PLAY, then the patch downloads 1% every 5 s to 60% and stands still there; the exit's look says dead all along
    def stalls(s):
        if s < 3:
            return BASE + BANNER + [("PLAY", 151, 291)]
        return pct_page(min(60, int((s - 3) / 5)))
    reset(stalls, dead=True)
    msg, kind, took = play()
    moved_until = 3 + 60 * 5
    checks.append(("a moving download, the look saying dead: no ExitDead while it moves", took > moved_until, True))
    checks.append(("... the % standing still DOWNLOAD_STALL_S: ExitDead then",
                   (kind, moved_until + ar.DOWNLOAD_STALL_S <= took <= moved_until + ar.DOWNLOAD_STALL_S + ar.VPN_LOOK_S + 5),
                   ("ExitDead", True)))
    checks.append(("... and its message says the download stood still", "stood still" in msg, True))
    checks.append(("... the exit not looked at while it moved",
                   state["looks"] <= 1 + (took - moved_until - ar.DOWNLOAD_STALL_S) // ar.VPN_LOOK_S + 1, True))

    # no download at all: the exit dead, ExitDead at its first look as before
    reset(lambda s: BASE + BANNER + [("PLAY", 151, 291)] if s < 3 else BASE + BANNER, dead=True)
    msg, kind, took = play()
    checks.append(("no download, the exit dead: ExitDead at the first look, as before",
                   (kind, took <= ar.VPN_LOOK_S + 5), ("ExitDead", True)))

    # a slow download that keeps moving past UPDATE_MAX_S (1% every 25 s: 2500 s): waited for, then PLAY again, the game
    def slow(s):
        if s < 3:
            return BASE + BANNER + [("PLAY", 151, 291)]
        p = int((s - 3) / 25)
        return pct_page(p) if p < 100 else BASE + BANNER + [("PLAY", 151, 291)]
    reset(slow, dead=True, game_after_play=2)
    got, kind, took = play()
    checks.append(("a download moving past UPDATE_MAX_S: waited for to the end, the game started after PLAY again",
                   (got, kind, took > ar.UPDATE_MAX_S), (77, None, True)))
    checks.append(("... and said so", any("PLAY again (the update is done)" in m for m in state["log"]), True))

    # UPDATE where PLAY stands before PLAY (an update cut off before), the exit's look saying dead all along: UPDATE
    # clicked there, the update (3 s a %) waited for, never cut off, then PLAY, the game
    def resumed(s):
        u = clicked("UPDATE")
        if not u:
            return BASE + BANNER + [("UPDATE", 151, 291)]
        p = int((s - u[0][2]) / 3)
        return pct_page(p) if p < 100 else BASE + BANNER + [("PLAY", 151, 291)]
    reset(resumed, dead=True, game_after_play=1)
    got, kind, took = play()
    checks.append(("UPDATE in PLAY's place before PLAY: clicked there, the update waited for, the game after PLAY",
                   (got, kind, [c[:2] for c in clicked("UPDATE")]), (77, None, [(151, 291)])))
    checks.append(("... never the banner's or the news card's", any(c[:2] in ((120, 579), (910, 533)) for c in state["clicks"]),
                   False))

    # only the banner's and the news card's "Update": nothing clicked, the PLAY wait runs out as before
    reset(lambda s: BASE + BANNER, dead=False)
    msg, kind, took = play()
    checks.append(("only a banner's and a news card's UPDATE: nothing clicked, Stuck for no PLAY",
                   (kind, state["clicks"], "PLAY button didn't show" in msg), ("Stuck", [], True)))

    # the update stopping before it finished after PLAY: UPDATE again (a PLAY try), then the game
    def stops(s):
        pl, up = clicked("PLAY"), clicked("UPDATE")
        if not pl:
            return BASE + BANNER + [("PLAY", 151, 291)]
        if not up:
            p = int((s - pl[0][2]) / 3)
            return pct_page(p) if p < 40 else BASE + BANNER + [("UPDATE", 151, 291)]
        p = 40 + int((s - up[0][2]) / 3)
        return pct_page(p) if p < 100 else BASE + BANNER + [("PLAY", 151, 291)]
    reset(stops, dead=False, game_after_play=2)
    got, kind, took = play()
    checks.append(("the update stopping at 40% after PLAY: UPDATE again, then PLAY, the game",
                   (got, kind, [c[3] for c in state["clicks"]]), (77, None, ["PLAY", "UPDATE", "PLAY"])))
    checks.append(("... said as UPDATE again", any("UPDATE again (the update stopped before it finished)" in m
                                                   for m in state["log"]), True))
finally:
    for n, v in saved.items():
        setattr(ar, n, v)
    ar.gio.find_window, ar.gio.activate, ar.gio.list_windows, maintenance.close = saved_find, saved_activate, saved_list, saved_maint

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(f"{'ok  ' if good else 'FAIL'} {name}" + ("" if good else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)
