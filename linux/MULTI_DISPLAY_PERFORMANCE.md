# Two game displays on one small PC: what helped

work-1 (Core i3-1115G4, 2 cores / 4 threads, 7.6 GB RAM), 2026-12-03, two displays (:5 and :6), each a game, its
runner and its uploader. The owner's question: what makes them not lag.

## Before and after (both games up)

|                                  | 14:19, before                  | 16:17, after                         |
|----------------------------------|--------------------------------|--------------------------------------|
| load average                     | 15                             | 6                                    |
| CPU pressure (`/proc/pressure/cpu` some) | 58% (1.8% idle)        | 30%                                  |
| swap used                        | 8.4 GB, 6.3 GB of it on disk   | 5.5 GB, 2.2 GB on disk               |
| memory stalls (`/proc/pressure/memory` full) | ~9%, peaks 16%     | ~5%                                  |

At 14:19 the scraping game on :6 had 1.66 of its 1.72 GB in swap: every look at the screen paged it back from disk,
which is the lag the owner saw. The Claude desktop app stalled on swap the same way and restarted at 15:55 (its log:
"main process blocked for 1177ms", no out-of-memory kill).

## Where the memory goes (RAM + swap)

| what                                              | each                 |
|---------------------------------------------------|----------------------|
| a game (MapleStory.exe)                           | 1.5 - 1.7 GB         |
| its Nexon overlay (NxOverlay/DwarfAxe.exe, a Chromium) | ~0.55 GB         |
| its anti-cheat (grap-core64)                      | ~0.15 GB             |
| a runner (task_runner.py) + its uploader          | ~0.4 GB              |
| a Nexon launcher left open                        | ~1.0 GB (7 processes)|
| a sign-in Chrome left open                        | ~1.0 GB              |
| the Claude desktop app (window, app, one Claude Code session) | 1.4 - 1.6 GB |

## What worked

