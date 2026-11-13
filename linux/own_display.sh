#!/bin/bash
# Runs a command (the scraper, or monitor-filter's live loop) with the game on an X display of its own, so the owner
# can use the PC meanwhile (owner, 2026-11-12: "the entire computer is unavailable to me").
#
#   linux/own_display.sh .venv/bin/python task_runner.py --mover ...
#
# The display: a rootful Xwayland window on the desktop, "Xwayland on :5" (GPU-accelerated: the game's Vulkan draws
# there). The game, the launcher and the sign-in Chrome open inside it; the scraper's clicks, keys and screenshots stay
# inside it, and a window over it on the desktop doesn't stop them. Don't click inside it while the scraper runs.
#
# Set up with it:
#  * MM_NESTED=1: game_io/linux.py gives back the X focus the desktop takes when the owner clicks another app (no
#    pause), and raises a window it brings forward (no window manager on the display).
#  * MM_CHROME_DIR: a Chrome data folder of its own for the sign-in, on this display (a Chrome open on the desktop
#    would otherwise take Google's page). Sign it in once by hand, in this window: a copy of a signed-in profile is
#    signed out by Google (2026-11-12 13:47) and puts a hold on new sign-ins.
#  * Wine's browser in the prefix (HKCU\Software\Wine\WineBrowser) is linux/xdg-open: on this display web pages go to
#    that Chrome; anywhere else to the real xdg-open, so runs on the desktop are unchanged.
#  * linux/nexon-launcher draws the launcher's page without the GPU and with Chromium's occlusion check off here.
cd "$(dirname "$0")/.." || exit 1
MM=$PWD
NESTED=${MM_DISPLAY:-:5}   # (another scraper on the same PC: MM_DISPLAY=:6 from its own checkout, with its own
    # config.local.json and wine_prefix; linux/xdg-open and linux/nexon-launcher tell :5-:9 apart by DISPLAY alone, as
    # the launcher runs under sudo, which drops every other variable)
display_up() {
    DISPLAY=$NESTED xdpyinfo >/dev/null 2>&1 && return
    # (apart from the command, so it outlives a restart; -ac: no X cookie, unix socket only; 1440 x 900: room under the
    # 1366 x 768 game wherever Wine puts it: at 1400 x 820 it once sat at y 62, its bottom cut off, 2026-11-12 14:40)
    # Xephyr (MM_XEPHYR=1): an ordinary window on the desktop that never asks to come to the front, whatever the game,
    # the launcher and Chrome do inside, and keeps its own focus (owner, 2026-11-12 18:40: the Xwayland window "pops up
    # above me" at every relaunch). It has no DRI3: the game's Vulkan presents through Mesa's software path
    # (MESA_VK_WSI_DEBUG=sw, set again by linux/nexon-launcher past sudo), the launcher draws without the GPU already.
    if [ "${MM_XEPHYR:-}" = 1 ]; then
        setsid Xephyr "$NESTED" -screen 1440x900 -br -ac -glamor -title "MapleStory display $NESTED" \
            >>logs/xwayland.log 2>&1 < /dev/null &
    else
        WAYLAND_DISPLAY=${WAYLAND_DISPLAY:-wayland-0} setsid Xwayland "$NESTED" -geometry 1440x900 -decorate -ac \
            >>logs/xwayland.log 2>&1 < /dev/null &
    fi
    for _ in $(seq 20); do DISPLAY=$NESTED xdpyinfo >/dev/null 2>&1 && break; sleep 0.5; done
}
display_up
# Kept up while the command runs: its window closed on the desktop ends the display and every game in it (14:20,
# 18:13), and nothing brought it back; reopened within 5 s (the scraper's next sign-in starts the game again)
( while sleep 5; do
      DISPLAY=$NESTED xdpyinfo >/dev/null 2>&1 || { echo "$(date '+%F %T') $NESTED was gone: opened again" >>logs/xwayland.log; display_up; }
  done ) &
KEEPER=$!
trap 'kill $KEEPER 2>/dev/null' EXIT
PREFIX=$(python3 -c "import json,os;print(os.path.expanduser(json.load(open('config.local.json')).get('wine_prefix','~/.wine')))")
WINEPREFIX=$PREFIX wine reg add 'HKCU\Software\Wine\WineBrowser' /v Browsers /d "$MM/linux/xdg-open,xdg-open" /f \
    >/dev/null 2>&1
CHROME=$HOME/.config/google-chrome-maple; [ "$NESTED" = ":5" ] || CHROME=$CHROME-${NESTED#:}   # (as linux/xdg-open)
export DISPLAY=$NESTED MM_NESTED=1 MM_CHROME_DIR=${MM_CHROME_DIR:-$CHROME}
[ "${MM_XEPHYR:-}" = 1 ] && export MESA_VK_WSI_DEBUG=sw
# (a frozen client, disconnected but still drawing, only comes back by restarting it (owner, 2026-11-12): restarted
#  when needed unless that was done in the last 5 min, not 30: both clients froze in a network drop at 15:12, and the
#  scrapers stopped "for the owner" instead)
export MM_RESTART_GUARD_MIN=${MM_RESTART_GUARD_MIN:-5}
unset WAYLAND_DISPLAY   # (the scraper and Wine would otherwise treat it as the desktop session)
"$@"   # (not exec: the keeper above stops with it)
