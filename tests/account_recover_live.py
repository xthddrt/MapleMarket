"""Live: the 'account has not been verified' fix run once on purpose (owner, 2026-10-14: "yes do a live test and do it
as many times as you want until you are confident in it working"): account_recover.run (close the game and the
launcher, sign in with Google, PLAY), then login.ensure_in_game on the new game until it's in. Ends with
"LIVE TEST OK" or "LIVE TEST FAILED: ...". Run it through the task (the runner's rights)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import login
import shop_reader as sr

account_recover = login.recover_module()   # (the Mac: account_recover_mac)

t0 = time.time()
account_recover._state["last"] = 0.0
if os.path.exists(account_recover.GUARD_FILE):   # (a test on purpose: the 30-min guard doesn't apply)
    os.remove(account_recover.GUARD_FILE)
hwnd = account_recover.run(print, "live test (on purpose)")
if hwnd is None:
    print(f"LIVE TEST FAILED: the fix stopped (above) after {time.time() - t0:.0f} s", flush=True)
    raise SystemExit(1)
print(f"  the fix took {time.time() - t0:.0f} s; logging in", flush=True)
try:
    ok = login.ensure_in_game(hwnd, print)
except login.GameRestarted:
    ok = True
if not ok:
    print(f"LIVE TEST FAILED: not in the game after the fix ({time.time() - t0:.0f} s)", flush=True)
    raise SystemExit(1)
print(f"LIVE TEST OK: in the game {time.time() - t0:.0f} s after the start", flush=True)
