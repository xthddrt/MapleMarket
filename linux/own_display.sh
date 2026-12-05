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
# The newest main first (linux/pull_main.sh; owner, 2026-11-27); a pull that brings a new version of this script runs it
before=$(git rev-parse HEAD 2>/dev/null)
linux/pull_main.sh "$NESTED"
[ -z "$before" ] || git diff --quiet "$before" HEAD -- linux/own_display.sh || exec env MM_NO_PULL=1 "$MM/linux/own_display.sh" "$@"
# (an account Nexon blocked: no display, sandbox, VPN or game for it; account_block.py, owner 2026-12-05. Only its own
#  "blocked" answer stops here: a python that can't run says nothing about the account)
.venv/bin/python account_block.py check; [ $? -eq 3 ] && exit 3
# (the account's own screen size, linux/sandbox_identity.py screen; owner, 2026-12-05: "everything we did in terms of unique wayland
#  sandbox to be saved and implemented each time we create a brand new wayland". Started at it, so a window the desktop restores
#  comes back to it, not to 1440x900; the sandbox's start sets it too, with xrandr)
GEOM=$(python3 "$MM/linux/sandbox_identity.py" screen "$HOME/.config/maple-sandbox-${NESTED#:}" \
    "$(python3 -c "import json; print(json.load(open('config.local.json')).get('google_account') or '')" 2>/dev/null)" 2>/dev/null)
[[ "$GEOM" =~ ^[0-9]{3,4}x[0-9]{3,4}$ ]] || GEOM=1440x900
display_up() {
    DISPLAY=$NESTED xdpyinfo >/dev/null 2>&1 && return
    # (apart from the command, so it outlives a restart; -ac: no X cookie, unix socket only; 1440 x 900 at least: room under the
    # 1366 x 768 game wherever Wine puts it: at 1400 x 820 it once sat at y 62, its bottom cut off, 2026-11-12 14:40)
    # -noreset: without it the server resets whenever its last X client leaves (between two games: every xdpyinfo,
    # xwininfo or scraper check), and each reset closes the desktop window and opens a new one, which GNOME puts on
    # top with the focus: the window "popping up" over the owner several times per restart (2026-11-12 19:11, traced
    # with WAYLAND_DEBUG). The desktop's own Xwayland runs with -noreset too.
    WAYLAND_DISPLAY=${WAYLAND_DISPLAY:-wayland-0} setsid Xwayland "$NESTED" -geometry "$GEOM" -decorate -ac -noreset \
        >>logs/xwayland.log 2>&1 < /dev/null &
    for _ in $(seq 20); do DISPLAY=$NESTED xdpyinfo >/dev/null 2>&1 && break; sleep 0.5; done
}
display_up
# Kept up while the command runs: its window closed on the desktop ends the display and every game in it (14:20,
# 18:13), and nothing brought it back; reopened within 5 s (the scraper's next sign-in starts the game again)
# (Wine's windows keep their contents while covered: the launcher came back white and redrew slowly, 2026-11-23; and
#  white where Chrome's sign-in had covered it, 2026-12-03). Detached, one per display, ending with the display, not with
#  this command: a launcher started by itself (own_display.sh linux/nexon-launcher returns at once) had none.
bstore_up() { setsid "$MM/.venv/bin/python" "$MM/linux/backing_store.py" "$NESTED" >/dev/null 2>&1 < /dev/null & }
bstore_up
# Grown back when the desktop shrank the display below the game's room (1366 x 768 and Wine's frame: 1374 x 800): to its own size,
# else 1440x900, and the game's window back to 1366 x 768 (mini-7 :6, 2026-12-05: a 1920x1080 display on a 1920x1080 monitor
# came back from a KVM switch at 1390x749, the game's window at 1366x727, and the login's channel clicks missed for 2 min)
too_small() { local d; d=$(DISPLAY=$NESTED xdpyinfo 2>/dev/null | awk '/dimensions:/ {print $2; exit}')
              [[ "$d" =~ ^([0-9]+)x([0-9]+)$ ]] && { [ "${BASH_REMATCH[1]}" -lt 1374 ] || [ "${BASH_REMATCH[2]}" -lt 800 ]; }; }
