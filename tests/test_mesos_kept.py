"""A money account's mesos stay known for the 3-account decisions (2026-10-16, swap 53: AMWF's mesos forgotten after its
top-18 trade, so target_shops couldn't decide and Thrifty's store waited): a buyer that gives keeps its reading (an
item trade moves no mesos), a shop that gives forgets it (read again); a buyer's newly confirmed mesos go out with the
background heartbeat within seconds, not at the next room. Offline: no game, no server."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import buyer  # noqa: E402
import money_swap as ms  # noqa: E402

checks = []


def check(name, got, want):
    checks.append((name, got, want))


ms.account = lambda: "AMWF"
ms.beat = lambda *a, **k: {}
ms._guarded = lambda fn, hwnd, sw, log: []
SW = {"id": 1, "receiver": "Thrifty", "giver": "AMWF", "info": {"mode": "top18"}}

ms.state = lambda max_age_s=1.0: {"shops": ["Brahma"]}
buyer.LAST_MESOS[0], buyer._MESOS_OK[0] = 190_000, True
ms.give(None, SW, lambda m: None)
check("a buyer that gave (top 18): its mesos kept", (buyer.LAST_MESOS[0], buyer.mesos_confirmed()), (190_000, True))

ms.state = lambda max_age_s=1.0: {"shops": ["AMWF"]}
buyer.LAST_MESOS[0], buyer._MESOS_OK[0] = 190_000, True
ms.give(None, SW, lambda m: None)
check("a shop that gave: its store's last reading kept (an item trade moves no mesos)",
      (buyer.LAST_MESOS[0], buyer.mesos_confirmed()), (190_000, True))

# a beat with no mesos sends the confirmed one we know, never a None over it
got = []
ms_beat = ms.beat
import importlib  # noqa: E402
importlib.reload(ms)
ms.account = lambda: "AMWF"
ms._post = lambda path, body, retry=True: got.append(body) or {"shops": []}
buyer.LAST_MESOS[0], buyer._MESOS_OK[0] = 120_000, True
ms.beat("swap", None, "swap 9: giving", force=True)
buyer._MESOS_OK[0] = False
ms.beat("buyer", None, force=True)
check("a beat without mesos: the confirmed value sent; an unconfirmed one: None",
      [b["mesos"] for b in got], [120_000, None])

# three accounts: a buyer whose stock made too few listings isn't the one to open a store
ms.ACCOUNTS = ms.ACCOUNTS_THREE
ms.account = lambda: "Brahma"
st = {"accounts": {"AMWF": {"note": "too few to list", "age_s": 5}, "Thrifty": {"note": None, "age_s": 5}}}
check("too few: another's note", (ms._too_few(st, "AMWF"), ms._too_few(st, "Thrifty")), (True, False))

sent = []
ms._post = lambda path, body, retry=True: sent.append(body)
ms._hb.update(role="buyer", mesos=None, note=None)
ms._last["beat"] = time.time()   # (a beat just sent: only a fresh reading goes out before BEAT_EVERY_S)
buyer.LAST_MESOS[0], buyer._MESOS_OK[0] = 150_000, False
ms.account = lambda: "AMWF"
ms.start_heartbeat()
time.sleep(6)
check("an unconfirmed reading: not sent early", list(sent), [])
buyer._MESOS_OK[0] = True
time.sleep(6)
check("a confirmed reading: sent within seconds", [b["mesos"] for b in sent], [150_000])

fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f"(got {got!r}, want {want!r})")
print(f"FAILURES: {fails}")
