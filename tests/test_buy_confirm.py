"""buyer._confirm_bought: a buy seen (the row grey, or the stack down) counts only if our mesos changed (owner,
2026-10-14: orders 329 and 333 were logged bought by both money accounts racing for them; only AMWF paid). Made-up
frames; nothing in the game. Prints each case and ends with "FAILURES: n"."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
import buyer
import room_crawler as rc
import shop_reader as sr

A = (300, 200)
blank = np.full((768, 1366, 3), 200, np.uint8)
paid = blank.copy()
paid[A[1] + 75:A[1] + 86, A[0]:A[0] + 60] = 20   # (the coin box's digits redrawn: the mesos went down)
screens, boxes, cancels = [], [], []
sr.find_anchor = lambda f: A
rc.popup_ok_button = lambda f: boxes.pop(0) if boxes else None
buyer._box_text = lambda f, ok: "This item is not available."
buyer._cancel = lambda hwnd: cancels.append(1)
buyer.MESOS_CONFIRM_S = 0.6
buyer.note = lambda msg: None


def run(after_frames, popups=()):
    screens[:] = list(after_frames)
    boxes[:] = list(popups)
    sr.grab = lambda hwnd: screens.pop(0) if len(screens) > 1 else screens[0]
    return buyer._confirm_bought(None, A, buyer._coin_box(blank, A))


checks = []
checks.append(("our mesos changed after the buy: bought", run([paid]), "bought"))
checks.append(("...a moment later (two looks unchanged first): bought", run([blank, blank, paid]), "bought"))
got = run([blank])
checks.append(("unchanged: not bought, another buyer got it (sold before the click)",
               got.startswith("sold before the click: the row went grey but our mesos didn't change"), True))
cancels.clear()
got = run([blank], popups=[(1, 1)])
checks.append(("a message box first: read, closed, and in the outcome", ("the game said: This item is not available."
                                                                          in got, len(cancels)), (True, 1)))
checks.append(("no picture from before (not checked): bought as before",
               buyer._confirm_bought(None, A, None), "bought"))

# 2026-12-14 05:39, 11 Snowball orders in omny's shop: the shop closed under Brahma's 4th double-click and Illusionists'
# 1st (no box); what showed at the shop window's place was read as our mesos spent, and both were logged bought. The
# game's own messages had 3 buy requests of Brahma's, each with its Snowball and its mesos, and none of Illusionists'.
import packet_shop  # noqa: E402
gone = blank.copy()
gone[A[1] + 70:A[1] + 90, A[0] - 10:A[0] + 90] = 90   # (the game world where the shop window was)
anchors = []
sr.find_anchor = lambda f: anchors.pop(0) if anchors else None
screens[:] = [gone]
sr.grab = lambda hwnd: screens[0]
checks.append(("the shop window gone (no recording): what shows at its place isn't our mesos: not bought",
               buyer._confirm_bought(None, A, buyer._coin_box(blank, A)).startswith("sold before the click"), True))
sr.find_anchor = lambda f: A


class Feed:   # (the recording as packet_shop follows it: our client's buy requests, our mesos as the server told them)
    def __init__(self, client_seen, buys=(), mesos=()):
        self.client_seen, self.buys, self.mesos_log = client_seen, list(buys), list(mesos)

    def fresh(self):
        return True

    def poll(self):
        pass


saved_feed, saved_sb, saved_wait = packet_shop.FEED, buyer._server_bought, packet_shop.MESOS_ANSWER_S
packet_shop.MESOS_ANSWER_S = 0.0
t0 = 1_000_000.0
ns = lambda s: (t0 + s) * 1e9
R = packet_shop.buy_result_since
cases = [
    ("no request since the click (Illusionists' Snowball, 5036)", Feed(True, [], [(ns(-9), 45_885_951)]), False),
    ("a request, then our mesos down by its price (2,695 real buys)",
     Feed(True, [(ns(1), 3, 1, 23999)], [(ns(-9), 136_158_726), (ns(1.04), 136_134_727)]), True),
    ("... a store sale told first, then the buy's drop", Feed(True, [(ns(1), 3, 1, 23999)],
                                                              [(ns(-9), 100_000), (ns(1.02), 150_000), (ns(1.04), 126_001)]), True),
    ("a request the game refused: no mesos taken (order 4528, Brahma: the boxes came, no sale)",
     Feed(True, [(ns(1), 0, 1, 80000)], [(ns(-9), 5_000_000)]), False),
    ("a request before the try (an earlier buy's): not this try's", Feed(True, [(ns(-3), 2, 1, 23999)],
                                                                         [(ns(-9), 100_000), (ns(-2.9), 76_001)]), False),
    ("a request and our mesos never told: not known", Feed(True, [(ns(1), 0, 1, 80000)], []), None),
    ("the client's side not recorded: not known", Feed(False, [], [(ns(-9), 1)]), None),
]
for name, feed, want in cases:
    packet_shop.FEED = feed
    checks.append(("buy_result_since: " + name, R(t0), want))
buyer._server_bought = lambda since, expect, wait_s=0.0: False
packet_shop.FEED = Feed(True, [], [(ns(-9), 45_885_951)])
screens[:] = [paid]
got = buyer._confirm_bought(None, A, buyer._coin_box(blank, A), t0, {"item_id": 2070008})
checks.append(("no buy in the game's messages: not bought, even with the coin box changed (Illusionists' Snowball)",
               got.startswith("sold before the click: the game's messages have no buy of ours"), True))
packet_shop.FEED = Feed(True, [(ns(1), 0, 1, 23999)], [(ns(-9), 100_000), (ns(1.04), 76_001)])
screens[:] = [blank]
checks.append(("a request and our mesos down: bought, whatever the screen (no item message: 327 of the real buys)",
               buyer._confirm_bought(None, A, buyer._coin_box(blank, A), t0, {"item_id": 2070008}), "bought"))
buyer._server_bought = lambda since, expect, wait_s=0.0: True
checks.append(("the game's messages have our buy and the item: bought, whatever the screen",
               buyer._confirm_bought(None, A, buyer._coin_box(blank, A), t0, {"item_id": 2070008}), "bought"))
packet_shop.FEED, buyer._server_bought = None, saved_sb
screens[:] = [paid]
checks.append(("no recording: the screen as before (the window there, the coin box changed: bought)",
               buyer._confirm_bought(None, A, buyer._coin_box(blank, A), t0, {"item_id": 2070008}), "bought"))
packet_shop.FEED, packet_shop.MESOS_ANSWER_S = saved_feed, saved_wait

# desk1's two real buys that the first rule (a mean difference) missed, 2026-10-14 08:44: the coin box before and after
import cv2  # noqa: E402
fx = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "coin_box")
for tag in ("96809_86810", "86810_66811"):
    b0 = cv2.imread(os.path.join(fx, f"{tag}_before.png")).astype(np.int16)
    b1 = cv2.imread(os.path.join(fx, f"{tag}_after.png")).astype(np.int16)
    checks.append((f"a real buy's coin box ({tag.replace('_', ' -> ')}) counts as changed; the same box twice doesn't",
                   (buyer._box_changed(b0, b1), buyer._box_changed(b0, b0.copy())), (True, False)))

# Brahma's buy that changed only 5 of the coin box's pixels (an 8 to a 3: 308,116 -> 303,116, 2026-10-17 22:59): logged
# "sold before the click" and the unit left out of the ledger. Few pixels changed: the mesos read on both sides decide
b0 = cv2.imread(os.path.join(fx, "308116_303116_before.png")).astype(np.int16)
b1 = cv2.imread(os.path.join(fx, "308116_303116_after.png")).astype(np.int16)
checks.append(("an 8 to a 3 (5 pixels): not enough for the pixel rule alone", buyer._box_changed(b0, b1), False))
checks.append(("... the mesos read on both sides went down (308,116 -> 303,116): spent",
               (buyer._box_mesos(b0), buyer._box_mesos(b1)), (308116, 303116)))
frame = np.zeros((768, 1366, 3), np.uint8)
frame[A[1] + 73:A[1] + 88, A[0] - 4:A[0] + 80] = b1.astype(np.uint8)
checks.append(("... buyer._digits_down on the screen after the buy: True", buyer._digits_down(frame, A, b0), True))
checks.append(("... the same box twice: False (nothing changed)",
               buyer._digits_down(frame, A, b1.copy()), False))
frame[A[1] + 73:A[1] + 88, A[0] - 4:A[0] + 80] = b0.astype(np.uint8)
checks.append(("... a few pixels changed but the mesos went UP (303,116 -> 308,116): not a spend",
               buyer._digits_down(frame, A, b1), False))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