grow_back() {
    too_small || return 0
    [ $(( $(date +%s) - ${GREW_AT:-0} )) -ge 60 ] || return 0   # (once a minute at most: one the desktop won't let grow isn't
    GREW_AT=$(date +%s)                                         #  logged every 5 s)
    local s was; was=$(DISPLAY=$NESTED xdpyinfo 2>/dev/null | awk '/dimensions:/ {print $2; exit}')
    for s in "$GEOM" 1440x900; do
        DISPLAY=$NESTED xrandr -s "$s" >/dev/null 2>&1; sleep 2
        too_small || break
    done
    echo "$(date '+%F %T') $NESTED was $was, too small for the game: now $(DISPLAY=$NESTED xdpyinfo 2>/dev/null |
        awk '/dimensions:/ {print $2; exit}')" >>logs/xwayland.log
    local w; for w in $(DISPLAY=$NESTED xdotool search --class maplestory.exe 2>/dev/null); do
        DISPLAY=$NESTED xwininfo -id "$w" 2>/dev/null | awk '/Width:/ {w=$2} /Height:/ {h=$2} END {exit !(w == 1366 && h > 0 && h < 768)}' &&
            DISPLAY=$NESTED xdotool windowsize "$w" 1366 768 2>/dev/null
    done
}
( while sleep 5; do
      DISPLAY=$NESTED xdpyinfo >/dev/null 2>&1 ||
          { echo "$(date '+%F %T') $NESTED was gone: opened again" >>logs/xwayland.log; display_up; bstore_up; }
      grow_back
  done ) &
KEEPER=$!
trap 'kill $KEEPER 2>/dev/null' EXIT
# (the command's restart of the display, account_recover_mac.restart_everything, waits for this watch to open it again
#  only while it runs; with none it opens the display itself at once)
export MM_DISPLAY_KEEPER=$KEEPER
PREFIX=$(python3 -c "import json,os;print(os.path.expanduser(json.load(open('config.local.json')).get('wine_prefix','~/.wine')))")
# (on the game's display: run with the desktop's DISPLAY, a prefix not yet running started its background programs
#  there, and a Google sign-in page later opened on the owner's desktop, 2026-11-12 19:12:57)
# The display's Wine and sign-in Chrome run walled in (linux/sandbox.sh; owner, 2026-11-16): the reg add starts it,
# linux/nexon-launcher and the scraper's sign-in Chrome go there through MM_SANDBOX. MM_NO_SANDBOX=1: as before, for
# monitor-filter's block loop, whose kf-launcher starts Wine through sudo, outside (stop the sandbox first: --stop).
if [ -z "${MM_NO_SANDBOX:-}" ]; then
    export MM_SANDBOX=$MM/linux/sandbox.sh
    DISPLAY=$NESTED "$MM_SANDBOX" wine reg add 'HKCU\Software\Wine\WineBrowser' /v Browsers /d "$MM/linux/xdg-open,xdg-open" /f \
        >/dev/null
else
    DISPLAY=$NESTED WINEPREFIX=$PREFIX wine reg add 'HKCU\Software\Wine\WineBrowser' /v Browsers /d "$MM/linux/xdg-open,xdg-open" /f \
        >/dev/null 2>&1
fi
CHROME=$HOME/.config/google-chrome-maple; [ "$NESTED" = ":5" ] || CHROME=$CHROME-${NESTED#:}   # (as linux/xdg-open)
export DISPLAY=$NESTED MM_NESTED=1 MM_CHROME_DIR=${MM_CHROME_DIR:-$CHROME}
# (a frozen client, disconnected but still drawing, only comes back by restarting it (owner, 2026-11-12): restarted
#  when needed unless that was done in the last 5 min, not 30: both clients froze in a network drop at 15:12, and the
#  scrapers stopped "for the owner" instead)
export MM_RESTART_GUARD_MIN=${MM_RESTART_GUARD_MIN:-5}
# (the launcher's first window after the sandbox starts: over 2 min on linux-B, Intel HD 530, 2026-11-27 08:11-08:15,
#  where the 30 s default restarted everything twice and then waited 30 min "for maintenance")
export MM_LAUNCHER_WAIT_S=${MM_LAUNCHER_WAIT_S:-180}
unset WAYLAND_DISPLAY   # (the scraper and Wine would otherwise treat it as the desktop session)
"$@"   # (not exec: the keeper above stops with it)
