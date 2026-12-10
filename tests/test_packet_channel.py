"""The channel from the game server's "set field" (its byte 10: channel - 1; owner, 2026-11-15: "from the packet we
should also know what channel we are on ... to speed up maplemarket"): packet_shop.channel_of / channel_now, and
channel.current_channel taking it instead of opening the Change Channel window (the window when it isn't known). And the
game server's data wins over the screen's reading, always (owner, 2026-11-17: "we should trust packet information vs ocr.
always"): where we are (room_mover.server_location / where_am_i), the channel when the Change Channel window is opened
(channel.change_channel); a shop's reading: tests/test_packet_shop. Offline: the recording and the window are faked.

    python tests/test_packet_channel.py      ends with FAILURES: n
"""
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import channel  # noqa: E402
import packet_shop as ps  # noqa: E402
import room_mover as rm  # noqa: E402

checks = []
sf = bytearray(103)
sf[0:2] = struct.pack("<H", 0x1A5)
struct.pack_into("<H", sf, 10, 12)   # channel 13
checks.append(("channel_of: byte 10 + 1 (channel 13); a body too short: None", (ps.channel_of(bytes(sf)), ps.channel_of(b"\xa5\x01")),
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

# The server's refusal of a channel change (S 0x1b4) ends the wait at once (owner, 2026-11-15: "you get immediate packet of
# channel fail right. you can just try as soon as possible")
feed = ps.Feed("/nonexistent")
feed.numbers = ps.packet_numbers.for_build(0x6B04BC71)   # (0x1b4: 11-24's number, written at today's time)
asked = time.time()
feed._take({"kind": "message", "direction": "server_to_client", "opcode": "0x1b4", "body_hex": "b40108",
            "time_ns": int((asked + 0.005) * 1e9), "conn": 1})
checks.append(("Feed: S 0x1b4 is taken as the refusal's time", feed.refused_at, int((asked + 0.005) * 1e9)))
feed.fresh, feed.poll = (lambda: True), (lambda: None)
saved_feed = ps.FEED
try:
    ps.FEED = feed
    checks.append(("channel_refused: a refusal after the request", ps.channel_refused(since=asked), True))
    checks.append(("... an earlier one (the try before) isn't this one's", ps.channel_refused(since=asked + 1), False))
    feed.fresh = lambda: False
    checks.append(("... the recording not running: not known", ps.channel_refused(since=asked), None))
finally:
    ps.FEED = saved_feed
grabs, keys = [], []
saved = (channel.sr.grab, channel.find_window, channel.close_window)
channel.sr.grab = lambda hwnd: grabs.append(1) or len(grabs)
channel.find_window = lambda f: (1, 1) if f < 3 else None   # (the game closes the window by itself on the 3rd look)
channel.close_window = lambda hwnd, log=print: keys.append("close") or True
try:
    t0 = time.time()
    got = channel._refused(None, 1, t0, lambda *a: None)
    checks.append(("_refused: waits for the game to close the window, no Esc while it closes; LAST_REFUSED; quick",
                   (got, len(grabs), channel.LAST_REFUSED, time.time() - t0 < 0.3), (False, 3, True, True)))
finally:
    channel.sr.grab, channel.find_window, channel.close_window = saved

# The server's data wins over the screen's: where we are, and the channel with the Change Channel window open
saved = (ps.back_at_login, ps.map_now, ps.channel_now, rm.map_name_now, rm.set_minimap, rm.where_am_i,
         channel.open_window, channel.cursor_off_window, channel.on_channel, channel._record_read, channel.sr.grab)
try:
    for login, m, want in ((False, ps.FM_MAP, "entrance"), (False, ps.FM_MAP + 7, 7), (True, ps.FM_MAP + 7, None),
                           (None, ps.FM_MAP + 7, None), (False, None, None), (False, 100000000, None)):
        ps.back_at_login, ps.map_now = (lambda v=login: v), (lambda v=m, **k: v)
        checks.append((f"server_location: back at login {login}, map {m}", rm.server_location(), want))
    screen = []
    rm.map_name_now = lambda hwnd, log=print, **k: screen.append("read") or 3
    rm.set_minimap = lambda hwnd, want: screen.append(want) or True
    ps.back_at_login, ps.map_now = (lambda: False), (lambda **k: ps.FM_MAP + 7)
    checks.append(("where_am_i: the server's room 7 (the screen reads 3): 7, the screen not read",
                   (rm.where_am_i(1, fresh=True, log=lambda m: None), list(screen)), (7, [])))
    ps.map_now = lambda **k: None
    checks.append(("where_am_i without server data: the map's name off the screen",
                   (rm.where_am_i(1, fresh=True, log=lambda m: None), screen), (3, ["collapsed", "read"])))

    class Recorded(Exception):
        pass

    def record(read, log=print):
        raise Recorded(read)
    rm.where_am_i = lambda hwnd, **k: "entrance"
    channel.open_window = lambda hwnd, log=print, aim=None: (100, 100)
    channel.cursor_off_window = lambda hwnd, anchor: None
    channel.sr.grab = lambda hwnd: None
    channel.on_channel = lambda frame, anchor: 9   # (the screen misreads 9)
    channel._record_read = record
    for server, want in ((5, 5), (None, 9)):
        ps.channel_now = lambda v=server, **k: v
        try:
            channel.change_channel(1, 12, log=lambda m: None)
            got = "not recorded"
        except Recorded as e:
            got = e.args[0]
        checks.append((f"change_channel: server's channel {server}, the window reads 9: recorded {want}", got, want))
finally:
    (ps.back_at_login, ps.map_now, ps.channel_now, rm.map_name_now, rm.set_minimap, rm.where_am_i,
     channel.open_window, channel.cursor_off_window, channel.on_channel, channel._record_read, channel.sr.grab) = saved

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(("ok  " if good else "FAIL"), name, "" if good else f"(got {got!r}, want {want!r})")
print("FAILURES:", bad)
