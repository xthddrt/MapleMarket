#!/bin/bash
# The buyer/seller displays' report timers kept over a reboot (owner, 2026-12-17: "lets set it up auto restart everything
# after a reboot"): mm-buyer-report-N.timer, buyer_report.py every 2 minutes from display N's checkout, as a unit file in
# ~/.config/systemd/user, enabled, in the place of the one made with systemd-run (gone at each reboot and made again by hand).
# The runner's own report at a sale or a buy (buyer_report.kick) starts the same service. Run again: the files written anew.
#
#   linux/buyer_report_timers.sh N [N ...]             (HOME-2: 8 9 11)
#   linux/buyer_report_timers.sh N [N ...] --uninstall
set -u
HERE=$(cd "$(dirname "$(readlink -f "$0")")" && pwd); D=$HOME/.config/systemd/user; NS=(); OFF=
for a in "$@"; do case "$a" in --uninstall) OFF=1 ;; [5-9]|1[0-9]) NS+=("$a") ;; *) sed -n '8,9p' "$0" >&2; exit 2 ;; esac; done
[ ${#NS[@]} -gt 0 ] || { sed -n '8,9p' "$0" >&2; exit 2; }
mkdir -p "$D"; rc=0
for n in "${NS[@]}"; do
    u=mm-buyer-report-$n
    if [ -n "$OFF" ]; then systemctl --user disable --now "$u.timer" 2>/dev/null; rm -f "$D/$u.timer" "$D/$u.service"; echo ":$n's timer removed"; continue; fi
    co=$(python3 "$HERE/display_walls.py" checkout "$n" 2>/dev/null)
    [ -n "$co" ] && [ -f "$co/buyer_report.py" ] || { echo "no checkout with buyer_report.py for :$n" >&2; rc=1; continue; }
    # (systemd-run's own, and the path units of 2026-12-12 that the runner's kick replaced: a unit of /run hides a file here)
    systemctl --user stop "$u.timer" "mm-buyer-kick-$n.path" 2>/dev/null
    systemctl --user reset-failed "mm-buyer-kick-$n.path" "mm-buyer-kick-$n.service" "$u.service" 2>/dev/null
    cat > "$D/$u.service" <<EOF
[Unit]
Description=MapleMarket: :$n's buys and sales to the website's Buyers tab (buyer_report.py)

[Service]
Type=exec
WorkingDirectory=$co
ExecStart=$co/.venv/bin/python buyer_report.py
MemoryMax=800M
EOF
    cat > "$D/$u.timer" <<EOF
[Unit]
Description=MapleMarket: :$n's buyer report every 2 minutes

[Timer]
OnCalendar=*:0/2

[Install]
WantedBy=timers.target
EOF
done
systemctl --user daemon-reload
[ -n "$OFF" ] && exit 0
for n in "${NS[@]}"; do
    [ -f "$D/mm-buyer-report-$n.timer" ] || continue
    systemctl --user enable --now "mm-buyer-report-$n.timer" 2>/dev/null && echo ":$n's report timer on, kept over a reboot" || { echo ":$n's timer didn't start" >&2; rc=1; }
done
exit $rc
