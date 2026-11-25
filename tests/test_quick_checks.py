"""The crawl's quick shop-window checks (room_crawler.wait_for_shop / leave_shop quick=True, sr.find_anchor local_only;
owner, 2026-11-23: "build all 4 and test it"). Offline: made-up screenshots with the shop window's buttons and a game
message box's OK button pasted in.

    python tests/test_quick_checks.py      ends with FAILURES: n
"""
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import room_crawler as rc  # noqa: E402
import shop_reader as sr  # noqa: E402

checks = []
rng = np.random.default_rng(1)
base = rng.integers(40, 200, (768, 1366, 3), dtype=np.uint8)   # (noise: no flat patch matches a template by chance)
A, B = (420, 310), (90, 560)


def with_window(at, ok=None):
    f = base.copy()
    th, tw = sr.TEMPLATE.shape[:2]
    f[at[1]:at[1] + th, at[0]:at[0] + tw] = sr.TEMPLATE
    if ok is not None:
        oh, ow = rc.OK_BUTTON.shape[:2]
        f[ok[1]:ok[1] + oh, ok[0]:ok[0] + ow] = rc.OK_BUTTON
    return f


closed, open_a, open_b = base.copy(), with_window(A), with_window(B)
popup = base.copy()
popup[380:380 + rc.OK_BUTTON.shape[0], 660:660 + rc.OK_BUTTON.shape[1]] = rc.OK_BUTTON

# find_anchor(local_only)
sr._LAST_ANCHOR[0] = A
checks.append(("find_anchor local_only: the window where it opens", sr.find_anchor(open_a, local_only=True), A))
checks.append(("... none there: None, without the whole screen", sr.find_anchor(closed, local_only=True), None))
checks.append(("... a window elsewhere: None locally, found by the whole-screen look",
               (sr.find_anchor(open_b, local_only=True), sr.find_anchor(open_b)), (None, B)))
sr._LAST_ANCHOR[0] = None
checks.append(("... no place known yet: the whole screen", sr.find_anchor(open_b, local_only=True), B))

# wait_for_shop with a scripted sequence of screenshots; counting whole-screen looks and message-box looks
calls = {"full": 0, "popup": 0}
_find, _popup, _grab, _blank = sr.find_anchor, rc.popup_ok_button, sr.grab, sr.is_blank


def counting_find(frame, local_only=False):
    # (a whole-screen look: no place known, or not local_only and nothing where it opens)
    if sr._LAST_ANCHOR[0] is None or (not local_only and _find(frame, True) is None):
        calls["full"] += 1
    return _find(frame, local_only)


def counting_popup(frame):
    calls["popup"] += 1
    return _popup(frame)


def script(frames):
    seq = list(frames)
    sr.grab = lambda hwnd: seq.pop(0) if len(seq) > 1 else seq[0]
    calls.update(full=0, popup=0)


sr.find_anchor, rc.popup_ok_button, sr.is_blank = counting_find, counting_popup, lambda f: False
try:
    sr._LAST_ANCHOR[0] = A
    script([closed, closed, closed, open_a])
    t = time.time()
    got = rc.wait_for_shop(None, open_=True, timeout=0.8, quick=True)
    checks.append(("wait_for_shop quick: opens where expected: found, no whole-screen or message-box look",
                   (got, calls["full"], calls["popup"], time.time() - t < 0.25), (A, 0, 0, True)))
    script([closed] * 3 + [open_b])
    got = rc.wait_for_shop(None, open_=True, timeout=0.8, quick=True)
    checks.append(("... opens somewhere else: found by the whole-screen look within QUICK_FULL_EVERY_S, the place "
                   "learned", (got, calls["full"] >= 1, sr._LAST_ANCHOR[0]), (B, True, B)))
    sr._LAST_ANCHOR[0] = A
    script([popup])
    t = time.time()
    got = rc.wait_for_shop(None, open_=True, timeout=0.8, quick=True)
    checks.append(("... a message box: 'popup', only looked for after POPUP_AFTER_S",
                   (got, rc.POPUP_AFTER_S <= time.time() - t < 0.6), ("popup", True)))
    script([closed])
    t = time.time()
    got = rc.wait_for_shop(None, open_=True, timeout=0.8, quick=True)
    checks.append(("... nothing opens: None after the timeout, the whole screen looked at now and then (each look "
                   "~170 ms itself on this PC)", (got, 1 <= calls["full"] <= 3), (None, True)))
    script([closed, closed, open_a])
    got = rc.wait_for_shop(None, open_=True, timeout=3.0)   # (each whole-screen check ~0.27 s on a busy PC)
    checks.append(("... not quick (every other caller): as before, the whole screen each check",
                   (got, calls["full"] >= 2, calls["popup"] >= 2), (A, True, True)))
    # closing
    sr._LAST_ANCHOR[0] = A
    script([open_a, open_a, closed])
    got = rc.wait_for_shop(None, open_=False, timeout=1.2, quick=True)
    checks.append(("wait_for_shop quick, closing: gone from where it was = closed, no whole-screen look",
                   (got, calls["full"]), (True, 0)))
    script([open_a, open_a, open_b])
    got = rc.wait_for_shop(None, open_=False, timeout=0.6, quick=True)
    checks.append(("... (made up) the window gone from its place but elsewhere: closed (as the whole-screen look "
                   "after QUICK_FULL_EVERY_S would not say; the window never moves by itself)", got, True))
    # leave_shop quick: Esc, then the window gone from its place
    keys = []
    _press = sr.press_key
    sr.press_key = lambda k: keys.append(k)
    sr._LAST_ANCHOR[0] = A
    script([open_a, open_a, closed])
    got = rc.leave_shop(None, quick=True)
    checks.append(("leave_shop quick: Esc, closed when gone from its place, no whole-screen look",
                   (got, keys, calls["full"]), (True, ["esc"], 0)))
    keys.clear()
    script([open_a, open_a, closed])
    got = rc.leave_shop(None)
    checks.append(("... not quick: as before (a whole-screen look says closed)", (got, keys, calls["full"] >= 1),
                   (True, ["esc"], True)))
    sr.press_key = _press
