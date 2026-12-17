"""The pricing feed's age is since its prices were last worked out, not since the newest sale (2026-12-17: 4.5 hours of
maintenance, every shop new and none sold from: the traders bought nothing while the server's refresh ran every 15 min;
owner: "why is buying paused. i want it up asap"). A refresh that stopped still stops the buying after MAX_AGE_MIN.

    python tests/test_feed_age.py      ends with FAILURES: n
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import alerts  # noqa: E402
import buyer  # noqa: E402

raised, MIN = [], 60_000
alerts.record = lambda kind, msg: raised.append(kind)
buyer.sync_client.configured = lambda: False   # (nothing pulled)
now = time.time() * 1000
old = now - (buyer.MAX_AGE_MIN + 60) * MIN


def feed(**meta):
    buyer._feed.update(items={1: {"fair": 5}}, meta=meta, alerted=0.0)
    raised.clear()
    return buyer.feed(), list(raised)


def equip(**meta):
    buyer._equip["table"] = {"meta": meta, "items": {}}
    return buyer.equip_table() is not None


ITEMS = {1: {"fair": 5}}
checks = [
    ("no sale for 5 h, worked out 10 min ago: bought by", feed(snapshot_ms=old, generated_ms=now - 10 * MIN), (ITEMS, [])),
    ("... the equipment table too", equip(snapshot_ms=old, generated_ms=now - 10 * MIN), True),
    ("the refresh stopped 5 h ago: nothing bought, the alert", feed(snapshot_ms=old, generated_ms=old), (None, ["feed_stale"])),
    ("... the equipment table neither", equip(snapshot_ms=old, generated_ms=old), False),
    ("a table without generated_ms: its newest sale, as before", (feed(snapshot_ms=old)[0], feed(snapshot_ms=now)[0]),
     (None, ITEMS)),
]
bad = 0
for name, got, want in checks:
    if got != want:
        bad += 1
        print(f"FAIL {name}: {got!r}, not {want!r}")
print(f"{len(checks)} checks\nFAILURES: {bad}")
sys.exit(bool(bad))
