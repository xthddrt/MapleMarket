#!/bin/bash
# How this PC came back after a reboot: the automatic login, this shift's displays, the buyers' report timers, Claude without
# the app (owner, 2026-12-17: "lets set it up auto restart everything after a reboot"; "push the proper framework to github so
# other home and mini and work pc can reused it"). Reads only. The setup: linux/AFTER_REBOOT.md.
#   linux/after_reboot.sh      a line for each part; exit 1 when one isn't as it should be
# The displays start 90 s after the login, one that failed again at 5 min: look 6 minutes after it.
cd "$(dirname "$(readlink -f "$0")")/.." || exit 2
bad=0
ok() { echo "ok    $*"; }; no() { echo "NOT   $*"; bad=1; }; info() { echo "      $*"; }
unit() { systemctl --user show "$1" -p "$2" --value 2>/dev/null; }
on() { [ "$(systemctl --user is-enabled "$1" 2>/dev/null)" = enabled ] && [ "$(systemctl --user is-active "$1" 2>/dev/null)" = active ]; }

up=$(awk '/^btime / {print $2}' /proc/stat); login=$(systemctl show "user@$(id -u).service" -p ActiveEnterTimestamp --value --timestamp=unix); login=${login#@}
info "now $(date '+%F %T'); the PC up since $(date -d "@$up" '+%F %T'), logged in $(( login - up )) s later"
conf=$(ls /etc/gdm3/custom.conf /etc/gdm/custom.conf 2>/dev/null | head -1)
if grep -qiE '^ *AutomaticLoginEnable *= *true' "$conf" 2>/dev/null && grep -qE "^ *AutomaticLogin *= *$USER *$" "$conf"; then ok "automatic login is set"
else no "automatic login isn't set: after a reboot nothing starts until somebody logs in"; fi

if [ -z "$(unit mm-shift-follow.timer FragmentPath)" ]; then info "no shift timer on this PC (linux/shift_follow.sh --install)"
else
    if on mm-shift-follow.timer; then ok "the shift timer runs"; else no "the shift timer is off"; fi
    unit mm-shift-follow.timer TimersMonotonic | grep -q OnStartupUSec && ok "it looks right after a login too" ||
        no "it doesn't look right after a login (linux/shift_follow.sh GROUPS --install again; a drop-in with an empty OnCalendar= clears it)"
    groups=$(unit mm-shift-follow.service ExecStart | grep -oE 'argv\[\]=[^;]*' | grep -oE ' ([5-9]|1[0-9])(\+([5-9]|1[0-9]))*' | tr -d '\n')
    while read -r l; do
        case "$l" in
            :*" runs until "*) case "$l" in *"runner off"*|*"keeper off"*|*"sandbox off"*) no "$l" ;; *) ok "$l" ;; esac ;;
            :*) info "$l" ;;
        esac
    done < <(MM_MAIN=$PWD linux/shift_follow.sh $groups --status 2>/dev/null)
fi
for t in $(systemctl --user list-unit-files 'mm-buyer-report-*.timer' --no-legend 2>/dev/null | awk '{print $1}'); do
    if on "$t" && [ "$(unit "${t%.timer}.service" Result)" = success ]; then ok "$t"; else no "$t (linux/buyer_report_timers.sh N)"; fi
done

[ -z "$(unit mm-patch-check.path FragmentPath)" ] || { on mm-patch-check.path && ok "the patch check waits for a game update" || no "the patch check is off (patch_check.py --install)"; }

if [ -n "$(unit claude-session.service FragmentPath)" ]; then
    n=$(unit claude-session.service Environment | grep -oE 'MM_CLAUDE_NAME=[^ "]*' | cut -d= -f2)
    p=$(pgrep -f "/claude .*--remote-control $n-NA( |\$)" | while read -r p; do [ -f "$HOME/.claude/sessions/$p.json" ] && echo "$p"; done | head -1)
    if ! on claude-session.service || [ -z "$p" ]; then no "Claude without the app ($n-NA) doesn't run"
    elif grep -q '"bridgeSessionId"' "$HOME/.claude/sessions/$p.json"; then ok "Claude without the app ($n-NA) runs, reachable"
    else no "Claude without the app ($n-NA) runs, but nobody can reach it: its Remote Control isn't connected"; fi
elif [ "$(systemctl --user is-enabled claude-remote-control.service 2>/dev/null)" = disabled ]; then
    info "Claude without the app is switched off here (the app's session is this PC's -NA; HOME-1, owner 2026-12-21)"
elif [ -n "$(unit claude-remote-control.service FragmentPath)" ]; then
    if on claude-remote-control.service; then ok "Claude without the app runs (reachable or not: ListAgents on another PC)"; else no "Claude without the app doesn't run"; fi
    unit claude-remote-control.service ExecStart | grep -q net_wait.sh || no "its unit is an old one, without the wait for the network: copy it again (linux/AFTER_REBOOT.md)"
else info "no Claude without the app on this PC (linux/MINI_PC_MEMORY.md, step 3)"; fi

h=$(journalctl -k -b --no-pager -q 2>/dev/null | grep -iE "BERT: |hardware error" | head -2)
[ -z "$h" ] && ok "no hardware error logged at this start" || no "hardware error: $h"
f=$(systemctl --user --failed --no-legend --plain | awk '{print $1}' | tr '\n' ' '); [ -z "$f" ] && ok "no failed service" || no "failed: $f"
info "memory free: $(free -m | awk '/^Mem/ {print $7" of "$2" MB"}')"
exit $bad
