"""The NPC trip's list scrolled to find an item (owner, 2026-12-04: "counterfeits constantly go to npc but not sell
anything ... either it doesn't know how to scroll down items to find what to sell or something else": Power Elixir sat
below 6 scrolls on the use tab, the list shows 6, and every trip stopped on it). Offline: a fake NPC list of rows the
mouse wheel turns, read as the OCR would (a name over its "1 Mesos" price).

    python tests/test_npc_trip_scroll.py      ends with FAILURES: n
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import npc_trip  # noqa: E402
import packet_shop  # noqa: E402
import shop_reader as sr  # noqa: E402
import store  # noqa: E402
import store_policy  # noqa: E402
import sync_client  # noqa: E402

checks = []
time.sleep = lambda s: None


class Shop:
    """Our items' list in the NPC's shop: its tabs' rows, 6 in view from `top`, the wheel one row a notch (or stuck)."""
    def __init__(self, tabs, stuck=False, spaced=None):
        self.tabs = {t: list(rows) for t, rows in tabs.items()}
        self.tab, self.tops, self.stuck, self.spaced = "use", {}, stuck, spaced or {}
        self.wheel = []
        self.mesos = [0, 1_000_000]
        self.reads = 0
        self.tab_clicks, self.paces = [], []

    @property
    def top(self):   # (each tab's list keeps where it was turned to)
        return self.tops.get(self.tab, 0)

    @top.setter
    def top(self, v):
        self.tops[self.tab] = v

    def words(self, hwnd, box):
        self.reads += 1
        rows = self.tabs[self.tab][self.top:self.top + 6]
        out = []
        for i, (name, _price) in enumerate(rows):
            shown = self.spaced.get(name, [name])[self.reads % len(self.spaced.get(name, [name]))]
            out += [(shown, 780, 330 + 40 * i), ("1 Mesos", 780, 350 + 40 * i)]
        return out

    def down(self, n=1):
        self.wheel.append(("down", n))
        if not self.stuck:
            self.top = min(self.top + n, max(0, len(self.tabs[self.tab]) - 6))

    def up(self, n=1):
        self.wheel.append(("up", n))
        self.top = max(0, self.top - n)

    def click(self, hwnd, x, y, double=False, **kw):
        tab = next((t for t, p in npc_trip.TABS.items() if p == (x, y)), None)
        self.paces.append((sr.HUMAN, sr.RUSH, sr.HUMAN_PACE[0]))
        if tab:
            self.tab_clicks.append(tab)
            self.tab = tab   # (a tab click: the game keeps where that tab's list was)
        elif double:
            self.picked = self.tabs[self.tab][self.top + (y - 330) // 40]

    def enter(self, key):
        if key == "enter":
            name, price = self.picked
            self.tabs[self.tab].remove(self.picked)
            self.top = min(self.top, max(0, len(self.tabs[self.tab]) - 6))
            self.mesos = [self.mesos[0] + 1, self.mesos[1] + price]


def setup(shop):
    npc_trip._words = shop.words
    sr.click = shop.click
    sr.press_key = shop.enter
    sr.gio.wheel_down = shop.down
    sr.gio.wheel_up = shop.up
    sr.gio.cursor_pos = lambda: (0, 0)
    sr.move_mouse = lambda x, y, **kw: None
    sr.client_rect = lambda hwnd: (0, 0, 1440, 900)
    sr.require_game_in_front = lambda: None
    npc_trip._wait_text = lambda *a, **k: True
    packet_shop.mesos_now = lambda: tuple(shop.mesos)
    npc_trip.to_store = npc_trip.open_shop = npc_trip.back_to_market = lambda hwnd, log=print: None
    npc_trip.MISSING.clear()


SCROLLS = [(f"Scroll {c}", 1) for c in "ABCDEFG"]   # (7 scrolls: the 8th row is the elixir)
logs = []
log = logs.append

# Power Elixir 8th on the use tab (6 in view): found 2 notches down, sold; the etc tab's ingots after it
shop = Shop({"use": SCROLLS + [("Power Elixir", 37500)], "etc": [("Silver Ingot", 10000)]})
setup(shop)
got = npc_trip.trip(None, [("use", "Power Elixir", 15, 2500), ("etc", "Silver Ingot", 25, 400)], log)
checks.append(("Power Elixir 8th: 2 notches down, sold; the ingots too", (got, shop.wheel, [n for n, _ in shop.tabs["use"]][-1:],
               shop.tabs["etc"]), (47500, [("down", 1), ("down", 1)], ["Scroll G"], [])))
checks.append(("... logged how far down it was", any("Power Elixir: 2 notches down the use list" in m for m in logs), True))

# in view already: no wheel
shop = Shop({"use": [("Power Elixir", 37500)] + SCROLLS})
setup(shop)
checks.append(("in view: no wheel", (npc_trip.trip(None, [("use", "Power Elixir", 15, 2500)], log), shop.wheel),
               (37500, [])))

# two items on one tab, the second above where the first left the list: back to the top first
shop = Shop({"use": [("Mana Elixir", 5000)] + SCROLLS + [("Power Elixir", 37500)]})
setup(shop)
got = npc_trip.trip(None, [("use", "Power Elixir", 15, 2500), ("use", "Mana Elixir", 10, 500)], log)
checks.append(("an item above the scrolled list: wheeled up to the top, then found", (got, shop.wheel),
               (42500, [("down", 1), ("down", 1), ("down", 1), ("up", 4)])))

# a tab is clicked once, and again only after another tab (owner, 2026-12-15); everything at a person's pace, put back after
shop = Shop({"use": [("Mana Elixir", 5000), ("Power Elixir", 37500)], "etc": [("Silver Ingot", 10000), ("Opal", 900)]})
setup(shop)
sr.HUMAN, sr.RUSH = False, False
got = npc_trip.trip(None, [("use", "Power Elixir", 15, 2500), ("use", "Mana Elixir", 10, 500), ("etc", "Silver Ingot", 25, 400),
                           ("etc", "Opal", 1, 900)], log)
checks.append(("two items a tab, two tabs: each tab clicked once", (got, shop.tab_clicks), (53400, ["use", "etc"])))
checks.append(("... every click at a person's pace, 1.2x slower, from a script that set none; as it was after it",
               (set(shop.paces), sr.HUMAN, sr.HUMAN_PACE[0]), ({(True, False, npc_trip.NPC_PACE)}, False, 1.0)))
shop = Shop({"use": [("Mana Elixir", 5000)]})
setup(shop)
npc_trip.trip(None, [("use", "Mana Elixir", 10, 500)], log)
checks.append(("the next trip: clicked again (another shop window)", shop.tab_clicks, ["use"]))

# not on the list at all: turned down to its end, left (6 h), the trip goes on with the ingots
shop = Shop({"use": SCROLLS + [("Mana Elixir", 5000)], "etc": [("Silver Ingot", 10000)]})
setup(shop)
logs.clear()
got = npc_trip.trip(None, [("use", "Power Elixir", 15, 2500), ("etc", "Silver Ingot", 25, 400)], log)
checks.append(("not on the list: turned to its end (2 notches move it, the 3rd doesn't), left; the ingots sold",
               (got, shop.wheel, npc_trip.missing("Power Elixir"), npc_trip.missing("Silver Ingot")),
               (10000, [("down", 1)] * 3, True, False)))
checks.append(("... logged as left, with the names read", any("Power Elixir isn't on the shop's use list, turned down 3 "
                                                              "notches" in m and "no trip for it for 6 h" in m for m in logs),
               True))
checks.append(("... and it isn't missing after 6 h", npc_trip.missing("Power Elixir", now=time.time() + 6 * 3600 + 1), False))

# a wheel that doesn't move the list: one notch, then left (not 30 notches)
shop = Shop({"use": SCROLLS + [("Power Elixir", 37500)]}, stuck=True)
setup(shop)
checks.append(("a list the wheel doesn't move: 1 notch, then left", (npc_trip.trip(None, [("use", "Power Elixir", 15, 2500)], log),
               shop.wheel), (0, [("down", 1)])))

# the OCR reading a name with its spaces one way, then another: not taken for a new row (the list's end found)
shop = Shop({"use": SCROLLS}, spaced={"Scroll G": ["Scroll G", "ScrollG"], "Scroll B": ["Scroll B", "Scr oll B"]})
setup(shop)
npc_trip.trip(None, [("use", "Power Elixir", 15, 2500)], log)
checks.append(("OCR spacing differences aren't new rows: the end seen after 2 notches", shop.wheel, [("down", 1)] * 2))

# the trip: an item left (missing) isn't counted; whatever the rest brings, a trip (OWNER_DECISIONS 254: no minimum)
trips = []
npc_trip.trip = lambda hwnd, items, log: trips.append(items) or 0
store.server_tab = lambda tab: {"use": [{"slot": 9, "name": "Power Elixir", "count": 15, "item_id": 2000005}],
                                "etc": [{"slot": 0, "name": "Silver Ingot", "count": 25, "item_id": 4011010}]}.get(tab, [])
sync_client.get = lambda cfg, path, timeout=0: {"items": []}
sync_client.load_config = lambda: {}
store_policy._buys = lambda: []
store.plan = lambda *a, **k: ([], [])
store.partner_held_ids = lambda: set()
store.npc_bound = lambda inv, listing=(): [("use", "Power Elixir", 15, 2500), ("etc", "Silver Ingot", 25, 400)]
npc_trip.MISSING.clear()
checks.append(("sell_held: both (47,500): the trip", (npc_trip.sell_held(None, log=lambda m: None) == 0, len(trips)), (True, 1)))
npc_trip.MISSING["Power Elixir"] = time.time() + 3600
trips.clear()
checks.append(("sell_held: the elixir left last trip: the ingots alone (10,000), still a trip (no minimum since 12-16)",
               (npc_trip.sell_held(None, log=lambda m: None), list(trips)), (0, [[("etc", "Silver Ingot", 25, 400)]])))
npc_trip.MISSING.clear()
trips.clear()
store.npc_bound = lambda inv, listing=(): [("etc", "Silver Ingot", 1, 400)]
checks.append(("sell_held: one unit worth 400 alone: a trip", (npc_trip.sell_held(None, log=lambda m: None), list(trips)),
               (0, [[("etc", "Silver Ingot", 1, 400)]])))
_fetched = []
sync_client.get = lambda cfg, path, timeout=0: _fetched.append(path) or {"items": []}
store.npc_bound = lambda inv, listing=(): []
trips.clear()
checks.append(("sell_held: nothing bought for an NPC: no trip, and no feed fetched (the buyer asks every minute)",
               (npc_trip.sell_held(None, log=lambda m: None), list(trips), _fetched), (0, [], [])))

bad = 0
for name, g, want in checks:
    ok = g == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {g!r}, want {want!r}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
