"""A shop the crawl read is closed by Esc and the client's leave, except after a buy in it (owner, 2026-12-09: "when it
finished buy the esc was pressed or something and a menu in the lower right popped up"): the buy's boxes take the
keyboard from the shop window, so Esc opened the game's menu; then LEAVE STORE's middle at once
(room_crawler.close_read_shop). Offline, no game input. Run: python tests/test_close_after_buy.py   ends with FAILURES: n"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_crawler as rc  # noqa: E402

checks = []
calls = []
rc.close_by_packet = lambda hwnd, t: calls.append("esc") or ESC_LEAVES[0]
rc.leave_shop = lambda hwnd, quick=False: calls.append(("leave_shop", rc.AFTER_BUY)) or SCREEN_CLOSES[0]
ESC_LEAVES, SCREEN_CLOSES = [True], [True]


def run(after_buy, via_packets=True, esc_leaves=True, screen_closes=True):
    calls.clear()
    rc.AFTER_BUY, ESC_LEAVES[0], SCREEN_CLOSES[0] = after_buy, esc_leaves, screen_closes
    return rc.close_read_shop(None, via_packets, 0.0), list(calls)


checks.append(("no buy, read from packets: Esc and the client's leave", run(False), (True, ["esc"])))
checks.append(("no buy, no leave after Esc: the screen way", run(False, esc_leaves=False),
               (False, ["esc", ("leave_shop", False)])))
checks.append(("no buy, read from the screen: the screen way, no Esc first", run(False, via_packets=False),
               (False, [("leave_shop", False)])))
checks.append(("after a buy: never Esc; leave_shop with the buy flag on (LEAVE STORE's middle first)", run(True),
               (False, [("leave_shop", True)])))
checks.append(("after a buy, still open: None (the crawl stops)", run(True, screen_closes=False),
               (None, [("leave_shop", True)])))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {bad}")
