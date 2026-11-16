"""The channel from the game server's "set field" (its byte 10: channel - 1; owner, 2026-11-15: "from the packet we
should also know what channel we are on ... to speed up maplemarket"): packet_shop.channel_of / channel_now, and
channel.current_channel taking it instead of opening the Change Channel window (the window when it isn't known).
Offline: the recording and the window are faked.

    python tests/test_packet_channel.py      ends with FAILURES: n
"""
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import channel  # noqa: E402
import packet_shop as ps  # noqa: E402

checks = []
sf = bytearray(103)
sf[0:2] = struct.pack("<H", 0x1A9)
struct.pack_into("<H", sf, 10, 12)   # channel 13
checks.append(("channel_of: byte 10 + 1 (channel 13); a body too short: None", (ps.channel_of(bytes(sf)), ps.channel_of(b"\xa9\x01")),
               (13, None)))


class Feed:
    def __init__(self, ch, age, fresh=True, map_=None):
        self.channel, self.room_at, self.signs, self._fresh = ch, (time.time() - age) * 1e9, {}, fresh
        self.map = map_

    def fresh(self):
        return self._fresh

    def poll(self):
        pass


saved = (ps.FEED, channel.read_window, channel._record_read)
reads = []
channel.read_window = lambda hwnd, log=print: reads.append("window") or 7
channel._record_read = lambda read, log=print: True
try:
    ps.FEED = Feed(13, 5.0)
    checks.append(("channel_now: the latest set field's channel", ps.channel_now(), 13))
    checks.append(("... only one after `since` (a change's new channel): an older one isn't taken",
                   ps.channel_now(since=time.time() - 1, wait_s=0.1), None))
    ps.FEED = Feed(13, 5.0, fresh=False)
    checks.append(("... the recording not running: not known", ps.channel_now(), None))
    ps.FEED = Feed(21, 3.0)
    checks.append(("current_channel: from the server's message, no window opened", (channel.current_channel(None), list(reads)), (21, [])))
    ps.FEED = Feed(21, 3.0, fresh=False)
    checks.append(("current_channel: no recording: the Change Channel window as before", (channel.current_channel(None), list(reads)),
                   (7, ["window"])))
    ps.FEED = Feed(13, 0.5, map_=ps.FM_MAP)
    checks.append(("map_now: the latest set field's map", ps.map_now(), ps.FM_MAP))
    checks.append(("... only one after `since`", ps.map_now(since=time.time(), wait_s=0.1), None))
    ps.FEED = Feed(13, 0.5, fresh=False, map_=ps.FM_MAP)
    checks.append(("... the recording not running: not known", ps.map_now(), None))
finally:
    ps.FEED, channel.read_window, channel._record_read = saved

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
