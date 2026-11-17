"""login.restart_client forgets the channel and place known before (2026-11-17 08:35: the new game came up already in the
game on channel 38, its login screens never seen; channel 30 still remembered stopped every pass on "channel mismatch").
Offline: the client restart is faked.

    python tests/test_restart_forgets_channel.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import channel  # noqa: E402
import login  # noqa: E402
import room_mover  # noqa: E402

checks = []


class Recover:
    def __init__(self, hwnd):
        self.hwnd = hwnd

    def run(self, log, why, pause_s=0):
        return self.hwnd


saved = (login.recover_module, dict(channel.STATE))
try:
    for hwnd, forgotten in (("new window", True), (None, False)):
        channel.STATE.update(channel=30, since=1.0)
        room_mover.set_location(5)
        login.recover_module = lambda h=hwnd: Recover(h)
        got = login.restart_client("test", log=lambda *a: None)
        checks.append((f"restart {'done' if hwnd else 'failed'}: channel forgotten {forgotten}",
                       (got, channel.STATE["channel"] is None), (hwnd, forgotten)))
finally:
    login.recover_module = saved[0]
    channel.STATE.clear()
    channel.STATE.update(saved[1])

fails = 0
for name, got, want in checks:
    ok = got == want
    fails += not ok
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": got {got!r}, want {want!r}"))
print(f"FAILURES: {fails}")
sys.exit(1 if fails else 0)
