"""One display's CPU while it crawls, read from /proc only (nothing is touched), for before/after comparisons of a change.

    .venv/bin/python tools/display_cpu.py 6 --label before                 # 10 min of :6 -> logs/display_cpu.jsonl
    .venv/bin/python tools/display_cpu.py 6 --label after --seconds 900
    .venv/bin/python tools/display_cpu.py --compare before after          # the windows side by side

Every 5 s it reads the CPU ticks of the display's processes: its Xwayland, the game (main thread, DXVK, sound), the
wineserver, the anti-cheat, the runner and sync client of ~/MapleMarket-N, plus the PC's desktop (gnome-shell) and
kernel memory threads, which are shown but not counted in the display's total. An interval counts only when it is steady
crawling: the same game, runner, Xwayland and wineserver as the sample before, the game up over 2 minutes, and no
sign-in, account fix or restart line in the crawl log over it. Rooms and their results come from the crawl log lines of
the counted intervals, so a slower or broken scraper shows next to its CPU.

Two windows compare when nothing else changed between them: the same PC, the same number of displays running, the
monitor on (or off) in both. The desktop alone is 11-12% of a core with the monitor on and 0 with it off (linux-B,
2026-12-12), and the same code measured ±10-20% runner CPU from one 10-minute window to the next.
(owner, 2026-12-12: "we will have mini-1-NA completely restart their wayland with it and see the before and after effects
of this upgrade")
"""
import argparse
import json
import os
import re
import statistics
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, 'logs', 'display_cpu.jsonl')
STEP, WARM, RESCAN = 5.0, 120.0, 30.0
HZ = os.sysconf('SC_CLK_TCK')
UNSTEADY = re.compile(r'account fix|login:|^Started |restarting|the game is starting|launcher', re.M)
PARTS = ['game_main', 'game_dxvk', 'game_sound', 'game_other', 'runner', 'sync', 'xwayland', 'wineserver', 'anticheat',
         'winedevice', 'wine_other', 'desktop', 'kernel_mem']
NOT_THE_DISPLAY = ('desktop', 'kernel_mem')
KEY = ('game', 'runner', 'xwayland', 'wineserver')   # a change in any of these: a restart, not steady


def rd(path):
    try:
        with open(path, 'rb') as f:
            return f.read().decode(errors='replace')
    except OSError:
        return ''


def part_of(n, co, comm, cmd, cwd, disp):
    """The part of display :n a process is (None: not this display's). cmd: its command line, spaces between."""
    words = cmd.split()
    if comm == 'Xwayland' and len(words) > 1 and words[1] == f':{n}':
        return 'xwayland'
    if disp == f':{n}':
        if 'MapleStory.exe' in cmd:
            return 'game'
        if comm.startswith('grap'):
            return 'anticheat'
        if comm == 'wineserver':
            return 'wineserver'
        if comm.startswith('winedevice'):
            return 'winedevice'
    if cwd == co and 'task_runner.py' in cmd and comm.startswith('python'):
        return 'runner'
    if cwd == co and 'sync_client.py' in cmd:
        return 'sync'
    if comm in ('kswapd0', 'kcompactd0'):
        return 'kernel_mem'
    if comm == 'gnome-shell':
        return 'desktop'
    if disp == f':{n}' and (comm.endswith('.exe') or 'wine' in comm):
        return 'wine_other'
    return None


def game_thread(name):
    return ('game_main' if name == 'MapleStory.exe' else 'game_sound' if name.startswith(('wine_dsound', 'audio_client'))
            else 'game_dxvk' if name.startswith('dxvk') else 'game_other')


def scan(n, co):
    out = {}
    for p in os.listdir('/proc'):
        if not p.isdigit():
            continue
        try:
            cwd = os.readlink(f'/proc/{p}/cwd')
        except OSError:
            cwd = ''
        m = re.search(r'(?:^|\0)DISPLAY=([^\0]*)', rd(f'/proc/{p}/environ'))
        part = part_of(n, co, rd(f'/proc/{p}/comm').strip(), rd(f'/proc/{p}/cmdline').replace('\0', ' '), cwd,
                       m.group(1) if m else '')
        if part:
            out[p] = part
    return out


def ticks(pids):
    """{(pid, tid): (part, CPU ticks so far)}, the game's threads by what they do."""
    out = {}
    for p, part in pids.items():
        try:
            tids = os.listdir(f'/proc/{p}/task')
        except OSError:
            continue
        for t in tids:
            s = rd(f'/proc/{p}/task/{t}/stat')
            if s:
                r = s.rsplit(')', 1)[1].split()
                out[(p, t)] = (game_thread(s[s.index('(') + 1:s.rindex(')')]) if part == 'game' else part,
                               int(r[11]) + int(r[12]))
    return out


