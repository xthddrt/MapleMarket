"""tools/display_cpu.py: which process is which part of a display, and a window's result from its crawl log lines."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import display_cpu as dc   # noqa: E402

CO = '/home/u/MapleMarket-6'
checks = []
part = lambda comm, cmd, cwd='/', disp='': dc.part_of('6', CO, comm, cmd, cwd, disp)   # noqa: E731
checks.append(("own_display.sh's Xwayland :6", part('Xwayland', 'Xwayland :6 -geometry 1440x900 -decorate -ac'),
               'xwayland'))
checks.append(('another display\'s Xwayland (:60, :7) and the desktop\'s (:0) are not :6',
               [part('Xwayland', 'Xwayland :60 -geometry 1440x900'), part('Xwayland', 'Xwayland :7'),
                part('Xwayland', '/usr/bin/Xwayland :0 -rootless')], [None, None, None]))
checks.append(('the game on :6, and not the game on :7',
               [part('MapleStory.exe', 'C:\\Nexon\\Maple\\MapleStory.exe', disp=':6'),
                part('MapleStory.exe', 'C:\\Nexon\\Maple\\MapleStory.exe', disp=':7')], ['game', None]))
checks.append(('anti-cheat, wineserver, winedevice on :6',
               [part('grapmonitor.exe', 'x', disp=':6'), part('wineserver', 'wineserver', disp=':6'),
                part('winedevice.exe', 'C:\\windows\\system32\\winedevice.exe', disp=':6')],
               ['anticheat', 'wineserver', 'winedevice']))
checks.append(("the runner and sync client of ~/MapleMarket-6, not another checkout's",
               [part('python', '.venv/bin/python task_runner.py --mover', CO),
                part('python', '/home/u/MapleMarket-6/.venv/bin/python /home/u/MapleMarket-6/sync_client.py', CO),
                part('python', '.venv/bin/python task_runner.py --mover', '/home/u/MapleMarket-7'),
                part('bash', '/bin/bash linux/own_display.sh .venv/bin/python task_runner.py', CO)],
               ['runner', 'sync', None, None]))
checks.append(('the PC\'s desktop and kernel memory threads (shown, not counted)',
               [part('gnome-shell', '/usr/bin/gnome-shell'), part('kswapd0', ''), part('kcompactd0', '')],
               ['desktop', 'kernel_mem', 'kernel_mem']))
checks.append(('the game\'s threads by what they do',
               [dc.game_thread(t) for t in ('MapleStory.exe', 'dxvk-frame', 'dxvk-submit', 'wine_dsound_mix',
                                             'audio_client_ti', 'wine_threadpool')],
               ['game_main', 'game_dxvk', 'game_dxvk', 'game_sound', 'game_sound', 'game_other']))

log = """Room 2: 20:29:56
  entering: walking to the portal and through 16.7s
Done: 0 of 23 shops logged, 23 read before (skipped), 0 didn't open, 0 full
  timing: entering 3.3s, crawling 0.5s, leaving 1.4s
Room 3: 20:30:04
  rush missed: from 80.5 toward 71.5, passed the spot; Up pressed 0 times
Done: 2 of 15 shops logged, 12 read before (skipped), 1 didn't open, 0 full
  timing: entering 3.5s, crawling 0.7s, leaving 1.6s
"""
cpu = {'game_main': 240.0, 'runner': 78.0, 'xwayland': 36.0, 'desktop': 60.0, 'kernel_mem': 3.0}
r = dc.summarize(log, cpu, 600)
checks.append(('rooms and shops from the Done lines', (r['rooms_done'], r['shops_seen'], r['shops_logged'],
                                                     r['shops_skipped'], r['shops_not_open']), (2, 38, 2, 35, 1)))
checks.append(('% of a core by part; the desktop and kernel threads not in the display total',
               (r['cpu_core_pct']['runner'], r['cpu_core_pct']['desktop'], r['display_core_pct']), (13.0, 10.0, 59.0)))
checks.append(('CPU seconds a room, rooms per 10 min, medians, rush misses',
               (r['display_cpu_s_per_room'], r['runner_cpu_s_per_room'], r['rooms_per_10min'], r['enter_med'],
                r['rush_missed'], r['tracebacks']), (177.0, 39.0, 2.0, 3.4, 1, 0)))
checks.append(('no rooms: no division by zero', dc.summarize('', {}, 0)['display_cpu_s_per_room'], 0.0))

row = dict(label='before', display=':6', code='9883a98 An NPC lot', start='2026-12-12 22:10:46', steady_s=600,
           not_steady={'a restart': 2}, pc_busy_cores=1.5, **r)
lines = dc.compare([row, dict(row, label='after', code='')], ['before', 'after'])
checks.append(('compare: a line per part, the total, and a missing value as -',
               (any(ln.startswith('  DISPLAY TOTAL') and ln.count('59.00') == 2 for ln in lines),
                any(ln.startswith('  desktop (not counted)') for ln in lines),
                [ln.split()[-1] for ln in lines if ln.startswith('code')]), (True, True, ['-'])))

bad = 0
for name, got, want in checks:
    good = got == want
    bad += not good
    print(('ok  ' if good else 'FAIL'), name, '' if good else f'(got {got!r}, want {want!r})')
print('FAILURES:', bad)
