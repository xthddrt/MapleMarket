#!/bin/bash
# Two displays on this PC take turns on one Mysterium sign-in, 12 h each (owner, 2026-12-05, mini-1: "i will give you a new
# account which you will later cycle 12h between the two. they share the same mysterium vpn access"). One sign-in in two
# tunnels at once breaks both (linux/vpn_netns.sh take), so only one of the two runs at a time. At each turn the one running
# is stopped fully (its keeper, runner, upload, sandbox and X server), the sign-in moves to the other's tunnel, and the
# other's runner and keeper start. Everything else stays each display's own (walled off, linux/new_display.sh): its
# checkout, account, identity, tunnel and exit history.
#
#   linux/display_turns.sh A B                  the turn passes: from whichever of :A and :B holds the sign-in, to the other
#   linux/display_turns.sh A B --status         which one has the turn, what runs, the timer's next turn
#   linux/display_turns.sh A B --dry-run        what a turn would do; nothing changes
#   linux/display_turns.sh A B --install HH:MM  a systemd user timer: the turn passes at HH:MM and 12 h later, every day
#   linux/display_turns.sh A B --uninstall      that timer removed (the display running now keeps running)
#
# Paused: display_turns_off.txt in the PC's checkout (~/MapleMarket): the timer's turns do nothing (one by hand still
# passes). A PC that was off or logged out at a turn's time: no catch-up; the next turn on time.
# Log: logs/display_turns.log in the PC's checkout. Exit: 0 passed (or paused); 1 not passed (the log says why); 2 usage.
set -u
usage() { sed -n '8,13p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2; }
A=${1:-}; B=${2:-}; shift 2 2>/dev/null || usage
case "$A" in [5-9]|1[0-9]) ;; *) usage ;; esac
case "$B" in [5-9]|1[0-9]) ;; *) usage ;; esac
[ "$A" != "$B" ] || usage
MODE=turn DRY= TIMER= AT=
while [ $# -gt 0 ]; do
    case "$1" in
        --status) MODE=status; shift ;;
        --dry-run) DRY=1; shift ;;
        --timer) TIMER=1; shift ;;   # (the timer's own runs: the pause file honoured)
        --install) MODE=install AT=${2:-}; shift 2 2>/dev/null || usage ;;
        --uninstall) MODE=uninstall; shift ;;
        *) usage ;;
    esac
done
MAIN=$(realpath -m "${MM_MAIN:-$HOME/MapleMarket}")   # (the PC's own checkout: its log, its pause file, its sudo-allowed VPN script)
HERE=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
LOG=$MAIN/logs/display_turns.log
UNIT=mm-display-turns
KEEP_H=13   # (each keeper outlasts its 12 h turn; the next turn stops it)
ARGS=${MM_RUNNER_ARGS:---mover --channel 1-40 --next oldest --repeat}   # (as linux/keep_runner.sh's)
mkdir -p "$MAIN/logs"
say() { local l; l="$(date '+%F %T') $*"; echo "$l"; [ -n "$DRY" ] || echo "$l" >> "$LOG"; }
do_() { if [ -n "$DRY" ]; then echo "  would: $*"; else "$@"; fi; }
checkout() { python3 "$HERE/display_walls.py" checkout "$1" 2>/dev/null; }
VPNS=
vpn() {   # linux/vpn_netns.sh through sudo: whichever copy this PC's sudo allows (Mini-1 and Mini-2: only ~/MapleMarket's)
    if [ -z "$VPNS" ]; then
        local s; for s in "$MAIN/linux/vpn_netns.sh" "$HERE/vpn_netns.sh"; do
            [ -x "$s" ] && sudo -n "$s" signed_in "$A" >/dev/null 2>&1 && { VPNS=$s; break; }
        done
        [ -n "$VPNS" ] || return 2
    fi
    sudo -n "$VPNS" "$@"
}
holder() {   # the display whose tunnel holds the sign-in: A or B; "none" or "both" otherwise; "?" when sudo can't tell
    local a b; a=$(vpn signed_in "$A" 2>/dev/null) || { echo "?"; return; }; b=$(vpn signed_in "$B" 2>/dev/null) || { echo "?"; return; }
    case "$a$b" in yesno) echo "$A" ;; noyes) echo "$B" ;; nono) echo none ;; yesyes) echo both ;; *) echo "?" ;; esac
}
runner_in() {   # a runner (Python itself, not own_display.sh's shell around it) whose working folder is this checkout
    local p; for p in $(pgrep -f '^[^ ]*python[^ ]*( -[^ ]+)* ([^ ]*/)?task_runner\.py( |$)'); do
        [ "$(readlink "/proc/$p/cwd")" = "$1" ] && return 0
    done; return 1
}
keeper_in() { local p; for p in $(pgrep -f '^[^ ]*bash linux/keep_runner\.sh( |$)'); do [ "$(readlink "/proc/$p/cwd")" = "$1" ] && echo "$p"; done; }
uploader_in() { pgrep -f "^[^ ]*python[^ ]* $1/sync_client\.py" >/dev/null; }
sandbox_up() { local p; p=$(cat "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/maple-sandbox-$1/pid" 2>/dev/null) && kill -0 "$p" 2>/dev/null; }
scopes() { systemctl --user list-units --type=scope --no-legend --plain 2>/dev/null | awk -v p="$1" 'index($1, p) == 1 {print $1}'; }

