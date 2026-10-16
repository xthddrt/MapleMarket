"""trade.py's seeing, on the owner's recordings of a trade (2026-10-12; tests/fixtures/trade: the windows cut out of the
recorded screens, pasted back where they were on a blank screen). Above all: the names. The partner must be told apart
pixel for pixel, the wrong name must never pass. No game needed. Prints each check and ends with "FAILURES: n"."""
import json
import os
import sys

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["MM_PICTURES"] = "windows"   # (these are Windows recordings: Windows' pictures, on any PC)
import trade  # noqa: E402

FIX = os.path.join(ROOT, "tests", "fixtures", "trade")
INDEX = json.load(open(os.path.join(FIX, "index.json"), encoding="utf-8"))
checks = []


def screen(name):
    f = np.full((768, 1366, 3), 40, np.uint8)
    for part in INDEX[name]:
        img = cv2.imread(os.path.join(FIX, part["file"]))
        f[part["y"]:part["y"] + img.shape[0], part["x"]:part["x"] + img.shape[1]] = img
    return f


def check(name, got, want):
    checks.append((name, got, want))


A = (516, 243)   # the recorded trade window's CANCEL
# the trade window: found where it is, and nowhere else
for n in ("recv_window", "recv_sure", "recv_success", "give_one_in", "give_qty", "give_nine_in", "give_sure", "give_success"):
    check(f"{n}: the trade window", trade.trade_window(screen(n)), A)
for n in ("recv_before", "recv_charinfo", "give_notice", "thrifty_tag"):
    check(f"{n}: no trade window", trade.trade_window(screen(n)), None)

# the names on the window (desk1 = Thrifty on the right; AMWF the partner on the left)
for n in ("recv_window", "give_one_in", "give_nine_in", "give_sure", "give_success"):
    f = screen(n)
    check(f"{n}: AMWF (left) and Thrifty (right)", trade.check_parties(f, A, "AMWF", "Thrifty"), (True, ""))
    check(f"{n}: never the other way round", trade.check_parties(f, A, "Thrifty", "AMWF")[0], False)
f = screen("recv_window")
left, right = trade.names_on_window(f, A)
bad = left.copy()
bad[0, 0], bad[1, 1] = not bad[0, 0], not bad[1, 1]
check("a name 2 pixels different isn't the partner", trade.same_text(bad, trade._known("trade", "AMWF")), False)
check("the partner's name, exactly", trade.same_text(left, trade._known("trade", "AMWF")), True)
check("a missing picture fails", trade.check_parties(f, A, "Nobody", "Thrifty")[0], False)

# mesos boxes: 0 both sides
for n in ("recv_window", "give_one_in", "give_nine_in"):
    f = screen(n)
    check(f"{n}: both mesos boxes 0", (trade.mesos_zero(f, A, "L"), trade.mesos_zero(f, A, "R")), (True, True))
f = screen("recv_window")
f2 = f.copy()
cv2.putText(f2, "5", (A[0] - 40, A[1] + 186), cv2.FONT_HERSHEY_PLAIN, 0.9, (0, 0, 0), 1)
check("a mesos box with more than 0 isn't 0", trade.mesos_zero(f2, A, "L"), False)

# the slots
check("receiving: AMWF's 9 items on the left, ours empty", (len(trade.filled(screen("recv_window"), A, "L")),
                                                             trade.filled(screen("recv_window"), A, "R")), (9, []))
# One item SEATED in slot 1 (give_one_in has it still on the cursor, the false positive 68921b6 fixed by parking the
# cursor; review T10, 2026-10-12): give_nine_in with slots 2-9 of ours taken from recv_window, where our side is empty
one_seated = screen("give_nine_in")
_empty = screen("recv_window")
for _k in range(1, 9):
    _x, _y = trade.slot_rect(A, "R", _k)
    one_seated[_y:_y + trade.SLOT_SIZE, _x:_x + trade.SLOT_SIZE] = _empty[_y:_y + trade.SLOT_SIZE, _x:_x + trade.SLOT_SIZE]
check("giving: our first item seated in slot 1, the rest empty", trade.filled(one_seated, A, "R"), [0])
check("receiving side empty in recv_window (the cells used above)", trade.filled(_empty, A, "R"), [])
check("giving: all 9 of ours in", len(trade.filled(screen("give_nine_in"), A, "R")), 9)
check("giving: the partner's side empty", trade.filled(screen("give_nine_in"), A, "L"), [])

# the boxes
for n, want in (("recv_sure", "sure"), ("give_sure", "sure"), ("recv_success", "success"), ("give_success", "success"),
                ("give_qty", "qty"), ("recv_window", None), ("give_notice", None)):
    check(f"{n}: box", trade.dialog(screen(n))[0], want)
