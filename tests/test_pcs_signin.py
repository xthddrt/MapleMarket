"""PCs tab: a PC waiting for the owner's sign-in shows as "signin", not live (owner, 2026-11-29: "have it in the pc tab
log that need manual sign in. instead of just green live"). Offline: an in-memory pc_log.

    python tests/test_pcs_signin.py      ends with FAILURES: n
"""
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import central_server as cs  # noqa: E402

db = sqlite3.connect(":memory:")
db.execute("CREATE TABLE pc_log (id INTEGER PRIMARY KEY, machine TEXT, at TEXT, line TEXT)")


def log(machine, *lines):
    for line in lines:
        db.execute("INSERT INTO pc_log (machine, at, line) VALUES (?, '2026-11-30T03:00:00Z', ?)", (machine, line))


log("a", "Room 3: 20:19:02", "=== new VPN exit for x@gmail.com: waiting for the owner to sign in",
    "ALERT new_vpn_exit: x@gmail.com is on a new VPN exit (99.240.1.2): sign in on the game's display :5",
    "  account fix: opening the Nexon launcher", "  account fix: Continue with Google",
    "  account fix: the account x@gmail.com: the page asks for something only the owner can give ('verify it'): stopped, "
    "nothing typed; waiting for the owner (99.240.1.2)")
log("f", "=== new VPN exit for f@gmail.com: waiting for the owner to sign in",
    "ALERT new_vpn_exit: f@gmail.com is on a new VPN exit (70.55.1.2): sign in on the game's display :6",
    "  account fix: opening the Nexon launcher", "  account fix: Continue with Google")
log("b", "=== new VPN exit for y@gmail.com: waiting for the owner to sign in", "  account fix: the account y@gmail.com",
    "  account fix: signed in on the new exit (the launcher shows PLAY)", "  account fix: PLAY")
log("c", "  account fix: the account z@gmail.com",
    "  account fix: Google asks for the account's address again (Email or phone): the owner enters it; waiting")
log("d", "Room 5: 20:00:00", "Room 6: 20:00:10")
log("e", "ALERT google_verify: Google asks e@gmail.com for its own check: verify on the game's display :7",
    "Started 2026-11-29 21:00:00 (by the keeper: runner not running)")
checks = []
w = cs.pc_signin_wait(db, "a", 0)
checks.append(("a new VPN exit, Google's check handed to the owner: waits, the line masked",
               (w is not None, w and "99.240.x.x" in w[1], w and "@gmail" not in w[1]), (True, True, True)))
checks.append(("... signed in by itself and PLAY: no wait", cs.pc_signin_wait(db, "b", 0), None))
checks.append(("a new VPN exit, the runner still trying by itself (not handed over yet): no wait",
               cs.pc_signin_wait(db, "f", 0), None))
checks.append(("Google's address page left to the owner: waits", cs.pc_signin_wait(db, "c", 0) is not None, True))
checks.append(("only rooms: no wait", cs.pc_signin_wait(db, "d", 0), None))
checks.append(("a wait, then a new run of the runner: no wait", cs.pc_signin_wait(db, "e", 0), None))
checks.append(("a wait older than the window (since_id past it): no wait", cs.pc_signin_wait(db, "a", 10 ** 6), None))
now = "2026-11-30T03:01:00Z"
checks.append(("pc_status: waiting for the owner beats live", cs.pc_status("2026-11-30T03:00:50Z", "x", now, "t"), "signin"))
checks.append(("... and beats down", cs.pc_status("2026-11-30T01:00:00Z", "x", now, "t"), "signin"))
checks.append(("... no wait: live as before", cs.pc_status("2026-11-30T03:00:50Z", "x", now), "live"))

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {got!r}, want {want!r}")
print("FAILURES:", bad)
sys.exit(1 if bad else 0)