COA=$(checkout "$A"); COB=$(checkout "$B")
[ -n "$COA" ] && [ -d "$COA" ] || { echo "no checkout for :$A (python3 linux/display_walls.py checkout $A)" >&2; exit 1; }
[ -n "$COB" ] && [ -d "$COB" ] || { echo "no checkout for :$B (python3 linux/display_walls.py checkout $B)" >&2; exit 1; }
co_of() { [ "$1" = "$A" ] && echo "$COA" || echo "$COB"; }

if [ "$MODE" = status ]; then
    h=$(holder)
    echo "the sign-in: $( case "$h" in none) echo "in neither tunnel" ;; both) echo "in both tunnels (breaks both)" ;; "?") echo "can't tell (sudo)" ;; *) echo "mm$h's: :$h has the turn" ;; esac)"
    for n in "$A" "$B"; do
        co=$(co_of "$n")
        printf ':%s  %s  runner %s, keeper %s, sandbox %s\n' "$n" "$co" "$(runner_in "$co" && echo up || echo off)" \
            "$( [ -n "$(keeper_in "$co")" ] && echo up || echo off)" "$(sandbox_up "$n" && echo up || echo off)"
    done
    [ -e "$MAIN/display_turns_off.txt" ] && echo "paused: $MAIN/display_turns_off.txt (the timer's turns do nothing)"
    systemctl --user list-timers "$UNIT.timer" --no-legend 2>/dev/null | awk 'NF {print "next turn (timer): " $1, $2, $3}'
    exit 0
fi

if [ "$MODE" = install ] || [ "$MODE" = uninstall ]; then
    D=$HOME/.config/systemd/user
    if [ "$MODE" = uninstall ]; then
        do_ systemctl --user disable --now "$UNIT.timer" 2>/dev/null
        do_ rm -f "$D/$UNIT.timer" "$D/$UNIT.service"
        do_ systemctl --user daemon-reload
        say "timer removed: :$A and :$B no longer take turns by themselves"
        exit 0
    fi
    [[ "$AT" =~ ^([01]?[0-9]|2[0-3]):([0-5][0-9])$ ]] || usage
    h1=$((10#${BASH_REMATCH[1]})); m=${BASH_REMATCH[2]}; h2=$(( (h1 + 12) % 24 ))
    if [ -n "$DRY" ]; then
        echo "  would: write $D/$UNIT.service and $D/$UNIT.timer (turns at $(printf '%02d:%s and %02d:%s' "$h1" "$m" "$h2" "$m")), enable the timer"
        exit 0
    fi
    mkdir -p "$D"
    cat > "$D/$UNIT.service" <<EOF
[Unit]
Description=MapleMarket: displays :$A and :$B take turns on one Mysterium sign-in (linux/display_turns.sh)

[Service]
Type=oneshot
ExecStart=$HERE/display_turns.sh $A $B --timer
TimeoutStartSec=900
EOF
    cat > "$D/$UNIT.timer" <<EOF
[Unit]
Description=MapleMarket: the turn between displays :$A and :$B passes every 12 h

[Timer]
OnCalendar=*-*-* $(printf '%02d' "$h1"):$m:00
OnCalendar=*-*-* $(printf '%02d' "$h2"):$m:00
Persistent=false

[Install]
WantedBy=timers.target
EOF
    systemctl --user daemon-reload && systemctl --user enable --now "$UNIT.timer" >/dev/null 2>&1 ||
        { say "the timer couldn't be enabled (systemctl --user status $UNIT.timer)"; exit 1; }
    say "timer installed: the turn between :$A and :$B passes at $(printf '%02d:%s and %02d:%s' "$h1" "$m" "$h2" "$m") every day"
    systemctl --user list-timers "$UNIT.timer" --no-legend | awk 'NF {print "next turn: " $1, $2, $3}'
    exit 0
fi

# -- a turn
if [ -n "$TIMER" ] && [ -e "$MAIN/display_turns_off.txt" ]; then
    say "turns paused ($MAIN/display_turns_off.txt): nothing done"
    exit 0
fi
exec 9>> "$MAIN/logs/display_turns.lock"
flock -n 9 || { say "another turn is passing now: nothing done"; exit 1; }
FROM=$(holder)
case "$FROM" in
    "$A") TO=$B ;;
    "$B") TO=$A ;;
    none) say "neither mm$A nor mm$B holds the Mysterium sign-in: nothing done (the owner: sudo linux/vpn_netns.sh auth $A)"; exit 1 ;;
    both) say "mm$A and mm$B both hold a sign-in: not one shared between them, nothing done"; exit 1 ;;
    *) say "can't tell which tunnel holds the sign-in (sudo -n linux/vpn_netns.sh signed_in didn't answer): nothing done"; exit 1 ;;