1. **No Nexon launcher left open once the game runs** (~1 GB each). The runner quits it after PLAY; a launcher opened
   by hand, by a script or by `own_display.sh linux/nexon-launcher` for a sign-in stays until a runner next logs in or
   starts a pass. Find one per display:
   `for p in $(pgrep -f 'nexon_client\.exe'); do tr '\0' '\n' < /proc/$p/environ | grep '^DISPLAY='; done | sort | uniq -c`
   and quit it the runner's way: `cd <its checkout> && DISPLAY=:N MM_DISPLAY=:N MM_NESTED=1 .venv/bin/python -c
   "import account_recover_mac as a; a.close_launcher(print)"` (the game keeps running).
2. **No sign-in Chrome left open** (~1 GB): the runner closes it after Google hands back to the launcher
   (`account_recover_mac.close_signin_browser`); after a sign-in by hand, close it the same way.
3. **Compressed swap (zram) from 25% to 50% of RAM** (the owner's sudo): `sudo linux/zram.sh --apply` (a short
   stall while it empties). It held 2.5 GB in 1.0 GB of RAM (zstd); disk swap went from 6.3 to 2.2 GB. More than 50%
   takes RAM from the games and CPU for compressing: not done.
4. **The Claude desktop app restarted after days up, idle sessions archived**: the app's window held ~1.6 GB after
   15 days (it grows with a long conversation); an idle Claude Code session holds 0.1 - 0.4 GB until archived. A
   fresh session for a long job is lighter than one very long conversation. A PC without the app: "mini-1" below, step 3.
5. **OCR threads 4 -> 2** on each display (`"ocr_threads": 2` in its `config.local.json`, read at the runner's
   start): the runner's OCR no longer takes all 4 threads from the two games; a room is read a little slower (not
   measured).
6. **One new-to-fm run a display** (9115420): a run stopped by its PID left its stage playing, and the next run's stage
   joined it: two fights pressing keys over each other and twice the CPU.
7. **Nexon's overlay closed once the game is in** (~0.55 GB a game; owner, 2026-12-10): `overlay.py`, called by the
   login each time it finds the game in.

## mini-1 (Linux-A), 2026-12-12: toward two scrapers on 8 GB

Each step tested on its own, scraping checked after it. How to do them: `linux/MINI_PC_MEMORY.md`.
Core i5-6500T (4 cores), 7.8 GB RAM, Intel HD 530 (no memory of its own: the game's textures are in the 7.8 GB), a 4 GB
swap file, no zram. One display (:5) scraping throughout.

One scraper display, measured (cgroup `mm5-runner-*` and the processes in it):

| what                                    | memory                                      |
|-----------------------------------------|---------------------------------------------|
| the game (MapleStory.exe), its own      | 1.75 GB                                     |
| the game's textures (GPU, `/proc/<pid>/fdinfo` drm-resident) | 0.82 GB                |
| the game's data files mapped (.wz)      | 0.8 GB (cache: the kernel can drop it)      |
| runner + uploader + packet proxy        | 0.26 + 0.20 + 0.01 GB                       |
| anti-cheat, Wine's helpers, Xwayland    | ~0.25 GB                                    |
| **a display, all of it**                | **~3.7 GB** (two: ~7.4 GB)                  |

Inside a display nothing else runs once the game is in: no launcher, no sign-in Chrome, no overlay.

| step | what | free RAM (MemAvailable) | swap used |
|------|------|-------------------------|-----------|
| 0 | baseline | 2,237 MB | 3,039 MB |
| 1+2 | desktop extras off and the desktop's Chrome closed (`linux/memtrim.sh --apply --close-chrome`) | 2,811 MB (+574) | 2,321 MB (-718) |
| 3 | the Claude desktop app replaced by Claude Code under Remote Control (`linux/claude-remote-control.service`) | the app: ~1.3 GB RAM + 0.6 GB swap (its chat window alone 0.68 GB after 15 days up); the service: 0.2 GB (cgroup), its two processes 0.11 + 0.21 GB | |

Step 3: what does the work is the same Claude Code either way. Tested 2026-12-12: the service's session got a message from
another session and replied, and shows in the phone app.

Step 1+2: the desktop Chrome (open since 12-05) held 0.89 GB in RAM and 0.47 GB in swap; the rest (calendar and
address services, file indexer, update pop-ups, desktop icons, device watchers) 0.1-0.3 GB. Scraping went on
unbroken ("(server data)" reads the minute after).

linux-B, 2026-12-12 09:00, the extras alone (`memtrim.sh --apply`; the Claude app and the desktop Chrome still open):
+31 MB free RAM, -82 MB swap; they were mostly in swap already. Most of a desktop's memory is the Claude app (0.76 GB
RAM + 0.26 swap) and the desktop Chrome (0.59 + 0.30), plus GPU buffers: the i915 buffers (`Shmem` in /proc/meminfo,
counted in "cache" but not droppable) were 1.21 GB there against 0.96 GB on mini-1 without both, and gnome-shell's own
780 MB against 86 MB (drm-resident in /proc/PID/fdinfo; buffers shared between processes count in each).

linux-B, 2026-12-12 09:26, compressed swap (`sudo linux/zram.sh --apply`: zstd, 50%, priority 100 over the 4 GB swap
file, swappiness 100, page-cluster 0; it had none). With one game scraping nothing moves: swapping was ~0 before and
after, and the 1.8 GB already in the swap file stays there until used. The test came at 09:36, a game restart after a
GPU hang (the launcher, the sign-in's Chrome and the game loading at once): zram took 1.74 GB of pages in 0.81 GB of
RAM (2.2:1, 4:1 once settled) and the swap file went from 1.83 to 1.35 GB; the CPU was 85% busy for about two minutes,
the restart's own load. Rooms read again at 09:39, the same pace as before.

## linux-B (i5-6500T, 4 cores), 2026-12-12: the runner's own CPU

Eight commits, the scraping the same: four that do the same work faster (the window's place in 2 X requests, the shop
window's and CHARACTER INFO's whole-screen searches at half size first, the sync client's id check in SQLite, zram.sh's
`vm.compaction_proactiveness=0`) and four cuts (a room's start checks only after a click or pause, the rush looking every
0.05 s instead of nonstop, the fade every 0.04 s with no screenshots while dark, set_minimap's last look reused).
`tools/display_cpu.py` on :6, main before them against all of them, 10 minutes each, the monitor off in both:

| % of one core       | before | after |
|---------------------|--------|-------|
| runner              | 27.4   | 12.6  |
| sync client         | 12.6   | 6.6   |
| Xwayland            | 9.4    | 6.3   |
| game, Wine, anti-cheat | ~69 | ~72   |
| the display         | 117.8  | 97.6  |
| CPU seconds a room  | 8.3    | 6.5   |

Rooms per 10 minutes 85 and 90; in ~980 rooms over the evening's windows 0 shops not opened, 0 portal failures, 0
tracebacks. Alone (monitor on): the rush pacing took the runner from 26.7 to 18.1, the room start to 24.2; the fade and
minimap cuts too small to see alone. Fewer screenshots also cost Xwayland less. The monitor off took gnome-shell from
11-12% of a core to 0.

## Mini-2's GPU hangs (linux-B), 2026-12-28

The kernel's record of a hang: 21 kept (one of 2026-12-21, 20 of 2026-12-28), 17 could be read, all 17 the same job: a
screenshot, the GPU copying the display's whole picture into normal memory. In 20 of the 21 it's the first of the GPU's three
blocks that is stuck. Of 3,102 hangs since 2026-11-26, 3,095 were in the programs that make those copies (Xwayland 3,079,
GNOME's remote desktop 16). After its third hang the kernel gives that Xwayland no GPU any more: black until the keeper
restarts the display.

| two games on Mini-2 | hangs an hour |
|---|---|
| 12-26, 12:00 to 20:00 (1 ms switching, the driver's default) | 13 |
| 12-27, 12:00 to 20:00 (the same) | 16 |
| 12-28, 12:00 to 20:00, the switching off (`linux/i915-timeslice.service`) | 10 |

- Fewer with the switching off, not gone: the same two displays and hours, 105 and 132 hangs before, 79 after; display restarts
  34 and 43 before, 24 after. One day against two, and the runners took the tidied code (346) the same day, so not proven. The
  rooms read were the same: 7,125 and 6,978 before, 7,150 after. Kept on the owner's word (OWNER_DECISIONS 347).
- Not the cause: the switching itself (the copies stick without it too), the memory (mini-1 has the same single 8 GB stick), the
  timeout (up to 335 a day at 5 s, 146 at 640 ms), the Claude app or Chrome (neither open).
- mini-1, the same GPU, driver and settings with two games all day: 27 in a month. What differs: the BIOS (02.25 on Mini-2, 02.22
  on mini-1; HP has 02.49), the GPU chip itself.
- Not tried: the GPU at one steady speed (`gt_min_freq_mhz` and `gt_max_freq_mhz`), its sleep (RC6) off, the newer BIOS.
- Fewer screenshots (2026-12-30, on trial on Mini-2 only): a scraper took ~17 a second, ~86 a room, about half of them to watch
  the fades of leaving and entering a room. `"packet_fades": true` in a display's `config.local.json` follows those by the
  packets instead (`room_mover.PACKET_FADES`); the packets not readable: the screenshots as before. Whether it cuts the hangs
  isn't measured yet.
- Count: `journalctl -k -o short-iso | grep "GPU HANG"`.

## What did not

- **A frame-rate cap** (`DXVK_FRAME_RATE=30` in the sandbox): the game at its login screen went from 39% to 37% of a
  core. Its CPU is Wine's thread pool (~20%), DXVK's frame thread (~16%), its main thread (~9%) and Wine's sound mixer
  (~6%), not drawing. Reverted. Again while crawling on linux-B (2026-12-12): DXVK's limit busy-waits under Wine (its
  frame thread 24% of a core at 30 fps), so the display took 116% of a core at 60 fps and 107% at 30 against 98%
  uncapped; vsync (`DXVK_CONFIG="d3d9.presentInterval = 1; dxgi.syncInterval = 1"`) blocks instead and took 97%: the
  game draws only ~46-54 frames a second by itself.
- **Capping Claude's memory** (a cgroup `MemoryHigh`): not applied. It would push Claude into swap, which is what
  made it stall and restart.
- **Turning the Nexon overlay off by a setting** (~0.55 GB a game): no setting for it in the launcher's or the game's
  files, and changing the game's files risks its anti-cheat. Closed after each game start instead ("What worked", 7).

## Not tried yet

- Wine's sound off in each prefix (its mixer thread, ~6% of a core a game).
- More RAM: two displays on 8 GB swap whatever else is done; 16 GB would not.

## Checking a PC

    free -h; swapon --show; cat /proc/pressure/memory    # memory "full" over ~5% (avg300): swapping hard
    linux/zram.sh                                         # compressed swap: its setting and how much it holds
    grep -H ocr_threads ~/MapleMarket*/config.local.json  # 2 on a 4-thread CPU with two games
    linux/memtrim.sh                                      # the desktop's extras: each one off
    .venv/bin/python tools/display_cpu.py 6 --label before   # :6's CPU and scraping, 10 min; then --compare