def key_pids(pids):
    return tuple(sorted((part, p) for p, part in pids.items() if part in KEY))


def started(pid, boot):
    s = rd(f'/proc/{pid}/stat')
    return boot + int(s.rsplit(')', 1)[1].split()[19]) / HZ if s else time.time()


class Log:
    """The runner's crawl log, read on from where it stood (into the next log when the runner restarts)."""
    def __init__(self, co):
        self.dir = os.path.join(co, 'logs')
        self.path = self._newest()
        self.pos = os.path.getsize(self.path) if self.path else 0

    def _newest(self):
        try:
            logs = sorted(f for f in os.listdir(self.dir) if f.startswith('crawl_') and f.endswith('.log'))
        except OSError:
            return None
        return os.path.join(self.dir, logs[-1]) if logs else None

    def new_text(self):
        text, newest = '', self._newest()
        if newest != self.path:
            if self.path:
                with open(self.path, 'rb') as f:
                    f.seek(self.pos)
                    text += f.read().decode(errors='replace')
            self.path, self.pos = newest, 0
        if self.path:
            with open(self.path, 'rb') as f:
                f.seek(self.pos)
                b = f.read()
            cut = b.rfind(b'\n') + 1   # whole lines only
            text += b[:cut].decode(errors='replace')
            self.pos += cut
        return text


def pc_ticks():
    v = list(map(int, rd('/proc/stat').splitlines()[0].split()[1:9]))
    return sum(v) - v[3] - v[4], sum(v)


def summarize(text, cpu, steady_s):
    """The window's result from the counted intervals' log text and CPU seconds by part."""
    done = re.findall(r"^Done: (\d+) of (\d+) shops logged, (\d+) read before \(skipped\), (\d+) didn't open", text, re.M)
    timing = re.findall(r'timing: entering ([\d.]+)s, crawling ([\d.]+)s, leaving ([\d.]+)s', text)
    med = lambda xs: round(statistics.median(xs), 2) if xs else None   # noqa: E731
    dt, nd = max(steady_s, 1), max(len(done), 1)
    display = sum(v for k, v in cpu.items() if k not in NOT_THE_DISPLAY)
    res = {
        'cpu_core_pct': {k: round(100 * v / dt, 2) for k, v in sorted(cpu.items(), key=lambda x: -x[1])},
        'display_core_pct': round(100 * display / dt, 2),
        'rooms_done': len(done), 'rooms_per_10min': round(len(done) * 600 / dt, 1),
        'enter_med': med([float(x[0]) for x in timing]), 'crawl_med': med([float(x[1]) for x in timing]),
        'leave_med': med([float(x[2]) for x in timing]),
        'shops_seen': sum(int(d[1]) for d in done), 'shops_logged': sum(int(d[0]) for d in done),
        'shops_skipped': sum(int(d[2]) for d in done), 'shops_not_open': sum(int(d[3]) for d in done),
        'rush_missed': len(re.findall(r'rush missed', text)), 'portal_fail': len(re.findall(r'tries failed', text)),
        'tracebacks': len(re.findall(r'^Traceback', text, re.M)),
        'display_cpu_s_per_room': round(display / nd, 3),
    }
    for k in ('runner', 'sync', 'xwayland', 'game_main', 'game_dxvk', 'wineserver'):
        res[f'{k}_cpu_s_per_room'] = round(cpu.get(k, 0) / nd, 3)
    return res


