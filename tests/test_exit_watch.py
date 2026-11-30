"""exit_watch: a VPN exit that changes its address under the tunnel is reported once, then acknowledged (owner,
2026-11-29: "Yes, build it"). Offline: the seen and start exits faked.

    python tests/test_exit_watch.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import exit_watch as ew  # noqa: E402

checks = []
start = lambda n: "70.55.1.2"   # noqa: E731
checks.append(("the same address as at the sandbox's start: no change",
               ew.poll_once("5", seen=lambda n: "70.55.1.2", start=start), None))
checks.append(("another address (the exit moved, :5 2026-11-29 20:19): (start, seen)",
               ew.poll_once("5", seen=lambda n: "99.240.3.4", start=start), ("70.55.1.2", "99.240.3.4")))
checks.append(("drifted() reports it", ew._state["drift"], ("70.55.1.2", "99.240.3.4")))
ew.acknowledge("99.240.3.4")
checks.append(("acknowledged (the restart is under way): not again, even with the record still the old one",
               ew.poll_once("5", seen=lambda n: "99.240.3.4", start=start), None))
checks.append(("... but a further change is reported",
               ew.poll_once("5", seen=lambda n: "173.206.5.6", start=start), ("70.55.1.2", "173.206.5.6")))
checks.append(("the address can't be read: no change", ew.poll_once("5", seen=lambda n: None, start=start), None))
checks.append(("no record (no sandbox yet, or no VPN): no change",
               ew.poll_once("5", seen=lambda n: "1.2.3.4", start=lambda n: None), None))
checks.append(("masked for the logs", ew.masked("99.240.3.4"), "99.240.x.x"))
saved = os.environ.get("DISPLAY")
os.environ["DISPLAY"] = ":0"
ew._state.update(thread=None, drift=None)
checks.append(("the desktop (not a game display): never watched", (ew.drifted(), ew._state["thread"]), (None, None)))
if saved is None:
    os.environ.pop("DISPLAY", None)
else:
    os.environ["DISPLAY"] = saved

bad = 0
for name, got, want in checks:
    ok = got == want
    bad += not ok
    print(("ok  " if ok else "FAIL"), name, "" if ok else f": got {got!r}, want {want!r}")
print("FAILURES:", bad)