esac
CF=$(co_of "$FROM"); CT=$(co_of "$TO")
if runner_in "$CT" || sandbox_up "$TO"; then
    say ":$TO is running already (its runner or sandbox) without the sign-in: nothing done; stop it first"
    exit 1
fi
say "== the turn passes: :$FROM -> :$TO$( [ -n "$TIMER" ] && echo ' (timer)')$( [ -n "$DRY" ] && echo ' (dry run)')"

# -- 1. :FROM stopped fully: its keeper first (it would start the runner again), then the runner, its last upload, the
#    sandbox (the game, the launcher, Chrome) and its X server
[ -n "$DRY" ] || echo "$(date '+%F %T') display turns: :$FROM's turn ends, :$TO's begins: stopped on purpose" >> "$CF/logs/keep_runner_$FROM.log"
for u in $(scopes "mm$FROM-keeper-"); do do_ systemctl --user stop "$u"; done
for p in $(keeper_in "$CF"); do do_ kill "$p"; done
if runner_in "$CF"; then
    [ -n "$DRY" ] && echo "  would: stop :$FROM's runner (tools/stop_runner.py)" ||
        (cd "$CF" && DISPLAY=:$FROM timeout 120 .venv/bin/python tools/stop_runner.py 2>&1 | tail -1 | sed "s/^/  :$FROM: /")
fi
if [ -z "$DRY" ]; then
    for _ in $(seq 60); do uploader_in "$CF" || break; sleep 2; done   # (its last readings uploaded, as after any stop)
    uploader_in "$CF" && say "  :$FROM's uploader still running after 2 min: going on"
    runner_in "$CF" && { say ":$FROM's runner didn't stop: nothing more done, the sign-in stays in mm$FROM"; exit 1; }
fi
do_ bash -c "cd '$CF' && DISPLAY=:$FROM linux/sandbox.sh --stop >/dev/null 2>&1"
do_ pkill -TERM -u "$(id -u)" -f "^Xwayland :$FROM( |\$)"
for u in $(scopes "mm$FROM-"); do do_ systemctl --user stop "$u"; done
if [ -z "$DRY" ]; then
    sleep 2
    sandbox_up "$FROM" && { say ":$FROM's sandbox didn't stop: nothing more done, the sign-in stays in mm$FROM"; exit 1; }
    say "  :$FROM stopped (keeper, runner, sandbox, X server)"
fi

# -- 2. the sign-in to mm<TO> (mm<FROM>'s tunnel taken down first; each tunnel keeps its own exit history)
if [ -n "$DRY" ]; then echo "  would: sudo linux/vpn_netns.sh take $TO $FROM"
else
    out=$(vpn take "$TO" "$FROM" 2>&1); rc=$?
    say "  $(tail -1 <<< "$out")"
    [ $rc = 0 ] && [ "$(vpn signed_in "$TO" 2>/dev/null)" = yes ] ||
        { say "the sign-in didn't move to mm$TO (exit $rc): :$TO not started; :$FROM is stopped"; exit 1; }
fi

# -- 3. :TO's runner, then its keeper (the runner's log says who started it: not one of the keeper's unplanned restarts on
#    the PCs tab)
#    (9>&-: not this turn's lock; the runner and keeper inherited it and held it for their whole turn, so the next turn
#    found "another turn is passing now", mini-1 2026-12-05 11:39)
t=$(date +%H%M%S)
[ -n "$DRY" ] || echo "=== $(date '+%F %T') display turns: :$TO's turn begins" >> "$CT/logs/own_display_run.log"
do_ systemd-run --user --scope -q --unit="mm$TO-runner-turn$t" bash -c \
    "cd '$CT' && MM_STARTED_BY='12 h turn' MM_DISPLAY=:$TO setsid nohup linux/own_display.sh .venv/bin/python task_runner.py $ARGS >> logs/own_display_run.log 2>&1 < /dev/null & disown" 9>&-
[ -n "$DRY" ] || sleep 3
do_ systemd-run --user --scope -q --unit="mm$TO-keeper-turn$t" bash -c \
    "cd '$CT' && MM_DISPLAY=:$TO setsid nohup linux/keep_runner.sh $KEEP_H >/dev/null 2>&1 </dev/null & disown" 9>&-
if [ -z "$DRY" ]; then
    # (the runner's Python comes after own_display.sh's pull, X server and sandbox with its VPN connect: ~11 s on mini-1)
    for _ in $(seq 60); do runner_in "$CT" && break; sleep 2; done
    runner_in "$CT" && [ -n "$(keeper_in "$CT")" ] && say "  :$TO started (runner and keeper, $KEEP_H h): its turn" ||
        { say "  :$TO's runner or keeper didn't start ($CT/logs/own_display_run.log)"; exit 1; }
fi
exit 0