def measure(n, seconds, label, out):
    co = os.path.expanduser(f'~/MapleMarket-{n}')
    boot = time.time() - float(rd('/proc/uptime').split()[0])
    code = subprocess.run(['git', '-C', co, 'log', '-1', '--format=%h %s'], capture_output=True, text=True).stdout.strip()
    log = Log(co)
    pids = scan(n, co)
    last_scan = time.time()
    prev, prev_keys, prev_t, prev_pc = ticks(pids), key_pids(pids), time.time(), pc_ticks()
    t0 = time.time()
    t_end = t0 + seconds
    cpu, steady_s, pc_busy, pc_all, steady_text, reasons = {}, 0.0, 0, 0, '', {}
    while time.time() < t_end:
        time.sleep(STEP)
        if time.time() - last_scan >= RESCAN or any(not os.path.exists(f'/proc/{p}') for p in pids):
            pids, last_scan = scan(n, co), time.time()
        now, keys, t, pc = ticks(pids), key_pids(pids), time.time(), pc_ticks()
        text = log.new_text()
        game = [p for part, p in keys if part == 'game']
        why = ('a restart' if keys != prev_keys else 'a part not running' if len({part for part, _ in keys}) < len(KEY)
               else 'game warming up' if t - max(started(p, boot) for p in game) <= WARM
               else 'log: ' + UNSTEADY.search(text).group(0) if UNSTEADY.search(text) else None)
        if why:
            reasons[why] = reasons.get(why, 0) + 1
        else:
            for k, (part, v) in now.items():
                if k in prev:
                    cpu[part] = cpu.get(part, 0) + (v - prev[k][1]) / HZ
            steady_s += t - prev_t
            pc_busy, pc_all = pc_busy + pc[0] - prev_pc[0], pc_all + pc[1] - prev_pc[1]
            steady_text += text
        prev, prev_keys, prev_t, prev_pc = now, keys, t, pc
    res = {'label': label, 'display': f':{n}', 'code': code, 'start': time.strftime('%F %H:%M:%S', time.localtime(t0)),
           'wall_s': round(seconds), 'steady_s': round(steady_s), 'not_steady': reasons,
           'pc_busy_cores': round(os.cpu_count() * pc_busy / max(pc_all, 1), 2)}
    res.update(summarize(steady_text, cpu, steady_s))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'a') as f:
        f.write(json.dumps(res) + '\n')
    return res


def compare(rows, labels):
    """The windows side by side, as text lines."""
    w, lines = 12, []

    def line(name, f):
        vals = []
        for r in rows:
            try:
                v = f(r)
            except (KeyError, TypeError, IndexError):
                v = None
            vals.append('-' if v is None else f'{v:.2f}' if isinstance(v, float) else str(v))
        lines.append(name.ljust(26) + ''.join(v[:w - 1].rjust(w) for v in vals))

    lines.append('window'.ljust(26) + ''.join(lb[:w - 1].rjust(w) for lb in labels))
    line('display', lambda r: r['display'])
    line('started', lambda r: r['start'][5:16])
    line('steady minutes', lambda r: round(r['steady_s'] / 60, 1))
    line('code', lambda r: r['code'].split()[0])
    lines.append('-- CPU, % of one core')
    for p in PARTS:
        if any(p in r['cpu_core_pct'] for r in rows):
            line('  ' + p + (' (not counted)' if p in NOT_THE_DISPLAY else ''), lambda r, p=p: r['cpu_core_pct'].get(p, 0.0))
    line('  DISPLAY TOTAL', lambda r: r['display_core_pct'])
    line('  PC busy cores', lambda r: r['pc_busy_cores'])
    lines.append('-- CPU seconds a room')
    for k in ('display', 'runner', 'sync', 'xwayland', 'game_main'):
        line('  ' + k, lambda r, k=k: r[f'{k}_cpu_s_per_room'])
    lines.append("-- the scraper's results")
    for k in ('rooms_done', 'rooms_per_10min', 'shops_seen', 'shops_logged', 'shops_not_open', 'rush_missed',
              'portal_fail', 'tracebacks', 'enter_med', 'crawl_med', 'leave_med'):
        line('  ' + k, lambda r, k=k: r[k])
    line('  not steady (intervals)', lambda r: sum(r['not_steady'].values()))
    return lines


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('display', nargs='?', help='the display number, e.g. 6')
    ap.add_argument('--label', help='a name for this window, e.g. before')
    ap.add_argument('--seconds', type=float, default=600, help='wall time to measure (default 600)')
    ap.add_argument('--out', default=OUT, help=f'where windows are kept (default {os.path.relpath(OUT, HERE)})')
    ap.add_argument('--compare', nargs='*', metavar='LABEL', help='show these windows side by side (none: all)')
    a = ap.parse_args()
    if a.compare is not None:
        rows = [json.loads(x) for x in open(a.out) if x.strip()]
        if a.compare:
            rows = [r for lb in a.compare for r in rows if r['label'] == lb]
        print('\n'.join(compare(rows, [r['label'] for r in rows])))
        return
    if not (a.display and a.label):
        ap.error('a display number and --label, or --compare')
    print(json.dumps(measure(a.display.lstrip(':'), a.seconds, a.label, a.out), indent=1))


if __name__ == '__main__':
    sys.exit(main())
