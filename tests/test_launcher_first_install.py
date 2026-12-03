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
           "play": READY}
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


# -- play() through the whole way, the launcher's page going as the clicks take it
class Clock:
    t = 1000.0

    def time(self):
        return self.t

    def sleep(self, s):
        self.t += s


clock, clicks, state = Clock(), [], {"page": "games", "polls": 0}
GOES = {(199, 696): {"games": "download"}, (201, 233): {}, (151, 292): {"download": "dialog"},
        (716, 549): {"dialog": "loading"}, (151, 291): {"play": "started"}}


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
saved_find = ar.gio.find_window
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
    logs = []
    got = ar.play(logs.append)
    checks.append(("play(): tab, Classic World, DOWNLOAD, Download, the download waited for, PLAY, the game",
                   (got, list(clicks)), (99, [(199, 696), (201, 233), (151, 292), (716, 549), (151, 291)])))
    checks.append(("  each step logged", [m for m in logs if "account fix: " in m and "downloading" not in m][:5],
                   ["  account fix: the MapleStory tab", "  account fix: Classic World", "  account fix: DOWNLOAD",
                    "  account fix: the Download window's Download", "  account fix: PLAY"]))

    # an installed display's launcher, as every start before: straight to PLAY, nothing else clicked
    clicks.clear()
    state.update(page="play", polls=0)
    got = ar.play(logs.append)
    checks.append(("an installed display: PLAY only", (got, list(clicks)), (99, [(151, 291)])))
finally:
    for n, v in saved.items():
        setattr(ar, n, v)
    ar.gio.find_window = saved_find
    if saved_maint:
        maintenance.close = saved_maint[0]

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(f"{'ok  ' if good else 'FAIL'} {name}" + ("" if good else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)
