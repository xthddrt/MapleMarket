"""The game's wait on selling NX after an account's first NX charge (store.nx_wait / nx_waiting; owner, 2026-12-02:
"its still trying to list nx items ... fix it"): the refusal's time read and kept across runs, NX left out of the
store's plan until it ends (with a note), everything else listed; after it, NX listed again. Temp files, no game.
Prints each check and ends with "FAILURES: n"."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import store  # noqa: E402

TMP = tempfile.mkdtemp(prefix="mm_nxwait_")
store.NX_WAIT_FILE = os.path.join(TMP, "nx_list_wait.json")
store.STORE_LOCATION = os.path.join(TMP, "store_location.json")
store._live_factors = lambda: None
checks = []
SAID = "players f  for 3 days 20 hrs 7 min after your first NX charge."   # (:8's box, 2026-12-01 23:40, as read)
until = store.nx_wait(SAID, now=1_000)
checks.append(("the refusal's wait read: 3 days 20 hrs 7 min (and a minute more)", until,
               1_000 + 3 * 86400 + 20 * 3600 + 7 * 60 + 60))
checks.append(("waiting while it lasts, not after", (store.nx_waiting(now=2_000), store.nx_waiting(now=until + 1)),
               (until, None)))
checks.append(("a wait it can't read: a day", store.nx_wait("after your first NX charge.", now=0), 86400 + 60))
os.remove(store.NX_WAIT_FILE)
checks.append(("no file: no wait", store.nx_waiting(), None))
checks.append(("NX by tab: Deco and Cash yes, Use and Equip no",
               [store.is_nx_listing(t, 1) for t in ("deco", "cash", "use", "equip")], [True, True, False, False]))

NAMES = {"Slime Stick": 1702105, "Earring LUK Scroll: Greater": 2040312}
store.traded_names = lambda: NAMES
inventory = {"deco": [{"slot": 0, "name": "Slime Stick", "count": 1, "item_id": 1702105, "why": "ok"}],
             "use": [{"slot": 0, "name": "Earring LUK Scroll: Greater", "count": 1, "item_id": 2040312, "why": "ok"}]}
feed = {1702105: {"item_id": 1702105, "fair": 166_700}, 2040312: {"item_id": 2040312, "fair": 60_900}}
store.nx_wait(SAID)
chosen, notes = store.plan(inventory, feed, [])
checks.append(("while the wait lasts: the scroll listed, the NX piece left out with a note",
               ([e["name"] for e in chosen], [n.split(":")[0] for n in notes if "first NX charge" in n]),
               (["Earring LUK Scroll: Greater"], ["Slime Stick"])))
os.remove(store.NX_WAIT_FILE)
chosen, _ = store.plan(inventory, feed, [])
checks.append(("after it: the NX piece listed again", sorted(e["name"] for e in chosen),
               ["Earring LUK Scroll: Greater", "Slime Stick"]))

fails = 0
for what, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {fails}")
sys.exit(1 if fails else 0)
