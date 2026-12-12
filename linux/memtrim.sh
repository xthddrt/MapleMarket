#!/bin/bash
# The desktop's extras off, for memory (owner, 2026-12-12, mini-1: "if i were to cut everything that currently uses
# memory that doesn't need to run and minimize the memory use of each wayland, i know i can have two scrapers running in
# parallel"; then "for each change can you save it into the github as setup guideline or code"). A game PC runs no
# calendar, file indexer, update pop-ups, desktop icons, phone/camera watchers or a desktop browser left open; the game
# displays don't use any of them. Measured on mini-1 (8 GB): steps 1 and 2 below gave 0.57 GB more free RAM and 0.72 GB
# less swap (linux/MULTI_DISPLAY_PERFORMANCE.md, "mini-1").
#
#   linux/memtrim.sh                      what is on now (read-only)
#   linux/memtrim.sh --apply              the desktop extras off, now and from the next login (user-level, no sudo)
#   linux/memtrim.sh --apply --close-chrome   also the desktop's own Chrome closed (never a display's sandboxed one); only
#                                         on a PC where nobody browses on the desktop
#   linux/memtrim.sh --undo               everything --apply did, back on
#   linux/memtrim.sh --check              exit 0 when every extra is off, else each one still on and exit 1 (read-only)
#
# The default on every game PC (owner, 2026-12-12, linux-B: "switch off all the gnome extras and have that as a default
# setting of todo in the set up guide. as well as codify it"): linux/new_display.sh runs --apply when it builds a display,
# and linux/setup_own_display.sh shows a TODO while any extra is on. The desktop's Chrome stays each PC's own choice.
# System services (printing, modem, network discovery, firmware updates, crash reports; ~50 MB) need the owner's sudo:
#   sudo systemctl disable --now cups cups-browsed ModemManager avahi-daemon fwupd kerneloops
# Inside a display the runner already closes what the game doesn't need once it is in: the Nexon launcher, the sign-in's
# Chrome (account_recover_mac) and Nexon's overlay (overlay.py).
set -u
MODE=status CHROME=
for a in "$@"; do
    case "$a" in
        --apply) MODE=apply ;; --undo) MODE=undo ;; --check) MODE=check ;; --close-chrome) CHROME=1 ;;
        *) sed -n '9,14p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2 ;;
    esac
done
AUTOSTART=(org.gnome.Evolution-alarm-notify update-notifier tracker-miner-fs-3 snap-userd-autostart)
SERVICES=(tracker-miner-fs-3 evolution-addressbook-factory evolution-calendar-factory evolution-source-registry
          gvfs-afc-volume-monitor gvfs-goa-volume-monitor gvfs-gphoto2-volume-monitor gvfs-mtp-volume-monitor
          snap.snapd-desktop-integration.snapd-desktop-integration update-notifier-release)
EXTENSIONS=(ding@rastersoft.com)   # (the desktop icons: a gjs process of its own)
PROCS='(^|/)(evolution-alarm-notify|update-notifier|update-manager|check-new-release-gtk)( |$)'
A=$HOME/.config/autostart
mark="(off: linux/memtrim.sh)"

desktop_chrome() {   # the desktop's own Chrome: its first process, not in a display's sandbox (an mm<N>- scope)
    local p; for p in $(pgrep -u "$(id -u)" -x chrome); do
        [ "$(tr '\0' ' ' < "/proc/$p/cmdline" 2>/dev/null)" = "/opt/google/chrome/chrome " ] || continue
        grep -q '/mm[0-9]*-' "/proc/$p/cgroup" 2>/dev/null || echo "$p"
    done
}

if [ "$MODE" = status ]; then
    for f in "${AUTOSTART[@]}"; do
        printf '%-42s %s\n' "autostart $f" "$(grep -qs "^Hidden=true" "$A/$f.desktop" && echo off || echo on)"; done
    for u in "${SERVICES[@]}"; do
        printf '%-42s %s, %s\n' "${u:0:42}" "$(e=$(systemctl --user is-enabled "$u.service" 2>/dev/null); echo "${e:-absent}")" \
            "$(systemctl --user is-active "$u.service" 2>/dev/null)"; done
    for e in "${EXTENSIONS[@]}"; do
        printf '%-42s %s\n' "extension $e" "$(gnome-extensions list --enabled 2>/dev/null | grep -qx "$e" && echo on || echo off)"; done
    printf '%-42s %s\n' "desktop Chrome" "$( [ -n "$(desktop_chrome)" ] && echo "open (pid $(desktop_chrome | tr '\n' ' '))" || echo closed)"
    printf '%-42s %s\n' "pop-up processes" "$(pgrep -fc -- "$PROCS" || true)"
    exit 0
fi

if [ "$MODE" = check ]; then   # (linux/setup_own_display.sh's TODO; what --apply would turn off, and only what is there)
    on=()
    for f in "${AUTOSTART[@]}"; do
        [ -e "/etc/xdg/autostart/$f.desktop" ] && ! grep -qs "^Hidden=true" "$A/$f.desktop" && on+=("autostart $f"); done
    for u in "${SERVICES[@]}"; do
        [ "$(systemctl --user show "$u.service" -p LoadState --value 2>/dev/null)" = loaded ] && on+=("$u"); done
    for e in "${EXTENSIONS[@]}"; do
        gnome-extensions list --enabled 2>/dev/null | grep -qx "$e" && on+=("extension $e"); done
    [ ${#on[@]} -eq 0 ] && exit 0
    printf '%s\n' "${on[@]}"; exit 1
fi

if [ "$MODE" = undo ]; then
    for f in "${AUTOSTART[@]}"; do grep -qs -- "$mark" "$A/$f.desktop" && rm -f "$A/$f.desktop" && echo "autostart $f: back"; done
    for u in "${SERVICES[@]}"; do
        [ "$(systemctl --user is-enabled "$u.service" 2>/dev/null)" = masked ] && systemctl --user unmask "$u.service" && echo "$u: unmasked"
    done
    for e in "${EXTENSIONS[@]}"; do gnome-extensions enable "$e" 2>/dev/null && echo "extension $e: on"; done
    echo "back on from the next login (or start them now: systemctl --user start <service>); Chrome: open it again by hand"
    exit 0
fi

mkdir -p "$A"
for f in "${AUTOSTART[@]}"; do
    [ -e "/etc/xdg/autostart/$f.desktop" ] || continue
    [ -e "$A/$f.desktop" ] && ! grep -qs -- "$mark" "$A/$f.desktop" && { echo "autostart $f: $A/$f.desktop is the owner's: left"; continue; }
    printf '[Desktop Entry]\nType=Application\nName=%s %s\nHidden=true\n' "$f" "$mark" > "$A/$f.desktop"
    echo "autostart $f: off"
done
for u in "${SERVICES[@]}"; do
    [ "$(systemctl --user show "$u.service" -p LoadState --value 2>/dev/null)" = loaded ] || continue
    systemctl --user mask --now "$u.service" >/dev/null 2>&1 && echo "$u: masked, stopped"
done
for e in "${EXTENSIONS[@]}"; do
    gnome-extensions list --enabled 2>/dev/null | grep -qx "$e" && gnome-extensions disable "$e" && echo "extension $e: off"
done
for p in $(pgrep -f -- "$PROCS"); do kill "$p" 2>/dev/null && echo "closed $p ($(cat "/proc/$p/comm" 2>/dev/null))"; done
if [ -n "$CHROME" ]; then
    for p in $(desktop_chrome); do kill -TERM "$p" && echo "desktop Chrome closed (pid $p)"; done
fi
exit 0
