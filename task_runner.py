"""Entry point for the MapleMarketCrawler scheduled task (runs as administrator, no console window).

Runs the room crawler and writes everything it prints to logs/crawler.log, ending with a
FINISHED line so whoever started the task knows it's done.
"""
import ctypes
import faulthandler
import os
import sys
import time
import traceback
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)
os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
log = open(os.path.join(ROOT, "logs", "crawler.log"), "w", encoding="utf-8", buffering=1)   # latest run
run_log = open(os.path.join(ROOT, "logs", f"crawl_{datetime.now():%Y-%m-%d_%H%M%S}.log"), "w",
               encoding="utf-8", buffering=1)                                             # kept per run


class HangWatchLog:
    """Log writer that also acts as a hang detector: every write pushes back a timer, and if
    nothing is written for 60 seconds, where every thread is stuck gets written to the log."""
    def write(self, s):
        faulthandler.dump_traceback_later(60, file=log)
        run_log.write(s)
        return log.write(s)

    def flush(self):
        log.flush()
        run_log.flush()


sys.stdout = sys.stderr = HangWatchLog()
print(f"Started {datetime.now():%Y-%m-%d %H:%M:%S}")
try:
    # Scheduled tasks start at below-normal priority, and while the game is in front Windows also
    # puts them in power-saving "efficiency mode", which made OCR about 8x slower. Undo both.
    import ctypes.wintypes as wt
    import win32api
    import win32process
    win32process.SetPriorityClass(win32api.GetCurrentProcess(), win32process.NORMAL_PRIORITY_CLASS)

    class PowerThrottling(ctypes.Structure):
        _fields_ = [("Version", wt.DWORD), ("ControlMask", wt.DWORD), ("StateMask", wt.DWORD)]
    k32 = ctypes.windll.kernel32
    k32.GetCurrentProcess.restype = wt.HANDLE
    k32.SetProcessInformation.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD]
    # ProcessPowerThrottling (4): take control of EXECUTION_SPEED (1) and turn it off (state 0).
    opt_out = PowerThrottling(1, 1, 0)
    if not k32.SetProcessInformation(k32.GetCurrentProcess(), 4, ctypes.byref(opt_out), ctypes.sizeof(opt_out)):
        print("warning: couldn't turn off power throttling; OCR may be slow")
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
    import room_crawler
    # A run ended by `schtasks /End` (or a crash) in the middle of holding a key never let it go: the game
    # kept it held (2026-10-10 00:42: the character walked to the Entrance's left wall and wouldn't walk
    # right; the next run sat there for minutes). Let go of every key the scraper holds, first.
    # (Only this task can: the game runs as administrator, so a normal process's keys don't reach it.)
    import shop_reader as _sr
    import win32con as _wc
    for _vk in (_wc.VK_LEFT, _wc.VK_RIGHT, _wc.VK_UP, _wc.VK_DOWN, _wc.VK_SHIFT, _wc.VK_MENU, _wc.VK_CONTROL):
        _sr.key_up(_vk)
    # One-time arguments for this run (e.g. --learn-tooltips), since the task's command is fixed.
    args_file = os.path.join(ROOT, "task_args.txt")
    args = []
    if os.path.exists(args_file):
        with open(args_file, encoding="utf-8") as f:
            args = f.read().split()
        os.remove(args_file)
        print("Arguments:", " ".join(args))
    # Upload to the central server in the background while this runs (when this PC is set up for it).
    import sync_client
    if sync_client.configured():
        import threading
        sync_client.LOG = os.path.join(ROOT, "logs", "sync.log")
        threading.Thread(target=sync_client.run, daemon=True).start()
    if args[:1] == ["--mover"]:
        import room_mover
        # --repeat: pass after pass (the scraping PC's normal mode), until stop_after_pass.txt appears
        # (removed when seen) or passes keep failing straight away.
        stop_file = os.path.join(ROOT, "stop_after_pass.txt")
        quick_failures, n = 0, 0
        while True:
            n += 1
            started = time.time()
            if "--repeat" not in args:
                room_mover.main(args[1:])
                break
            try:
                # Pass n starts n-1 channels into the list (wrapping): every pass starting from the first
                # channel let one stuck channel end each pass before the ones after it (run 2026-10-09 21:06
                # never reached channels 14-18).
                room_mover.main([a for a in args[1:] if a != "--repeat"] + ["--rotate", str(n - 1)])
            except Exception:
                # e.g. the server disconnected us mid-pass: the next pass logs back in (login.py) and carries on
                traceback.print_exc()
                print(f"pass {n} ended with an error (above); starting the next pass", flush=True)
            if os.path.exists(stop_file):
                os.remove(stop_file)
                print(f"stop_after_pass.txt found: stopping after pass {n}")
                break
            quick_failures = quick_failures + 1 if time.time() - started < 120 else 0
            if quick_failures >= 3:
                print("three passes in a row ended within 2 minutes: something's wrong (see above); stopping")
                break
            print(f"=== pass {n} done ({(time.time() - started) / 60:.0f} min); starting pass {n + 1}", flush=True)
            time.sleep(30 if quick_failures else 5)
    elif args[:1] == ["--script"]:
        # A one-off script to run with the same rights (e.g. testing the room mover's controls).
        import runpy
        runpy.run_path(args[1], run_name="__main__")
    else:
        room_crawler.main(args)
except Exception:
    traceback.print_exc()
try:
    if sync_client.configured():
        sync_client.run(once=True)   # what the last minutes added, before the task ends
except Exception:
    traceback.print_exc()
print(f"FINISHED {datetime.now():%Y-%m-%d %H:%M:%S}")
