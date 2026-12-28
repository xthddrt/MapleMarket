"""This PC's hardware and how fast it scraped, to compare scraping PCs (and choose hardware for a new one).
Read-only: reads market.db and saved screenshots, changes nothing, prints no secrets.

    python deploy/pc_report.py                          # the last 12 hours
    python deploy/pc_report.py --since 2026-10-10T01:00 --until 2026-10-10T06:50

Prints: CPU, RAM and system (on Windows also graphics, power plan and disks); then for the room crawls in the
window: rooms and shops per hour, seconds per room and per shop (median), how many shops had more than 6 items, how
many tooltips were saved (since 2026-11-24 only with room_crawler.py --learn-tooltips); and a short OCR speed test
on saved tooltips (the part of a screen read that depends most on the CPU)."""
import argparse
import glob
import json
import os
import platform
import sqlite3
import statistics
import subprocess
import sys
import time
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def ps(cmd):
    try:
        return subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True,
                              timeout=60).stdout.strip()
    except Exception as e:
        return f"(unavailable: {e})"


def hardware():
    print("== this PC ==")
    machine = None
    try:
        machine = json.load(open(os.path.join(ROOT, "config.local.json"), encoding="utf-8")).get("machine")
    except (OSError, ValueError):
        pass
    print("machine name:", machine)
    if sys.platform.startswith("linux"):
        cpu = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), "?")
        ram = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2 ** 30
        print(f"CPU: {cpu} | threads {os.cpu_count()}\nRAM: {ram:.1f} GB\nLinux: {platform.freedesktop_os_release().get('PRETTY_NAME', '?')} "
              f"(kernel {platform.release()}), session {os.environ.get('XDG_SESSION_TYPE', '?')}")
        return
    print(ps("Get-CimInstance Win32_Processor | ForEach-Object { 'CPU: ' + $_.Name.Trim() + ' | cores ' + $_.NumberOfCores "
             "+ ', threads ' + $_.NumberOfLogicalProcessors + ', max ' + $_.MaxClockSpeed + ' MHz' }"))
    print(ps("'RAM: ' + [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory/1GB,1) + ' GB'"))
    print(ps("Get-CimInstance Win32_VideoController | ForEach-Object { 'GPU: ' + $_.Name + ' | ' + $_.CurrentHorizontalResolution + 'x' + $_.CurrentVerticalResolution }"))
    print(ps("$o = Get-CimInstance Win32_OperatingSystem; 'Windows: ' + $o.Caption + ' ' + $o.Version"))
    print(ps("'Power plan: ' + ((powercfg /getactivescheme) -replace '.*\\((.*)\\).*','$1')"))
    print(ps("Get-CimInstance Win32_DiskDrive | ForEach-Object { 'Disk: ' + $_.Model + ' ' + [math]::Round($_.Size/1GB) + ' GB' }"))


def speed(since, until):
    print(f"\n== scraping from {since} to {until} ==")
    db = sqlite3.connect(f"file:{os.path.join(ROOT, 'market.db')}?mode=ro", uri=True)
    crawls = db.execute(
        "SELECT id, channel, room, started_at, finished_at, shops_found, shops_logged, finished_all FROM crawls "
        "WHERE julianday(started_at) >= julianday(?) AND julianday(started_at) < julianday(?) AND finished_at IS NOT NULL "
        "ORDER BY julianday(started_at)", (since, until)).fetchall()
    if not crawls:
        print("no finished room crawls in that window")
        return
    secs = lambda a, b: (datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds()
    room_s = [secs(c[3], c[4]) for c in crawls if c[6]]
    span_h = secs(crawls[0][3], crawls[-1][4]) / 3600
    shops = sum(c[6] or 0 for c in crawls)
    print(f"room crawls: {len(crawls)} (channels {sorted({c[1] for c in crawls})}); shops logged: {shops}; "
          f"time from first to last: {span_h:.2f} h")
    print(f"per hour: {len(crawls) / span_h:.1f} rooms, {shops / span_h:.0f} shops (includes walking between rooms)")
    if room_s:
        print(f"seconds per room with shops (in the room only): median {statistics.median(room_s):.0f}, "
              f"mean {statistics.mean(room_s):.0f}")
    ids = [c[0] for c in crawls]
    q = ",".join("?" * len(ids))
    scans = db.execute(f"SELECT id, started_at, scanned_at, (SELECT COUNT(*) FROM listings l WHERE l.scan_id = scans.id) "
                       f"FROM scans WHERE crawl_id IN ({q}) AND started_at IS NOT NULL", ids).fetchall()
    per_shop = [secs(s[1], s[2]) for s in scans if s[1] and s[2]]
    items = [s[3] for s in scans]
    if per_shop:
        print(f"seconds per shop (open to saved): median {statistics.median(per_shop):.1f}, mean {statistics.mean(per_shop):.1f}; "
              f"items per shop: median {statistics.median(items):.0f}; shops with more than 6 items: "
              f"{sum(1 for n in items if n > 6)} of {len(items)}")
    tips = 0
    for c in crawls:
        day, hh = c[3][:10], c[3][11:19].replace(":", "")
        hh_end = c[4][11:19].replace(":", "")
        folder = os.path.join(ROOT, "captures", day, f"ch{c[1]}-fm{c[2]}", "tooltips")
        tips += sum(1 for f in glob.glob(os.path.join(folder, "*.png")) if hh <= os.path.basename(f)[:6] <= hh_end)
    print(f"tooltips hovered and saved: {tips} ({tips / max(1, len(scans)):.1f} per shop)")


def ocr_bench(n=30):
    print(f"\n== OCR speed (the CPU-heavy part): {n} saved tooltips, as the scraper reads them ==")
    import cv2
    import shop_reader as sr
    paths = sorted(glob.glob(os.path.join(ROOT, "captures", "*", "*", "tooltips", "*.png")))[-n:]
    if not paths:
        print("no saved tooltips to test on")
        return
    boxes = [cv2.imread(p) for p in paths]
    sr.read_tooltip_stats(boxes[0])   # warm up the engine
    t = time.perf_counter()
    for b in boxes:
        sr.read_tooltip_stats(b)
    one = (time.perf_counter() - t) / len(boxes)
    t = time.perf_counter()
    list(sr.STATS_POOL.map(sr.read_tooltip_stats, boxes))   # two at a time, as while scraping
    two = (time.perf_counter() - t) / len(boxes)
    print(f"OCR_THREADS {sr.OCR_THREADS['intra_op_num_threads']}: {one * 1000:.0f} ms per tooltip one at a time, "
          f"{two * 1000:.0f} ms each two at a time")


def main():
    ap = argparse.ArgumentParser()
    now = datetime.now().astimezone()
    ap.add_argument("--since", default=(now - timedelta(hours=12)).isoformat(timespec="seconds"))
    ap.add_argument("--until", default=now.isoformat(timespec="seconds"))
    ap.add_argument("--no-ocr", action="store_true", help="skip the OCR speed test")
    args = ap.parse_args()
    hardware()
    speed(args.since, args.until)
    if not args.no_ocr:
        ocr_bench()


if __name__ == "__main__":
    main()