finally:
    sr.find_anchor, rc.popup_ok_button, sr.grab, sr.is_blank = _find, _popup, _grab, _blank

# in_visit_order: FM1's bottom row of 2026-11-23 13:54 (a booth at y 440, balloons at 475-493): one row, left to right
fm1 = [(43, 43), (488, 37), (612, 32), (230, 249), (373, 235), (518, 239), (374, 475), (826, 440), (987, 478),
       (517, 487), (645, 493), (1177, 489)]
checks.append(("in_visit_order: FM1's bottom row as one row, left to right (was 374, 826, 987, then 517, 645, 1177)",
               rc.in_visit_order(fm1),
               [(43, 43), (488, 37), (612, 32), (230, 249), (373, 235), (518, 239),
                (374, 475), (517, 487), (645, 493), (826, 440), (987, 478), (1177, 489)]))
checks.append(("... signs 60 px apart in height stay two rows", rc.in_visit_order([(500, 300), (100, 240), (900, 245)]),
               [(100, 240), (900, 245), (500, 300)]))
checks.append(("SERVER_ANSWER_S: the server's answer awaited 1.0 s past the window's own wait (99.8% of answers)",
               round(rc.SERVER_ANSWER_S - rc.SHOP_OPEN_WAIT_FAST_S, 2), 1.0))

# in_owner_order: by where each character stands (the server's place), not the click points
OFFV = (-591, 978)
pts = {(43, 43): 1, (488, 37): 2, (826, 440): 3, (374, 475): 4, (517, 487): 5, (230, 249): 6}
view_o = {1: {"x": 43 - 591, "y": 978 + 50}, 2: {"x": 470 - 591, "y": 978 + 50}, 3: {"x": 830 - 591, "y": 978 + 470},
          4: {"x": 374 - 591, "y": 978 + 470}, 5: {"x": 517 - 591, "y": 978 + 470}, 6: {"x": 230 - 591, "y": 978 + 250}}
checks.append(("in_owner_order: rows by the characters' height, each left to right by their x (the booth's sign at y 440 "
               "joins its platform's row)", rc.in_owner_order(list(pts), pts, view_o, OFFV),
               [(43, 43), (488, 37), (230, 249), (374, 475), (517, 487), (826, 440)]))
checks.append(("... a sign the list doesn't name: by its point + the view's offset",
               rc.in_owner_order([(900, 260), (230, 249)], {(230, 249): 6}, view_o, OFFV), [(230, 249), (900, 260)]))
checks.append(("... no offset known for an unnamed sign: unchanged", rc.in_owner_order([(900, 260), (230, 249)], {}, view_o, None),
               [(900, 260), (230, 249)]))

