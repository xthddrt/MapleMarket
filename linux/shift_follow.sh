#!/bin/bash
# This PC's displays follow the server's shifts (owner, 2026-12-07: "every 12 hours at say 8PM to 8AM regina Time you have
# one set act as runner scraper. then at the 12h mark you swap it fully for the other set"; the three buyer/seller
# accounts: "each takes 12h shift ... they stagger by 6 hours"; the automation: "Server schedule"). A timer asks the server
# every 2 minutes (/api/shift, central_server.shift_plan) which of this PC's displays run now. One whose shift is over is
# stopped fully (its keeper, runner, upload, sandbox, X server and tunnel); then one whose shift began is started (its runner and
# keeper), its tunnel first given the Mysterium sign-in of a stopped display of its group when it holds none (one sign-in
# in two tunnels at once breaks both: linux/vpn_netns.sh take).
#
#   linux/shift_follow.sh GROUP [GROUP ...]             one look now
#   linux/shift_follow.sh GROUP [GROUP ...] --status    what the server says for each display, what runs, the sign-ins
#   linux/shift_follow.sh GROUP [GROUP ...] --dry-run   what a look would do; nothing changes
#   linux/shift_follow.sh GROUP [GROUP ...] --install   a systemd user timer: a look every 2 minutes
#   linux/shift_follow.sh --uninstall                   that timer removed (what runs keeps running)
#
# GROUP: displays that pass one Mysterium sign-in between them, joined by "+" (5+7); a display with a sign-in of its own
# alone (9). HOME-1: 5+7 6+9 10+11. A Mini on its 16 h shifts (central_server.MINI_ROTATIONS): its three displays one
# group, 5+6+7, two sign-ins among them (owner, 2026-12-12: "3 waylands ... two running at any one point in time"): at each
# 8 h turn the one stopped passes its sign-in to the one starting. A sign-in never moves between groups.
#
# Left alone: a display with shift_hold.txt in its checkout (the owner signing in on it, a test); every display while
# shift_follow_off.txt is in the PC's checkout (~/MapleMarket; a look by hand still goes); a display the server names no
# shift for; all of them when the server doesn't answer or its shifts aren't switched on (what runs keeps running).
# One off, one on, in the same look: every display whose shift is over is stopped first, a buyer/seller as a scraper (its
# keeper, its runner ended at once by tools/stop_runner.py, the game, the sandbox and its X server), then the ones whose
# shift began are started (owner, 2026-12-14: "it should be swapped. one off one on" and "you don't need to do the whole
# log out click button. you can just exit out and quit the entire wayland and application"; until then a buyer/seller
# was given 10 minutes to close its store, log out and click the game shut, and nothing started meanwhile, so with this
# PC's look every 15 minutes each handover waited a quarter hour: 04:00, 12:00 and 20:00 on 12-14). Nothing is started
# while a display that should be down didn't stop (memory for one more game, and its sign-in may be needed). A display is
# started once a shift: one that is down again (stopped by hand, crashed past its keeper) stays down; but a reboot or a new
# login ended every display, so one started before it is started again (owner, 2026-12-17: "lets set it up auto restart
# everything after a reboot"; until then its shift_follow.startedN had to be removed by hand after each of HOME-2's three
# crashes, 12-11 to 12-14). The timer looks 90 s and 5 min after the login too. A PC comes back by itself only with
# automatic login on (/etc/gdm3/custom.conf): the displays are windows of the desktop.
# Runner arguments: a scraper's MM_RUNNER_ARGS (default as linux/keep_runner.sh's), a buyer/seller's MM_BUYER_ARGS
# (default --orders-only); --install keeps the ones set then.
# Setting a PC up (its Claude, on the owner's word): git pull in ~/MapleMarket; the old 12 h turn timer off, if on
# (linux/display_turns.sh A B --uninstall); the groups from which tunnels hold a sign-in (--status shows each); --dry-run
# read through; --install. A buyer/seller's runner must be on the code with the shifts first (traders.py, online.py).
# Log: logs/shift_follow.log in the PC's checkout. Exit: 0 done (or nothing to do); 1 something didn't stop or start; 2 usage.
set -u
usage() { sed -n '10,17p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2; }
NS=(); declare -A GROUP; MODE=look DRY= TIMER=
while [ $# -gt 0 ]; do
    case "$1" in
        --status) MODE=status ;;
        --dry-run) DRY=1 ;;
        --timer) TIMER=1 ;;   # (the timer's own looks: the pause file honoured)
        --install) MODE=install ;;
        --uninstall) MODE=uninstall ;;
        *) [[ "$1" =~ ^([5-9]|1[0-9])(\+([5-9]|1[0-9]))*$ ]] || usage
           for n in ${1//+/ }; do [ -z "${GROUP[$n]:-}" ] || usage; NS+=("$n"); GROUP[$n]=${1//+/ }; done ;;
    esac
    shift
done
[ ${#NS[@]} -gt 0 ] || [ "$MODE" = uninstall ] || usage
MAIN=$(realpath -m "${MM_MAIN:-$HOME/MapleMarket}")   # (the PC's own checkout: its log, its pause file, its sudo-allowed VPN script)
HERE=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
LOG=$MAIN/logs/shift_follow.log
UNIT=mm-shift-follow
KEEP_H=17      # (each keeper outlasts its shift, 12 h or a Mini's 16 h; the shift's end stops it)
SCRAPER_ARGS=${MM_RUNNER_ARGS:---mover --channel 1-40 --next oldest --repeat}
BUYER_ARGS=${MM_BUYER_ARGS:---orders-only}
mkdir -p "$MAIN/logs"
say() { local l; l="$(date '+%F %T') $*"; echo "$l"; [ -n "$DRY" ] || echo "$l" >> "$LOG"; }
note() {   # a line that would repeat every look: logged when it changes ($1: what it is about)
    local f="$MAIN/logs/shift_follow.$1.note"
    [ "$(cat "$f" 2>/dev/null)" = "$2" ] && { echo "$2"; return; }
    say "$2"; [ -n "$DRY" ] || echo "$2" > "$f"
}
do_() { if [ -n "$DRY" ]; then echo "  would: $*"; else "$@"; fi; }
checkout() { python3 "$HERE/display_walls.py" checkout "$1" 2>/dev/null; }
VPNS=
vpn() {   # linux/vpn_netns.sh through sudo: whichever copy this PC's sudo allows (as linux/display_turns.sh)
    if [ -z "$VPNS" ]; then
        local s; for s in "$MAIN/linux/vpn_netns.sh" "$HERE/vpn_netns.sh"; do
            [ -x "$s" ] && sudo -n "$s" signed_in "${NS[0]}" >/dev/null 2>&1 && { VPNS=$s; break; }
        done
        [ -n "$VPNS" ] || return 2
    fi
    sudo -n "$VPNS" "$@"
}
runner_in() {   # a runner (Python itself) whose working folder is this checkout
    local p; for p in $(pgrep -f '^[^ ]*python[^ ]*( -[^ ]+)* ([^ ]*/)?task_runner\.py( |$)'); do
        [ "$(readlink "/proc/$p/cwd")" = "$1" ] && return 0
    done; return 1
}
# (a keeper started by its full path too, /home/main/MapleMarket-7/linux/keep_runner.sh, as the user services of
#  memory's keeper-start note: HOME-2 2026-12-10, :7's such keeper was missed, outlived each stop and started :7's runner
#  again a minute later, so :7 opened and closed every 2 minutes all night; owner: "why is wayland 7 constantly starting
#  and closing")
keeper_in() { local p; for p in $(pgrep -f '^[^ ]*bash ([^ ]*/)?linux/keep_runner\.sh( |$)'); do [ "$(readlink "/proc/$p/cwd")" = "$1" ] && echo "$p"; done; }
uploader_in() { pgrep -f "^[^ ]*python[^ ]* $1/sync_client\.py" >/dev/null; }
sandbox_up() { local p; p=$(cat "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/maple-sandbox-$1/pid" 2>/dev/null) && kill -0 "$p" 2>/dev/null; }
scopes() { systemctl --user list-units --type=scope,service --no-legend --plain 2>/dev/null | awk -v p="$1" 'index($1, p) == 1 {print $1}'; }   # (services too: a keeper started with systemd-run --user without --scope)
up_in() { runner_in "$2" || sandbox_up "$1" || [ -n "$(keeper_in "$2")" ]; }   # anything of display $1 (checkout $2) up
login_at() {   # when this login's user manager began (epoch): no display outlives it. The PC's own start when it doesn't say
    local t; t=$(systemctl show "user@$(id -u).service" -p ActiveEnterTimestamp --value --timestamp=unix 2>/dev/null); t=${t#@}
    [[ "$t" =~ ^[0-9]+$ ]] || t=$(awk '/^btime / {print $2}' /proc/stat); echo "${t:-0}"
}
desktop_up() {   # the desktop the displays are windows of (linux/own_display.sh), waited for: a look right after a login
    local s=${WAYLAND_DISPLAY:-wayland-0}; [[ "$s" = /* ]] || s=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/$s
    for _ in $(seq 60); do [ -S "$s" ] && return 0; sleep 2; done; return 1
}
home_line() { [ "$(python3 "$1/home_line.py" "$1/config.local.json" 2>/dev/null)" = home ]; }   # checkout $1 a buyer/seller on
    # this PC's own line (home_line.py, as linux/sandbox.sh decides): no tunnel, so no sign-in to check or tunnel to take down
    # (HOME-2's three trader displays have none: mm9 and mm11 never signed in; owner, 2026-12-13, 16 h trader shifts)

if [ "$MODE" = uninstall ]; then
    D=$HOME/.config/systemd/user
    do_ systemctl --user disable --now "$UNIT.timer" 2>/dev/null
    do_ rm -f "$D/$UNIT.timer" "$D/$UNIT.service"
    do_ systemctl --user daemon-reload
    say "timer removed: this PC's displays no longer follow the server's shifts"
    exit 0
fi

declare -A CO
for n in "${NS[@]}"; do
    CO[$n]=$(checkout "$n")
    [ -n "${CO[$n]}" ] && [ -d "${CO[$n]}" ] || { echo "no checkout for :$n (python3 linux/display_walls.py checkout $n)" >&2; exit 1; }
done

if [ "$MODE" = install ]; then
    D=$HOME/.config/systemd/user
    groups=$(for n in "${NS[@]}"; do echo "${GROUP[$n]// /+}"; done | awk '!seen[$0]++' | tr '\n' ' ')
    systemctl --user is-active -q mm-display-turns.timer 2>/dev/null &&
        { echo "the old 12 h turn timer is still on (two timers would fight over the displays): linux/display_turns.sh A B --uninstall first" >&2; exit 1; }
    if [ -n "$DRY" ]; then echo "  would: write $D/$UNIT.service and $D/$UNIT.timer (a look every 2 minutes: $groups), enable the timer"; exit 0; fi
    mkdir -p "$D"
    cat > "$D/$UNIT.service" <<EOF
[Unit]
Description=MapleMarket: this PC's displays follow the server's shifts (linux/shift_follow.sh)

[Service]
Type=oneshot
Environment="MM_RUNNER_ARGS=$SCRAPER_ARGS" "MM_BUYER_ARGS=$BUYER_ARGS" "MM_MAIN=$MAIN"
ExecStart=$HERE/shift_follow.sh $groups--timer
TimeoutStartSec=900
EOF
    cat > "$D/$UNIT.timer" <<EOF
[Unit]
Description=MapleMarket: a look at the server's shifts every 2 minutes

[Timer]
OnCalendar=*:0/2
OnStartupSec=90
OnStartupSec=5min
Persistent=false

[Install]
WantedBy=timers.target
EOF
    systemctl --user daemon-reload && systemctl --user enable --now "$UNIT.timer" >/dev/null 2>&1 ||
        { say "the timer couldn't be enabled (systemctl --user status $UNIT.timer)"; exit 1; }
    say "timer installed: a look every 2 minutes for $groups"
    exit 0
fi

# -- the server's word: a line a display: N machine kind run since (epoch) until (epoch); run 1, 0 or - (no shift for it)
plan() {
    (cd "${CO[${NS[0]}]}" && .venv/bin/python - "$@" <<'EOF'
import calendar, json, sys, time, urllib.parse
import account_block, sync_client
rows, blocked, clean = [], [], []
for a in sys.argv[1:]:
    n, co = a.split("=", 1)
    rows.append((n, json.load(open(co + "/config.local.json", encoding="utf-8")).get("machine") or ""))
    # (the account Nexon blocked for good: the server takes the display off the PCs tab and out of the turns by itself; owner,
    #  2026-12-22. A mark that can't be read, or a block for a time: said neither way)
    mark = account_block.current(co)
    if rows[-1][1] and (mark is None or mark.get("kind") == "permanently"):
        (blocked if mark else clean).append(rows[-1][1])
q = {"machines": ",".join(m for _, m in rows if m), "blocked": ",".join(blocked), "clean": ",".join(clean)}
got = sync_client.get(sync_client.load_config(), "/api/shift?" + urllib.parse.urlencode(q), timeout=20)["displays"]
ep = lambda ts: calendar.timegm(time.strptime(ts, "%Y-%m-%dT%H:%M:%SZ")) if ts else 0
for n, m in rows:
    d = got.get(m) or {}
    print(n, m or "-", d.get("kind") or "-", {True: 1, False: 0}.get(d.get("run"), "-"), ep(d.get("since")), ep(d.get("until")))
EOF
    )
}
# (MM_SHIFT_PLAN: a file of such lines in the server's place, for a dry run or a test)
PLAN=$( [ -n "${MM_SHIFT_PLAN:-}" ] && cat "$MM_SHIFT_PLAN" || plan $(for n in "${NS[@]}"; do echo "$n=${CO[$n]}"; done) 2>/dev/null) && [ -n "$PLAN" ] ||
    { note server "the server gave no shifts (out of reach, or an older one): every display left as it is"; exit 0; }
rm -f "$MAIN/logs/shift_follow.server.note"

if [ "$MODE" = status ]; then
    while read -r n machine kind run _ until; do
        co=${CO[$n]}
        printf ':%s  %-18s %-8s %-22s runner %s, keeper %s, sandbox %s, sign-in %s%s\n' "$n" "$machine" "$kind" \
            "$(case "$run" in 1) echo "runs until $(date -d "@$until" +%H:%M)" ;; 0) [ "$until" = 0 ] && echo "no turns (blocked)" || echo "rests until $(date -d "@$until" +%H:%M)" ;; *) echo "no shift (left alone)" ;; esac)" \
            "$(runner_in "$co" && echo up || echo off)" "$( [ -n "$(keeper_in "$co")" ] && echo up || echo off)" \
            "$(sandbox_up "$n" && echo up || echo off)" "$(vpn signed_in "$n" 2>/dev/null || echo "?")" \
            "$( [ -e "$co/shift_hold.txt" ] && echo ", HELD (shift_hold.txt)")"
    done <<< "$PLAN"
    [ -e "$MAIN/shift_follow_off.txt" ] && echo "paused: $MAIN/shift_follow_off.txt (the timer's looks do nothing)"
    systemctl --user list-timers "$UNIT.timer" --no-legend 2>/dev/null | awk 'NF {print "next look (timer): " $1, $2, $3}'
    exit 0
fi

if [ -n "$TIMER" ] && [ -e "$MAIN/shift_follow_off.txt" ]; then
    echo "paused ($MAIN/shift_follow_off.txt): nothing done"
    exit 0
fi
exec 9>> "$MAIN/logs/shift_follow.lock"
flock -n 9 || { echo "another look is going now: nothing done"; exit 0; }

stop_display() {   # $1 N, $2 its checkout: its keeper first (it would start the runner again), the runner, its last upload,
    local n=$1 co=$2 u p   # the sandbox (the game, the launcher, Chrome) and its X server. 1: something of it still runs
    say "== :$n stops: its shift is over$( [ -n "$DRY" ] && echo ' (dry run)')"
    [ -n "$DRY" ] || echo "$(date '+%F %T') shifts: :$n's shift is over: stopped on purpose" >> "$co/logs/keep_runner_$n.log"
    for u in $(scopes "mm$n-keeper-"); do do_ systemctl --user stop "$u"; done
    for p in $(keeper_in "$co"); do do_ kill "$p"; done
    if runner_in "$co"; then
        [ -n "$DRY" ] && echo "  would: stop :$n's runner (tools/stop_runner.py)" ||
            (cd "$co" && DISPLAY=:$n timeout 120 .venv/bin/python tools/stop_runner.py 2>&1 | tail -1 | sed "s/^/  :$n: /")
    fi
    if [ -z "$DRY" ]; then
        for _ in $(seq 60); do uploader_in "$co" || break; sleep 2; done   # (its last readings uploaded, as after any stop)
        uploader_in "$co" && say "  :$n's uploader still running after 2 min: going on"
        runner_in "$co" && { say ":$n's runner didn't stop: its sandbox left up"; return 1; }
    fi
    do_ bash -c "cd '$co' && DISPLAY=:$n linux/sandbox.sh --stop >/dev/null 2>&1"
    do_ pkill -TERM -u "$(id -u)" -f "^Xwayland :$n( |\$)"
    for u in $(scopes "mm$n-"); do do_ systemctl --user stop "$u"; done
    if [ -z "$DRY" ]; then
        sleep 2
        sandbox_up "$n" && { say ":$n's sandbox didn't stop"; return 1; }
        say "  :$n stopped (keeper, runner, sandbox, X server)"
    fi
    # (its tunnel down, its sign-in kept: the sandbox connects it again at the next start. Owner: at most 2 tunnels
    #  connected on a PC, an idle one taken down, OWNER_DECISIONS 93; HOME-2 2026-12-10: a stop left mm7 up beside two)
    if home_line "$co"; then :
    elif [ -n "$DRY" ]; then echo "  would: sudo linux/vpn_netns.sh down $n keep (its sign-in and exit IP stay)"
    elif vpn down "$n" keep >/dev/null 2>&1; then say "  mm$n's tunnel down (its sign-in and exit IP stay)"
    else say "  mm$n's tunnel not taken down (sudo -n linux/vpn_netns.sh down $n keep didn't go)"; fi
    return 0
}

start_display() {   # $1 N, $2 its checkout, $3 its kind: its runner, then its keeper (the runner's log says who started it:
    local n=$1 co=$2 args=$SCRAPER_ARGS t   # not one of the keeper's unplanned restarts on the PCs tab). 1: didn't start
    [ "$3" = buyer ] && args=$BUYER_ARGS
    t=$(date +%H%M%S)
    say "== :$n starts: its shift began$( [ -n "$DRY" ] && echo ' (dry run)')"
    [ -n "$DRY" ] || echo "=== $(date '+%F %T') shifts: :$n's shift begins" >> "$co/logs/own_display_run.log"
    # (9>&-: not this look's lock, which the runner and keeper would hold for their whole shift: linux/display_turns.sh)
    do_ systemd-run --user --scope -q --unit="mm$n-runner-shift$t" bash -c \
        "cd '$co' && MM_STARTED_BY='shift' MM_DISPLAY=:$n setsid nohup linux/own_display.sh .venv/bin/python task_runner.py $args >> logs/own_display_run.log 2>&1 < /dev/null & disown" 9>&-
    [ -n "$DRY" ] || sleep 3
    do_ systemd-run --user --scope -q --unit="mm$n-keeper-shift$t" bash -c \
        "cd '$co' && MM_RUNNER_ARGS='$args' MM_DISPLAY=:$n setsid nohup linux/keep_runner.sh $KEEP_H >/dev/null 2>&1 </dev/null & disown" 9>&-
    [ -n "$DRY" ] && return 0
    for _ in $(seq 60); do runner_in "$co" && break; sleep 2; done   # (after own_display.sh's pull, X server, sandbox, VPN)
    runner_in "$co" && [ -n "$(keeper_in "$co")" ] && { say "  :$n started (runner and keeper, $KEEP_H h)"; return 0; }
    say "  :$n's runner or keeper didn't start ($co/logs/own_display_run.log)"; return 1
}

report_plans() {   # this PC's tunnels to the PCs tab after a stop or start (vpn_plans.py, as linux/sandbox.sh at each start; owner,
    # 2026-12-12: "the mysterium vpn thing we need to have better coordination ... upgrade the pc tab so it accurately
    # reflects this logic": a stopped display's tunnel goes down, which no start reported)
    [ -n "$changed" ] && [ -z "$DRY" ] || return 0
    ( cd "${CO[${NS[0]}]}" && timeout 90 python3 vpn_plans.py report >> "$MAIN/logs/vpn_plans.log" 2>&1 & )
}

# -- 1. the displays whose shift is over
rc=0 failed= changed=
while read -r n machine kind run since _ <&3; do
    co=${CO[$n]}
    [ "$run" = 0 ] && [ ! -e "$co/shift_hold.txt" ] && up_in "$n" "$co" || continue
    changed=1   # (a buyer/seller too, at once: its runner's own store close, logout and game close not waited for)
    stop_display "$n" "$co" || { rc=1; failed=1; }
done 3<<< "$PLAN"   # (fd 3: what a stop or start runs mustn't read the plan from stdin)
[ -z "$failed" ] || { echo "a display that should be down didn't stop: nothing started this look"; report_plans; exit $rc; }

# -- 2. the displays whose shift began
while read -r n machine kind run since _ <&3; do
    co=${CO[$n]}
    [ "$run" = 1 ] && [ ! -e "$co/shift_hold.txt" ] || continue
    # (a runner or keeper up: running. A sandbox alone, no runner or keeper, is an owner's sign-in left up: started, the
    #  runner takes that sandbox over. Owner, 2026-12-20, :7 left down after a sign-in: "when i say run it just happen immediatley")
    { runner_in "$co" || [ -n "$(keeper_in "$co")" ]; } && continue
    # (started once a shift: one down again since, stopped by hand, crashed past its keeper or blocked, stays down)
    f="$MAIN/logs/shift_follow.started$n"   # (written before this login: a reboot ended it, so it's started again)
    [ "$(cat "$f" 2>/dev/null)" = "$since" ] && [ "$(stat -c %Y "$f")" -ge "$(login_at)" ] &&
        { note "down$n" ":$n was started for this shift and is down again: left as it is (start it by hand, or rm $f)"; continue; }
    [ -n "$DRY" ] || desktop_up || { note desktop "the desktop isn't up: no display started (they are its windows)"; rc=1; break; }
    if home_line "$co"; then s=yes
    else s=$(vpn signed_in "$n" 2>/dev/null) || { note "vpn$n" ":$n should run, but sudo -n linux/vpn_netns.sh signed_in didn't answer: not started"; rc=1; continue; }; fi
    if [ "$s" != yes ]; then   # (its group's sign-in: in the tunnel of one that is down and should be)
        from=
        for m in ${GROUP[$n]}; do
            # (not a held one's: shift_hold.txt leaves it and its sign-in alone; owner, 2026-12-18: "just keep it with 1
            #  runner for now", Mini-2's :10 held with no account while :7 would have taken its sign-in at 04:00)
            # (or one the server names no shift for yet, down: a new display that took a stopped one's sign-in for its build,
            #  linux/new_display.sh borrow_sign_in; owner, 2026-12-27: "you shift the 2 mysterium VPN across displays")
            [ "$m" != "$n" ] && [ ! -e "${CO[$m]}/shift_hold.txt" ] && grep -q "^$m [^ ]* [^ ]* [0-] " <<< "$PLAN" && ! up_in "$m" "${CO[$m]}" &&
                [ "$(vpn signed_in "$m" 2>/dev/null)" = yes ] && { from=$m; break; }
        done
        [ -n "$from" ] || { note "vpn$n" ":$n should run, but mm$n holds no Mysterium sign-in and no stopped display of its group (${GROUP[$n]}) has one: not started (the owner: sudo linux/vpn_netns.sh auth $n)"; rc=1; continue; }
        if [ -n "$DRY" ]; then echo "  would: sudo linux/vpn_netns.sh take $n $from"
        else
            out=$(vpn take "$n" "$from" 2>&1); trc=$?
            say "  $(tail -1 <<< "$out")"
            [ $trc = 0 ] && [ "$(vpn signed_in "$n" 2>/dev/null)" = yes ] ||
                { say "the sign-in didn't move from mm$from to mm$n (exit $trc): :$n not started"; rc=1; continue; }
        fi
    fi
    rm -f "$MAIN/logs/shift_follow.vpn$n.note" "$MAIN/logs/shift_follow.down$n.note" "$MAIN/logs/shift_follow.desktop.note"
    [ -n "$DRY" ] || echo "$since" > "$f"
    changed=1
    start_display "$n" "$co" "$kind" || rc=1
done 3<<< "$PLAN"
report_plans
exit $rc