kind, at = trade.dialog(screen("recv_sure"))
ok = (at[0] + trade.DIALOG_OK["sure"][0], at[1] + trade.DIALOG_OK["sure"][1])
check("the OK of \"Are you sure\" is where the owner clicked it (747, 414)", abs(ok[0] - 747) <= 14 and abs(ok[1] - 414) <= 6,
      True)
kind, at = trade.dialog(screen("recv_success"))
ok = (at[0] + trade.DIALOG_OK["success"][0], at[1] + trade.DIALOG_OK["success"][1])
check("the OK of \"Trade successful\" is where the owner clicked it (782, 420)", abs(ok[0] - 782) <= 14 and abs(ok[1] - 420) <= 6,
      True)
check("TRADE is where the owner clicked it (536-561, 227-239)", (A[0] + trade.TRADE_BTN[0], A[1] + trade.TRADE_BTN[1]),
      (545, 230))

# the notice: AMWF's request, accepted only for AMWF
f = screen("give_notice")
at = trade.notice(f)
check("the trade request notice", at, (856, 671))
check("its O where the owner clicked (870, 678)", abs(at[0] + trade.NOTICE_ACCEPT[0] - 866) <= 6 and
      abs(at[1] + trade.NOTICE_ACCEPT[1] - 678) <= 3, True)
check("a request from AMWF is AMWF's", trade.notice_name(f, at, "AMWF")[0], True)
check("a request from AMWF isn't Thrifty's", trade.notice_name(f, at, "Thrifty")[0], False)
check("no notice on the trade window's screen", trade.notice(screen("recv_window")), None)

# CHARACTER INFO: AMWF's, not anyone else's
f = screen("recv_charinfo")
import room_crawler as rc  # noqa: E402
ci = rc.character_info_at(f)
check("AMWF's CHARACTER INFO", ci, (528, 295))
check("its name is AMWF", trade.charinfo_name(f, ci, "AMWF")[0], True)
check("its name isn't Thrifty", trade.charinfo_name(f, ci, "Thrifty")[0], False)
check("REQUEST TRADE where the owner clicked (780, 433)", (ci[0] + trade.CI_REQUEST_TRADE[0], ci[1] + trade.CI_REQUEST_TRADE[1]),
      (782, 431))

# name tags: AMWF on the ledge, Thrifty at the right end
tag = trade.name_tag_at(screen("recv_before"), "AMWF")
check("AMWF's name tag", tag is not None and abs(tag[0] - 1200) <= 2 and abs(tag[1] - 557) <= 2, True)
check("the double-click on AMWF where the owner did it (1199, 514)",
      (tag[0] + trade.TAG_TO_BODY[0], tag[1] + trade.TAG_TO_BODY[1]) if tag else None, (1199, 514))
tag = trade.name_tag_at(screen("thrifty_tag"), "Thrifty")
check("Thrifty's name tag at the map's right end", tag is not None and abs(tag[0] - 1345) <= 3, True)
check("no Thrifty tag where only AMWF is", trade.name_tag_at(screen("recv_charinfo"), "Thrifty"), None)

# Another player over the partner takes the double-click (swap 13): the next point on their body is tried
clicks, infos = [], [False, True]
saved = (trade.sr.grab, trade.sr.click, trade.wait, trade.charinfo_name, trade.name_tag_at, rc.character_info_at,
         rc.close_character_info)
trade.sr.grab = lambda hwnd: None
rc.character_info_at = lambda f: None
trade.name_tag_at = lambda f, name: (1180, 557)
trade.sr.click = lambda hwnd, x, y, **kw: clicks.append(x)
trade.wait = lambda hwnd, fn, t: ((300, 300), None)
trade.charinfo_name = lambda f, ci, partner: (infos.pop(0), "picture differs")
rc.close_character_info = lambda hwnd: None
got = trade.open_partner_info(None, "AMWF", (0, 0), log=lambda *a: None)
check("someone else's CHARACTER INFO: the next point on the partner tried, then theirs taken", (got, list(clicks)),
      ((300, 300), [1179, 1195]))
infos[:] = [False, False, False]
clicks.clear()
try:
    trade.open_partner_info(None, "AMWF", (0, 0), log=lambda *a: None)
    raised = False
except trade.TradeError:
    raised = True
check("never the partner's: fails after every point", (raised, clicks), (True, [1179, 1195, 1163]))
(trade.sr.grab, trade.sr.click, trade.wait, trade.charinfo_name, trade.name_tag_at, rc.character_info_at,
 rc.close_character_info) = saved

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"| got {got} want {want}")
print("FAILURES:", bad)
