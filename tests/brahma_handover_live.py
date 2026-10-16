"""Live: Brahma (the Mac's character) takes over another money account's store spot (owner, 2026-10-16: "HANDOVER GO";
the 3-account system made live: AMWF closes, Brahma opens on AMWF's exact spot, AMWF becomes a buyer with its till).

  1. to the spot (store.go_to_spot: its channel, room, floor, minimap x) and check we stand under the old shop's owner
     (its name tag right above ours, by the recorded name-tag pictures);
  2. the store's location recorded (its price factor); a note "close <old> now" straight to the old shop's PC, then its
     answer waited for (or the old store's owner gone from the spot);
  3. our store opened right here (tests/store_open_live.py with store_here_only.txt: the permit, the name, each listing
     read back, OPEN STORE; a few tries seconds apart while the old store is still going). Refused here: the usual
     search for a free spot (store_open_live without store_here_only), and an alert.
  4. the result noted to the old shop's PC and desk1.
Stops before anything if we can't get under the old store.

    python tests/brahma_handover_live.py <old_account> <its_pc> <channel> <room> <dot_x> <dot_y>
    e.g.  python tests/brahma_handover_live.py AMWF desk2 14 7 65.5 44.5
"""
import os
import runpy
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import channel
import pc_share
import shop_reader as sr
import store
import trade

old, old_pc, ch, room, dx, dy = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), float(sys.argv[5]), float(sys.argv[6])
ME = "Brahma"
log = lambda m: print(m, flush=True)
T0 = time.time()


def note(to, text):
    try:
        pc_share._post("/api/notes", {"sender": "mac", "recipient": to, "text": text})
    except Exception as e:   # noqa: BLE001
        log(f"  (note to {to} not sent: {e})")


hwnd = sr.find_game_window()
sr.GAME_HWND = hwnd
sr.bring_to_front(hwnd)
time.sleep(0.5)
here_ch = channel.STATE.get("channel") or channel.current_channel(hwnd, log)
log(f"from channel {here_ch} to channel {ch} room {room}, minimap ({dx}, {dy})")
ok, here_ch = store.go_to_spot(hwnd, {"channel": ch, "room": room, "dot": [dx, dy]}, here_ch, log)
if not ok:
    note("desk1", f"[handover] Brahma couldn't get to {old}'s spot (channel {ch} room {room} x {dx}): NOT closing {old}")
    raise SystemExit(f"couldn't get to the spot: {old} is NOT asked to close")
time.sleep(0.6)
f = sr.grab(hwnd)
theirs, mine = trade.name_tag_at(f, old), trade.name_tag_at(f, ME)
log(f"at the spot after {time.time() - T0:.0f} s: {old}'s name tag {theirs}, ours {mine}")
sign_text = ""
if mine is not None:   # (standing exactly on the old owner, our name tag is drawn over theirs: the sign above us then)
    sx, sy = mine[0] + store.SIGN_FROM_TAG[0], mine[1] + store.SIGN_FROM_TAG[1]
    sign_text = sr.ocr_text(f[max(0, sy - 60):sy - 20, max(0, sx - 40):sx + 120]).strip()
    log(f"  the sign above us reads {sign_text!r}")
OUR_NAMES = ("NX and Scrolls", "Scrolls", "NX")   # (store.store_name's choices: what our stores are called)
under = mine is not None and ((theirs is not None and abs(theirs[0] - mine[0]) <= 20)
                              or (theirs is None and sign_text in OUR_NAMES))
if not under:
    p = sr.capture_path("failed", what="handover_not_under")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    import cv2
    cv2.imwrite(p, f)
    note("desk1", f"[handover] Brahma at channel {ch} room {room} but not under {old} (tags {theirs} / {mine}): NOT closing {old}")
    raise SystemExit(f"not under {old}'s store (name tags {theirs} / ours {mine}); screen {p}")
store.set_store_location(ch, room, f"handover from {old}", log)
# the stock read NOW, before the old store closes (owner: "no inventory re-scan": the store opens as soon as it can)
import json
t1 = time.time()
pre = {tab: store.read_tab(hwnd, tab) for tab in store.STOCK_TABS}
store.close_inventory(hwnd)
with open(os.path.join(sr.ROOT, "logs", "store_preread.json"), "w", encoding="utf-8") as fh:
    json.dump({"at": time.time(), "inventory": pre}, fh)
log(f"stock read before the cue: {sum(len(v) for v in pre.values())} items ({time.time() - t1:.0f} s)")

# 2. the old store closed
since = max((n["id"] for n in pc_share.all_notes("mac")), default=0)
note(old_pc, f"close {old} now (Brahma stands under {old}'s store: channel {ch} room {room} x {dx}); reply '{old} closed'")
log(f"'close {old} now' sent to {old_pc} at {time.time() - T0:.0f} s")
closed = False
end = time.time() + 120
while time.time() < end and not closed:
    for n in pc_share.wait_notes("mac", since, every=2.0, timeout=3):
        since = max(since, n["id"])
        if n["sender"] == old_pc and "closed" in n["text"].lower():
            closed = True
            log(f"{old_pc}: {n['text'][:120]}")
log(f"{old}'s store {'closed' if closed else 'not confirmed closed after 120 s: trying anyway'} at {time.time() - T0:.0f} s")

# 3. ours, right here
opened, why = False, ""
for k in range(4):
    if k:
        time.sleep(4)
    open(os.path.join(sr.ROOT, "store_here_only.txt"), "w").close()
    try:
        opened = bool(runpy.run_path(os.path.join(sr.ROOT, "tests", "store_open_live.py"), run_name="__main__").get("opened"))
        break
    except SystemExit as e:
        why = str(e)
        log(f"  store here (try {k + 1}): {why}")
        if not why.startswith("STOPPED: no store window"):
            break
    finally:
        try:
            os.remove(os.path.join(sr.ROOT, "store_here_only.txt"))
        except OSError:
            pass
if not opened and why.startswith("STOPPED: no store window"):
    log("the spot didn't take our store: searching for another (an alert)")
    try:
        import alerts
        alerts.record("handover_refused", f"Brahma's store refused at {old}'s spot (channel {ch} room {room}): searching")
    except Exception:   # noqa: BLE001
        pass
    try:
        opened = bool(runpy.run_path(os.path.join(sr.ROOT, "tests", "store_open_live.py"), run_name="__main__").get("opened"))
    except SystemExit as e:
        why = str(e)
loc = store.store_location()
msg = (f"[handover] Brahma's store {'OPEN' if opened else 'NOT open'}"
       + (f" at channel {loc[0]} room {loc[1]}" if opened and loc else "")
       + f" ({time.time() - T0:.0f} s from the start)" + ("" if opened else f": {why}"))
log(msg)
note(old_pc, msg)
note("desk1", msg)
