"""A buy's last steps faster (owner, 2026-12-14: "can we not just press enter enter and get it immdediately from that step",
"Yes, all three"; OWNER_DECISIONS 218): no look before the double-click on the row just checked, each box's first key
RUSH_SETTLE_S after it's drawn (was RUSH_LOOK_S), and a stack's number typed over the highlighted 1 the box opens with, no
Backspace, read back from the box's field before the Enter; not the number: cleared and typed again as before, and another
number read twice is never bought. Offline: the real quantity box's picture (tests/fixtures/qty_box), the game faked,
the clock too.

    python tests/test_shop_buy_speed.py      ends with FAILURES: n
"""
import base64
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import buyer  # noqa: E402
import room_crawler as rc  # noqa: E402
import shop_reader as sr  # noqa: E402

checks = []
clock = [1000.0]
time.sleep = lambda s: clock.__setitem__(0, clock[0] + max(0.0, s))
time.time = lambda: clock[0]

# ---------- the field's number, read from the real box ----------
OPENS = cv2.imread(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "qty_box", "opens_at_1.png"))
OK = (172, 90)   # (its OK button's middle in the picture)
TOP, LEFT = OK[1] - 52, OK[0] - 165   # the field's first text row, the first digit's cell
DIGIT = {}
for d in "0123456789":
    for key, text in sr.FONT.items():
        if text == d and not key.startswith("__"):
            w = int(key.split(":")[0])
            bits = np.unpackbits(np.frombuffer(base64.b64decode(key.split(":")[1]), np.uint8))
            if len(bits) == -(-17 * w // 8) * 8:   # (the price line's 17 rows)
                DIGIT[d] = bits[:17 * w].reshape(17, w).astype(bool)


def field(text, caret=False):
    """The real box with text typed in its field: the list font's digits, and the text cursor after them."""
    f = OPENS.copy()
    f[OK[1] - 52:OK[1] - 38, OK[0] - 166:OK[0] + 55] = 255
    x = LEFT + 1
    for ch in text:
        g = DIGIT[ch]
        f[TOP:TOP + 15, x:x + g.shape[1]][g[:15]] = 0
        x += g.shape[1] + 1
    if caret:
        f[TOP + 1:TOP + 13, x] = 0
    return f


real_1 = OPENS.copy()   # the real box's own 1 as it shows unhighlighted: its navy white, its white black
sel = real_1[OK[1] - 52:OK[1] - 38, OK[0] - 166:OK[0] - 150]
navy = (sel == (127, 0, 0)).all(axis=2)
cols = np.flatnonzero(navy.any(axis=0))
part = sel[:, cols[0]:cols[-1] + 1]
glyph = ~navy[:, cols[0]:cols[-1] + 1] & navy.any(axis=1)[:, None]
part[:] = 255
part[glyph] = 0
checks.append(("the box's OK button found in the picture", rc.popup_ok_button(OPENS), OK))
checks.append(("the box as it opens, its 1 highlighted: no number typed yet", buyer._typed_number(OPENS, OK).isdigit(), False))
for text in ("1", "2", "7", "12", "21", "91", "100", "2345", "6890"):
    checks.append((f"typed {text}: read, with the text cursor and without",
                   [buyer._typed_number(field(text, c), OK) for c in (False, True)], [text, text]))
checks.append(("the real box's own 1, unhighlighted: read as 1 (the same font, the same place)", buyer._typed_number(real_1, OK), "1"))
checks.append(("an empty field", buyer._typed_number(field(""), OK), ""))
checks.append(("a picture too small for the field: not a number", buyer._typed_number(OPENS[:30], OK), "?"))


# ---------- the buy itself, on a faked game ----------
class Game:
    """A shop's buy: the double-click opens the quantity box (two_boxes) or the confirmation; keys go to the box.
    replaces: typing replaces the highlighted 1 (else it's added after it, or stuck at wrong)."""

    def __init__(self, replaces=True, wrong=None):
        self.box, self.text, self.high, self.sold = None, "1", True, False
        self.replaces, self.wrong, self.keys, self.shown, self.cancelled = replaces, wrong, [], None, 0

    def click(self, hwnd, x, y, **k):
        self.click_args, self.box, self.shown = k, "qty", clock[0]

    def key(self, k):
        self.keys.append((k, round(clock[0] - self.shown, 3)))
        if self.box == "qty" and k == "backspace":
            self.text, self.high = "" if self.high else self.text[:-1], False
        elif self.box == "qty" and k.isdigit():
            self.text = k if self.high and self.replaces else self.text + k
            self.high = False
        elif k == "enter" and self.box:
            self.box, self.sold = ("total", False) if self.box == "qty" else (None, True)
            self.shown = clock[0] + 0.13   # (it shows once the key is up, as the buys' notes have it)
        clock[0] += 0.13

    def grab(self, hwnd):
        clock[0] += 0.01
        if self.box == "qty":
            return OPENS if self.high else field(self.wrong or self.text, True)
        return np.full((110, 248, 3), 60 if self.box else 0, np.uint8)


def buy(game, bundles, stock=None, **expect):
    saved = [(m, n, getattr(m, n)) for m, n in ((sr, "grab"), (sr, "click"), (sr, "row_images"), (sr, "row_is_sold"),
             (sr, "find_anchor"), (sr, "read_quantity"), (rc, "popup_ok_button"), (buyer, "_rush_key"), (buyer, "_cancel"),
             (buyer, "_server_bought"), (buyer, "_alone"), (buyer, "_stopped"))]
    sr.grab, sr.click = game.grab, game.click
    sr.row_images, sr.find_anchor = lambda f, a: ["row"] * 6, lambda f: (0, 0)
    sr.row_is_sold, sr.read_quantity = lambda r: game.sold, lambda r: None
    rc.popup_ok_button = lambda f: OK if game.box else None
    buyer._rush_key, buyer._server_bought = game.key, lambda *a, **k: False
    buyer._cancel = lambda hwnd: (setattr(game, "box", None), setattr(game, "cancelled", game.cancelled + 1))
    buyer._alone, buyer._stopped = lambda: False, lambda: None
    frames = []
    try:
        out = buyer._buy_row_rush(None, (0, 0), 2, bundles, 1000, 0, expect=dict(item_id=1, **expect), listed=True, frames=frames,
                                  stock=stock)
    finally:
        for m, n, v in saved:
            setattr(m, n, v)
        sr.BUYER_PACE[0] = 1.0
    return out, [k for k, _ in game.keys], frames


waits = []
for _ in range(120):
    g = Game()
    out, keys, _f = buy(g, 1)
    waits += [t for _, t in g.keys]
checks.append(("one for sale: Enter, Enter, nothing typed", (out, keys), ("bought", ["enter", "enter"])))
waits.sort()
checks.append(("each box's Enter never sooner than 0.1 s after it shows (286), 0.1-0.17 s typically (was ~0.3)",
               (waits[0] >= 0.0999, 0.1 <= waits[len(waits) // 2] <= 0.17), (True, True)))
settles = sorted(round(sr.quick_wait(*buyer.RUSH_SETTLE_S), 4) for _ in range(4000))
checks.append(("... and they vary as a person's do: never under 0.04 s, 1 in 20 over 0.08, some over 0.1, no value bunched",
               (settles[0] >= 0.04, settles[-200] > 0.08, settles[-1] > 0.1, max(settles.count(x) for x in set(settles)) < 60),
               (True, True, True, True)))
# (the settle over at once: the floor holds all the same)
keep, sr.quick_wait = sr.quick_wait, lambda least, typical: 0.0
soon = []
for _ in range(60):
    g = Game()
    buy(g, 1)
    soon += [t for _, t in g.keys]
sr.quick_wait = keep
checks.append(("... the floor is its own: 0.1 s with no settle at all, and not always the same moment",
               (min(soon) >= 0.0999, len({round(x, 3) for x in soon}) > 10), (True, True)))
if sys.platform.startswith("linux"):
    from game_io import linux as glin  # noqa: E402
    gaps = sorted(glin.wheel_gap() for _ in range(5000))
    checks.append(("the wheel's notches in a burst: 0.05-0.115 s apart, ~0.07 typically, a little more spread than 0.05-0.09",
                   (gaps[0] >= 0.05, gaps[-1] <= 0.115, 0.069 <= gaps[2500] <= 0.075, gaps[4750] > 0.09), (True,) * 4))
checks.append(("the double-click on the row just checked: no look first", g.click_args.get("looked"), True))
g = Game()
out, keys, _f = buy(g, 2)
checks.append(("2 for sale: 2, Enter, Enter, no Backspace", (out, keys), ("bought", ["2", "enter", "enter"])))
g = Game()
out, keys, _f = buy(g, 13, bundle_size=7)
checks.append(("13 lots of 7: 91 typed", (out, keys), ("bought", ["9", "1", "enter", "enter"])))
g = Game(replaces=False)
out, keys, frames = buy(g, 2)
checks.append(("typing that doesn't replace the 1 (12): cleared, typed again, then bought, the picture kept",
               (out, keys, [n for n, _ in frames if n == "typed_not_read"]),
               ("bought", ["2"] + ["backspace"] * 4 + ["2", "enter", "enter"], ["typed_not_read"])))
g = Game(wrong="12")
out, keys, _f = buy(g, 2)
checks.append(("another number both times: no Enter, the box cancelled",
               (out, "enter" in keys, g.cancelled), ("message: the quantity box reads 12, not 2: cancelled", False, 1)))

# ---------- fewer left than the order asks for (order 6018, 2026-12-17: 14 wanted, one sold before the 14 was typed; owner:
# "I want to make sure we buy whatever there is") ----------
class Left(buyer.Stock):
    """The server's list as it stands at each asking: as the number is typed, then once it's entered."""

    def __init__(self, *answers):
        super().__init__({})
        self.answers = list(answers)

    def left(self):
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


def short(bundles, *answers, **expect):
    g, st = Game(), Left(*answers)
    out, keys, _f = buy(g, bundles, stock=st, **expect)
    return out, "".join(k if len(k) == 1 else "." for k in keys), st.asked, g.cancelled


checks += [
    ("14 wanted, 14 left: 14 typed", short(14, 14), ("bought", "14..", 14, 0)),
    ("14 wanted, 13 left as it's typed: 13 bought", short(14, 13), ("bought", "13..", 13, 0)),
    ("... 1 left: 1 bought", short(14, 1), ("bought", "1..", 1, 0)),
    ("... none left: the box cancelled, nothing typed, not tried again", short(14, 0), ("sold before the click", "", None, 1)),
    ("13 lots of 7, 80 left: 11 whole lots, 77 typed", short(13, 80, bundle_size=7), ("bought", "77..", 77, 0)),
    ("lots of 7, 6 left: no whole one, sold", short(2, 6, bundle_size=7), ("sold before the click", "", None, 1)),
    ("more left than wanted: what was wanted", short(14, 40), ("bought", "14..", 14, 0)),
    ("the server's list not known: as before", short(14, None), ("bought", "14..", 14, 0)),
    ("one sold after the 14 was typed: the refusal closed at once, unread", short(14, 14, 13),
     ("message: only 13 left of the 14 asked for", "14.", 14, 1)),
    ("... and that failure is worth the second try", rc.retry_worth("message: only 13 left of the 14 asked for"), True),
]
# the buy's record: what was asked for, not what the order wanted
logged = []
keep = {n: getattr(buyer, n) for n in ("buy_row_rush", "_log", "miss_shot", "settings", "_stopped", "feed", "stock_held",
                                       "_new_trace", "held_recent", "mesos_from_server", "own_store", "_bought")}
buyer._log, buyer.miss_shot, buyer.settings = lambda p, r: logged.append(r), lambda *a, **k: None, lambda: (True, False)
buyer._stopped, buyer.feed, buyer.stock_held = lambda: None, lambda: {}, lambda i: 0
buyer._new_trace, buyer.held_recent, buyer.mesos_from_server = lambda *a, **k: None, lambda i: 0, lambda: True
buyer.own_store, buyer._bought = lambda s: False, []
order = {"id": 6018, "item_id": 4001007, "item_name": "Ancient Scroll", "price": 19999, "bundle_size": 1, "units": 14, "slot": 3,
         "seller": "someone", "fair": 79999.0, "expected_profit": 806400.0}


def rush(asked):
    def f(hwnd, anchor, row, bundles, price, left, stock=None, **k):
        if stock is not None:
            stock.asked = asked
        return "bought"
    return f


try:
    grab, sr.grab = sr.grab, lambda hwnd: None
    for asked, listed in ((13, True), (14, True), (13, False)):
        buyer.buy_row_rush = rush(asked)
        buyer.buy_order_now(None, (0, 0), order, 2, 14, 1, listed=listed)
finally:
    sr.grab = grab
    for n, v in keep.items():
        setattr(buyer, n, v)
checks.append(("13 of 14 bought: 13 in the record, its cost and profit; all 14, or no server list: as before",
               [(r["units"], r["cost"], r["expected_profit"]) for r in logged],
               [(13, 259987, 748800), (14, 279986, 806400), (14, 279986, 806400)]))

# ---------- the double-click's own input ----------
pos, events = [[100, 100]], []
gio = sr.gio
gio.cursor_pos = lambda: tuple(pos[0])
gio.set_cursor_pos = lambda x, y: (pos.__setitem__(0, [x, y]), events.append(("move", clock[0])))
gio.mouse_down = lambda: events.append(("press", clock[0]))
gio.mouse_up = lambda: events.append(("release", clock[0]))
sr.require_game_in_front = lambda *a: None
sr.client_rect = lambda hwnd: (0, 0, 1366, 768)
sr.RUSH, sr.FAST = True, False
for looked, want in ((False, True), (True, False)):
    pos[0], events[:] = [100, 100], []
    t = clock[0]
    sr.click(None, 600, 300, double=True, looked=looked)
    first = next(x for e, x in events if e == "move") - t
    checks.append((f"a trip's double-click, looked={looked}: " + ("the look first" if want else "the hand moves at once"),
                   first >= sr.RUSH_LOOK_S[0], want))
    last = max(x for e, x in events if e == "move" and x <= next(y for k, y in events if k == "press"))
    checks.append(("... and still rests 0.1 s on the row before the press",
                   next(x for e, x in events if e == "press") - last >= 0.0999, True))

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
