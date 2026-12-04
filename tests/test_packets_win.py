"""The game server's data wins over the screen's reading, always (owner, 2026-11-17: "we should trust packet information
vs ocr. always"): where we are (room_mover.server_location / where_am_i), the channel when the Change Channel window is
opened (channel.change_channel); a shop's reading: tests/test_packet_shop. Offline: the recording and the screen stubbed.

    python tests/test_packets_win.py      ends with FAILURES: n
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import channel  # noqa: E402
import packet_shop as ps  # noqa: E402
import room_mover as rm  # noqa: E402

checks = []
saved = (ps.back_at_login, ps.map_now, ps.channel_now, rm.map_name_now, rm.set_minimap, rm.where_am_i,
         channel.open_window, channel.cursor_off_window, channel.on_channel, channel._record_read, channel.sr.grab)
try:
    # -- where we are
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

    # -- the channel with the Change Channel window open: the server's, not the window's button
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
    ok = got == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got}, want {want}"))
print(f"FAILURES: {bad}")
sys.exit(1 if bad else 0)
