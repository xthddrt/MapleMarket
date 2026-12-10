"""A display built from nothing: the launcher's way to PLAY (account_recover_mac._launcher_next and play). Its launcher
opens on the games page, with no PLAY: the MapleStory tab at the bottom (owner, 2026-12-03: "if you look at the launcher
bottom left there is a maplestory button. you have to click that to get to the launcher's play button"), Classic World,
DOWNLOAD, the Download window's Download, the download waited for, then PLAY. Offline: the launcher's words as OCR read
them on :6's new launcher, 2026-12-03 12:44-12:50 (in its 1024 x 720 picture), and the clock faked.

    python tests/test_launcher_first_install.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import account_recover_mac as ar  # noqa: E402

W, H = 1024, 720
BAR = [("All Games", 58, 695), ("MapleStory", 199, 696), ("MapleStory M", 306, 696), ("MapleStory Worlds", 629, 696)]
GAMES = [("NEXON", 512, 14), ("GAMES", 158, 51), ("PC GAMES", 104, 128), ("MapleStory", 81, 260),
         ("MapleStory M", 320, 260), ("MOBILE GAMES", 132, 591), ("Activate Game", 942, 675)] + BAR
PAGE = [("MapleStory", 112, 126), ("Subscribe", 257, 129), ("MapleStory", 100, 226), ("Maple Story", 200, 219),
        ("Classic World", 201, 233), ("MAPLAYer", 780, 260), ("ALL", 83, 381), ("UPDATE", 566, 509)] + BAR
DIALOG = PAGE[:5] + [("DOWNLOAD", 151, 292), ("Download", 533, 144), ("MapleStoryClassicWorldDownload", 465, 197),
                     ("C:INexon\\Library/maplestorycw", 389, 308), ("Change folder", 607, 308), ("Default", 716, 308),
                     ("Disk space Required: 2 GB / Disk space available: 28.27 GB", 457, 338), ("Cancel", 601, 550),
                     ("Download", 716, 549)] + BAR
LOADING = PAGE[:5] + [("37%", 166, 291), ("Downloaded I 357.71 MB / 1.08 GB 12.42 MB/s", 341, 281), ("Installed", 233, 299)] + BAR
READY = PAGE + [("PLAY", 151, 291)]
SCREENS = {"games": GAMES, "download": PAGE + [("DOWNLOAD", 151, 292)], "dialog": DIALOG, "loading": LOADING,
           "update": PAGE + [("UPDATE", 150, 291)],   # (a patch after maintenance: :5 and :9, 2026-12-10 00:40)
           "verifying": PAGE[:5] + [("Verifying", 160, 291)] + BAR,
           "play": READY,
           "playnow": PAGE + [("PLAY NOW", 151, 290)]}   # (a Nexon account that never played: :5, 2026-12-03 14:10)
checks = []


def nxt(name, pick=False):
    return ar._launcher_next(SCREENS[name], W, H, pick_classic=pick)


checks.append(("games page: the MapleStory tab at the bottom left", nxt("games"), ("the MapleStory tab", (199, 696))))
checks.append(("MapleStory's page, not installed: DOWNLOAD", nxt("download"), ("DOWNLOAD", (151, 292))))
checks.append(("  the same, Classic World not picked yet: Classic World", nxt("download", True), ("Classic World", (201, 233))))
checks.append(("the Download window: its Download button, not its title or the page's DOWNLOAD", nxt("dialog"),
               ("the Download window's Download", (716, 549))))
checks.append(("downloading: wait", nxt("loading"), ("wait", None)))
checks.append(("PLAY's page: nothing to click before PLAY (MAPLAYer isn't PLAY)", nxt("play"), None))
checks.append(("a new Nexon account's PLAY NOW: taken as DOWNLOAD", nxt("playnow"), ("DOWNLOAD", (151, 290))))
checks.append(("a patch's UPDATE where PLAY stands: taken as DOWNLOAD (not the news tile's UPDATE)", nxt("update"),
               ("DOWNLOAD", (150, 291))))
checks.append(("the patch verifying (no %): wait", nxt("verifying"), ("wait", None)))


# -- play() through the whole way, the launcher's page going as the clicks take it
class Clock:
    t = 1000.0

    def time(self):
        return self.t

    def sleep(self, s):
        self.t += s


clock, clicks, state = Clock(), [], {"page": "games", "polls": 0}
GOES = {(199, 696): {"games": "download"}, (201, 233): {}, (151, 292): {"download": "dialog"},
        (151, 290): {"playnow": "dialog"}, (716, 549): {"dialog": "loading"}, (151, 291): {"play": "started"}}


def words(img):
    if state["page"] == "loading":   # (the download: 5 looks, then PLAY)
        state["polls"] += 1
        if state["polls"] > 5:
            state["page"] = "play"
    return SCREENS.get(state["page"], [])


def click(x, y):
    clicks.append((x, y))
    state["page"] = GOES.get((x, y), {}).get(state["page"], state["page"])


NAMES = ("_launcher_windows", "_front", "_grab", "_words", "_nudge_if_blank", "_click", "_shot", "_google_words", "time")
saved = {n: getattr(ar, n) for n in NAMES}
saved_find, saved_activate = ar.gio.find_window, ar.gio.activate
saved_maint = None
try:
    import maintenance
    saved_maint = (maintenance.close,)
    maintenance.close = lambda log: False
    win = {"id": 1, "x": 0, "y": 0, "w": W, "h": H, "owner": "nexon_client.exe", "title": "Nexon Global Launcher"}
    ar._launcher_windows = lambda: [win]
    ar._front = lambda w: None
    ar._grab = lambda ws: (__import__("numpy").zeros((H, W, 3), "uint8"), 0, 0)
    ar._words = words
    ar._nudge_if_blank = lambda *a, **k: None
    ar._click = click
    ar._shot = lambda *a: None
    ar._google_words = lambda: None
    ar.time = clock
    ar.gio.find_window = lambda title: 99 if state["page"] == "started" else None
    ar.gio.activate = lambda hwnd: None   # (the game's window raised: no X display here)
    logs = []
    got = ar.play(logs.append)
    checks.append(("play(): tab, Classic World, DOWNLOAD, Download, the download waited for, PLAY, the game",
                   (got, list(clicks)), (99, [(199, 696), (201, 233), (151, 292), (716, 549), (151, 291)])))
    checks.append(("  each step logged", [m for m in logs if "account fix: " in m and "downloading" not in m][:5],
                   ["  account fix: the MapleStory tab", "  account fix: Classic World", "  account fix: DOWNLOAD",
                    "  account fix: the Download window's Download", "  account fix: PLAY"]))

    # a new Nexon account's launcher on MapleStory's page with PLAY NOW: Classic World, PLAY NOW, Download, PLAY
    clicks.clear()
    state.update(page="playnow", polls=0)
    got = ar.play(logs.append)
    checks.append(("PLAY NOW: Classic World, PLAY NOW, the Download window's Download, the download, PLAY",
                   (got, list(clicks)), (99, [(201, 233), (151, 290), (716, 549), (151, 291)])))

    # :5 at 14:13 (owner: "you are stalled"): the Download window slow to open (PLAY NOW clicked once, not again 5 s
    # later), DOWNLOAD still shown after its window's Download (not clicked a third time), and What's New in a window of
    # its own over the download (closed by its own Close, read alone: under the page in one picture)
    POP = {"id": 2, "x": 300, "y": 100, "w": 802, "h": 526, "owner": "nexon_client.exe", "title": "Nexon Global Launcher"}
    POPUP = [("What's New", 100, 20), ("ClassicWorld", 300, 200), ("Settings", 60, 500), ("Close", 740, 498)]
    slow = {"page": "playnow", "looks": 0, "popup": False}
    script = []

    def slow_words(img):
        if img == "popup":
            return POPUP if slow["popup"] else []
        slow["looks"] += 1
        if slow["page"] == "opening" and slow["looks"] > 12:   # (the Download window: about 12 looks after PLAY NOW)
            slow["page"] = "dialog"
        elif slow["page"] == "starting" and slow["looks"] > 6:   # (the download shows up 6 looks after Download)
            slow["page"], slow["popup"], slow["looks"] = "loading", True, 0
        elif slow["page"] == "loading" and slow["looks"] > 8:
            slow["page"] = "play"
        page = {"opening": "playnow", "starting": "download"}.get(slow["page"], slow["page"])
        return SCREENS.get(page, [])

    def slow_click(x, y):
        script.append((x, y))
        if (x, y) == (151, 290) and slow["page"] == "playnow":
            slow["page"], slow["looks"] = "opening", 0
        elif (x, y) == (716, 549) and slow["page"] == "dialog":
            slow["page"], slow["looks"] = "starting", 0
        elif (x, y) == (300 + 740, 100 + 498):
            slow["popup"] = False
        elif (x, y) == (151, 291) and slow["page"] == "play":
            slow["page"] = "started"

    ar._launcher_windows = lambda: [win, POP] if slow["popup"] else [win]
    ar._grab = lambda ws: ("popup" if ws == [POP] else "page", ws[0]["x"] if ws == [POP] else 0, ws[0]["y"] if ws == [POP] else 0)
    ar._words, ar._click = slow_words, slow_click
    ar.gio.find_window = lambda title: 99 if slow["page"] == "started" else None
    got = ar.play(logs.append)
    checks.append(("slow Download window, DOWNLOAD still up after it, What's New in its own window: each clicked once",
                   (got, script), (99, [(201, 233), (151, 290), (716, 549), (1040, 598), (151, 291)])))
    # :5 at 15:15: a What's New popup whose Close never takes (it was under the page's window): 46 clicks, no PLAY,
    # everything restarted. Now: the popup in front before each click, POPUP_TRIES at most, then PLAY on the page
    fronted, stuck = [], []
    ar._front = lambda w: fronted.append(w["id"])
    ar._launcher_windows = lambda: [win, POP]
    ar._grab = lambda ws: ("popup" if ws == [POP] else "page", ws[0]["x"] if ws == [POP] else 0, ws[0]["y"] if ws == [POP] else 0)
    ar._words = lambda img: POPUP if img == "popup" else READY
    ar._click = lambda x, y: stuck.append((x, y))
    ar.gio.find_window = lambda title: 99 if (151, 291) in stuck else None
    got = ar.play(logs.append)
    checks.append(("a popup that won't close: POPUP_TRIES clicks, each with the popup in front, then PLAY",
                   (got, stuck, fronted.count(2) >= ar.POPUP_TRIES),
                   (99, [(1040, 598)] * ar.POPUP_TRIES + [(151, 291)], True)))
    ar._front = lambda w: None
    ar._launcher_windows, ar._grab, ar._words, ar._click = (lambda: [win]), \
        (lambda ws: (__import__("numpy").zeros((H, W, 3), "uint8"), 0, 0)), words, click
    ar.gio.find_window = lambda title: 99 if state["page"] == "started" else None

    # an installed display's launcher, as every start before: straight to PLAY, nothing else clicked
    clicks.clear()
    state.update(page="play", polls=0)
    got = ar.play(logs.append)
    checks.append(("an installed display: PLAY only", (got, list(clicks)), (99, [(151, 291)])))

    # PLAY still sliding in when first read (owner, 2026-12-06: "why is it not pressing play sooner"; :9 at 21:06:03
    # clicked it dim at x 201, the click lost, PLAY again 45 s later): clicked once, where it settles
    looks = [0]

    def moving_words(img):
        looks[0] += 1
        return PAGE + [("PLAY", 201 if looks[0] <= 2 else 176 if looks[0] <= 3 else 151, 291)]

    GOES[(151, 291)]["moving"] = "started"
    clicks.clear()
    state.update(page="moving", polls=0)
    ar._words, moved_logs = moving_words, []
    got = ar.play(moved_logs.append)
    checks.append(("PLAY sliding in: clicked once, where it settles", (got, list(clicks)), (99, [(151, 291)])))
    checks.append(("  logged so", [m for m in moved_logs if "PLAY" in m], ["  account fix: PLAY (once it stopped moving)"]))
    ar._words = words
finally:
    for n, v in saved.items():
        setattr(ar, n, v)
    ar.gio.find_window, ar.gio.activate = saved_find, saved_activate
    if saved_maint:
        maintenance.close = saved_maint[0]

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(f"{'ok  ' if good else 'FAIL'} {name}" + ("" if good else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)
