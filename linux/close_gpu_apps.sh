#!/bin/bash
# Closes the Claude desktop app and the owner's Google Chrome on a Mini or the WORK PC while 2 or more game displays run.
#
# Owner, 2026-12-20: "if Claude desktop app or any Google chrome browsers are active on any mini-pc or any work-pc and
# there's 2 scrapers, you close them within 5minutes. and quit them." Why: the HD 530 Minis' GPU hangs (all in Xwayland)
# were worst on the two Minis that ran the Claude desktop app with 2 games (Mini-2 up to 335 a day, Mini-8 up to 71).
#
# Never closed:
#   - a display's own Chrome (its --user-data-dir is ~/.config/google-chrome-maple*, or it runs inside the display's
#     sandbox: another pid or network namespace);
#   - the Claude desktop app while it holds this PC's Claude session (a `claude remote-control` under it): logged instead.
#
#   linux/close_gpu_apps.sh            check once (what the timer runs)
#   linux/close_gpu_apps.sh --dry      say what it would close, close nothing
#   linux/close_gpu_apps.sh --install  a user timer that checks every 2 minutes
#   linux/close_gpu_apps.sh --remove   take the timer away
# MM_GPU_APPS_MIN (default 2): game displays from which it closes. MM_GPU_APPS_UNDER=PID (the tests): only apps under PID. Log: ~/MapleMarket/logs/close_gpu_apps.log
set -u
HERE=$(cd "$(dirname "$0")/.." && pwd)
LOG=${MM_GPU_APPS_LOG:-$HERE/logs/close_gpu_apps.log}
MIN=${MM_GPU_APPS_MIN:-2}
PROC=${MM_PROC:-/proc}
UNIT=mm-close-gpu-apps

case "${1:-}" in
--install)
    d=$HOME/.config/systemd/user; mkdir -p "$d"
    cat > "$d/$UNIT.service" <<EOF
[Unit]
Description=Close the Claude desktop app and Google Chrome while 2 game displays run (owner, 2026-12-20)
[Service]
Type=oneshot
ExecStart=$HERE/linux/close_gpu_apps.sh
EOF
    cat > "$d/$UNIT.timer" <<EOF
[Unit]
Description=Every 2 minutes: $UNIT
[Timer]
OnBootSec=2min
OnUnitActiveSec=2min
AccuracySec=15s
[Install]
WantedBy=timers.target
EOF
    systemctl --user daemon-reload && systemctl --user enable --now "$UNIT.timer" && echo "installed: $UNIT.timer (every 2 min)"
    exit ;;
--remove)
    systemctl --user disable --now "$UNIT.timer" 2>/dev/null
    rm -f "$HOME/.config/systemd/user/$UNIT."{service,timer}; systemctl --user daemon-reload; echo "removed: $UNIT.timer"
    exit ;;
esac
DRY=0; [ "${1:-}" = --dry ] && DRY=1

log() { mkdir -p "$(dirname "$LOG")"; echo "$(date '+%F %T') $*" | tee -a "$LOG"; }
ns() { readlink "$PROC/$1/ns/$2" 2>/dev/null; }
# One look at every process (pid, parent, command line); the checks below read only this.
PS=$(ps -eo pid=,ppid=,args= 2>/dev/null)
ppid_of() { awk -v p="$1" '$1==p{print $2; exit}' <<< "$PS"; }

# The game displays that run: an Xwayland :N started with -geometry (the desktop's own :0 is -rootless).
games=$(awk '($3=="Xwayland"||$3=="/usr/bin/Xwayland") && $4 ~ /^:[0-9]+$/ && / -geometry /' <<< "$PS" | wc -l)
[ "$games" -ge "$MIN" ] || exit 0

SELF_PID=$(ns self pid); SELF_NET=$(ns self net)
under() {  # under PID ANCESTOR: is ANCESTOR PID's parent, grandparent, ...?
    local p=$1 i=0
    while [ -n "$p" ] && [ "$p" -gt 1 ] && [ $i -lt 64 ]; do [ "$p" = "$2" ] && return 0; p=$(ppid_of "$p"); i=$((i+1)); done
    return 1
}
close() {  # close NAME PID...: TERM, then KILL whatever is left after 10 s
    local what=$1; shift
    if [ $DRY = 1 ]; then log "would close $what (pid $*), $games game displays"; return; fi
    log "closing $what (pid $*): $games game displays run (owner's rule, 2026-12-20)"
    kill -TERM "$@" 2>/dev/null
    for _ in 1 2 3 4 5 6 7 8 9 10; do local left=0; for p in "$@"; do [ -e "$PROC/$p" ] && left=1; done; [ $left = 0 ] && return; sleep 1; done
    kill -KILL "$@" 2>/dev/null; log "  $what didn't quit in 10 s: killed"
}

mine() { [ -z "${MM_GPU_APPS_UNDER:-}" ] || under "$1" "$MM_GPU_APPS_UNDER"; }

# The Claude desktop app: its main process (no --type=, the helpers follow it).
for p in $(awk '$3 ~ /\/claude-desktop\/claude-desktop$/ && !/ --type=/{print $1}' <<< "$PS"); do
    mine "$p" || continue
    held=""
    for q in $(awk '/claude remote-control/{print $1}' <<< "$PS"); do under "$q" "$p" && held=$q; done
    if [ -n "$held" ]; then log "kept the Claude desktop app (pid $p): it holds this PC's Claude session (pid $held)"; continue; fi
    close "the Claude desktop app" "$p"
done

# Google Chrome outside the displays: the browser process (no --type=) in this PC's own namespaces.
for p in $(awk '($3=="/opt/google/chrome/chrome" || $3 ~ /\/google-chrome(-stable)?$/) && !/ --type=/ && !/google-chrome-maple/{print $1}' <<< "$PS"); do
    mine "$p" || continue
    [ "$(ns "$p" pid)" = "$SELF_PID" ] && [ "$(ns "$p" net)" = "$SELF_NET" ] || continue
    close "Google Chrome" "$p"
done
exit 0