# the client's visits (C 0x181 action 2) in the recording: packet_shop.Feed.visit_since
import json, struct, tempfile  # noqa: E401,E402
import packet_shop as ps  # noqa: E402
feed = ps.Feed(tempfile.mkdtemp())
feed.numbers = ps.packet_numbers.for_build(0x6AFD0604)   # (these bodies carry 2026-11-18's numbers; by today's time they'd be read as 2026-11-24's)
t0 = time.time_ns()
visit = struct.pack("<HII", 0xCD20, 2, 11768).hex()
feed._take({"kind": "message", "direction": "client_to_server", "conn": 1, "time_ns": t0, "opcode": "0x181",
            "body_hex": visit})
feed._take({"kind": "message", "direction": "client_to_server", "conn": 1, "time_ns": t0 + 5, "opcode": "0x181",
            "body_hex": struct.pack("<HI", 0xCD20, 3).hex()})   # (a leave: not a visit)
feed.poll = lambda: None
checks.append(("Feed: the client's visit recorded (object id), a leave not; visit_since finds it, nothing after it",
               (feed.visits_seen, feed.visits, [o for _, o in feed.visit_since(t0 - 1, 0)], feed.visit_since(t0 + 1, 0)),
               (True, [(t0, 11768)], [11768], [])))
feed._take({"kind": "message", "direction": "client_to_server", "conn": 1, "time_ns": t0 + 10, "opcode": "0x181",
            "body_hex": struct.pack("<HI", 0xCD20, 3).hex()})
checks.append(("Feed.left_since: the client's leave after Esc confirms the close (packet-driven close)",
               (feed.left_since(t0 + 6, 0), feed.left_since(t0 + 11, 0)), ([t0 + 10], [])))
feed._take({"kind": "message", "direction": "server_to_client", "conn": 1, "time_ns": t0 + 20, "opcode": "0x578",
            "body_hex": struct.pack("<HIIII", 0x578, 3, 0, 0, 0)[:10].hex()})
checks.append(("Feed.closed_since: the server's close (the mini-room result, action 3) after the leave",
               (feed.closed_since(t0 + 11, 0), feed.closed_since(t0 + 21, 0)), ([t0 + 20], [])))
# other_spots: where else to click a sign whose click sent no visit
checks.append(("other_spots: a top-row strip: y 1 around its point and its sign, not where it was clicked",
               rc.other_spots((711, 8), (711, 8), None, (711, 8), 1366), [(711, 1), (736, 1), (686, 1)]))
_pinned, rc.PINNED = rc.PINNED, False
checks.append(("... never on the minimap's bar (top left, the minimap not pinned)",
               rc.other_spots((120, 5), (120, 5), None, (120, 5), 1366), []))
rc.PINNED = _pinned
checks.append(("... cut off at the left edge: other heights at x 1, not the one clicked",
               rc.other_spots((-78, 482), (-78, 482), (1, 465), (1, 465), 1366), [(1, 452), (1, 474), (1, 445)]))
checks.append(("... a sign below the top: its board and its coins, not the spot already clicked",
               rc.other_spots((400, 300), (400, 300), (440, 278), (440, 278), 1366), [(400, 300), (420, 290)]))

# sr.click(placed=True): pre-moved to the next shop's point while the last one opened (owner, 2026-11-23)
moves, sleeps, presses = [], [], []
saved = (sr.client_rect, sr.gio.cursor_pos, sr.move_mouse, sr.time.sleep, sr.press, sr.FAST, sr.random.random)
sr.random.random = lambda: 0.9   # (no pixel drift between the two presses: it would count as a move here)
cursor = [(110, 220)]
sr.client_rect = lambda hwnd: (10, 20, 1366, 768)
sr.gio.cursor_pos = lambda: cursor[0]
sr.move_mouse = lambda x, y, margin=3: moves.append((x, y)) or cursor.__setitem__(0, (x, y))
sr.time.sleep = lambda t: sleeps.append(t)
sr.press = lambda: presses.append(1)
sr.FAST = False
try:
    sr.click(None, 100, 200, double=True, jitter_x=0, placed=True)
    checks.append(("click placed, the cursor there already: no glide, a short pause, two presses",
                   (list(moves), max(sleeps[:1]) <= 0.015, len(presses)), ([], True, 2)))
    moves.clear(); sleeps.clear(); presses.clear(); cursor[0] = (500, 500)
    sr.click(None, 100, 200, double=True, jitter_x=0, placed=True)
    checks.append(("... not there (a retry jumped the queue): glided to that exact point, the usual pause",
                   (moves[:1], sleeps[0] >= 0.1), ([(110, 220)], True)))
finally:
    sr.client_rect, sr.gio.cursor_pos, sr.move_mouse, sr.time.sleep, sr.press, sr.FAST, sr.random.random = saved

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {got!r}, want {want!r}")
print("FAILURES:", bad)
