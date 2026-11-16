#!/bin/bash
# The game's own display's Wine (the launcher, the game, its anti-cheat) and the sign-in Chrome they open, walled in by
# bubblewrap inside a private network of pasta's (owner, 2026-11-16: "i don't want programs in the wayland monitor
# accessing anything outside of it"; "is the sandbox maximum blockage for privacy ... my hardware id").
#
#   linux/sandbox.sh <command> [args]   run it inside the sandbox of $DISPLAY (:5-:9), starting the sandbox if needed
#   linux/sandbox.sh --stop             end that sandbox and everything in it (the game too)
#
# Inside: the X sockets (the desktop's :0 refuses them: its cookie isn't inside), the Wine prefix, this display's Chrome
# folder, the repo's linux/ (read-only) and logs/xdg-open.log, the desktop's nxl:// handler (read-only), /usr /etc /opt
# /sys and the GPU read-only, and the internet only, through pasta: its own interface, address (10.0.2.15) and MAC; no
# route to this PC's localhost services or the LAN (linux/packet_redirect.sh's fence), no abstract sockets outside.
# Not inside: the rest of the home folder (config.local.json and its token too), /run/user (D-Bus, keyring, SSH agent,
# audio, Wayland, the desktop's X cookie), /tmp, /var, every process outside.
# Hardware IDs: one identity per account (linux/sandbox_identity.py, the identity protocol): its own machine-id, MAC,
# host name, Windows MachineGuid and InstallDate, kept in ~/.config/maple-sandbox-N/id/<account>/, outside; the user
# list without real names; blank: disk, USB, Wi-Fi and Bluetooth serials and addresses,
# /etc/fstab (disk UUIDs), the SSH host keys,
# monitor EDIDs, the boot line; hidden: the PC's make, model and BIOS (DMI), firmware variables. Not hideable: the CPU
# model (the cpuid instruction), the GPU (the game draws with it), the public IP.
#
# One sandbox per display, kept up like the display: every Wine program of a prefix must share one wineserver, and a
# process can't join a sandbox's namespaces later (nsenter, pasta PID: EPERM), so a loop inside runs what it's sent
# through a FIFO. linux/own_display.sh sets MM_SANDBOX to this script; linux/nexon-launcher and the scraper's sign-in
# Chrome come here when it's set. Process numbers inside are the sandbox's own: game_io/linux.py maps windows' back.
set -u
N=${DISPLAY:-}; N=${N#:}; N=${N%%.*}
case "$N" in [5-9]) ;; *) echo "sandbox.sh: DISPLAY is '${DISPLAY:-}': only the game's own displays (:5-:9)" >&2; exit 1 ;; esac
[ -n "${MM_IN_SANDBOX:-}" ] && exec "$@"   # (already inside)
MM=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
RUN=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/maple-sandbox-$N
FIFO=$RUN/requests
STATE=$HOME/.config/maple-sandbox-$N   # (the sandbox's own IDs, outside it)

up() { [ -p "$FIFO" ] && kill -0 "$(cat "$RUN/pid" 2>/dev/null)" 2>/dev/null; }

if [ "${1:-}" = "--stop" ]; then
    up && kill -9 "$(cat "$RUN/pid")"   # (its first process: the kernel ends every other one inside, pasta follows)
    rm -f "$FIFO" "$RUN/pid"; exit 0
fi
[ $# -gt 0 ] || { echo "usage: DISPLAY=:5 linux/sandbox.sh <command> [args] | --stop" >&2; exit 2; }

if ! up; then
    command -v pasta >/dev/null || { echo "sandbox.sh: pasta is missing: sudo apt install passt" >&2; exit 1; }
    read -r PREFIX ACCOUNT < <(python3 -c "import json,os;c=json.load(open('$MM/config.local.json'));print(os.path.expanduser(c.get('wine_prefix','~/.wine')),c.get('google_account',''))")
    CHROME=$HOME/.config/google-chrome-maple; [ "$N" = 5 ] || CHROME=$CHROME-$N   # (as linux/xdg-open)
    touch "$MM/logs/xdg-open.log"   # (the one file of logs/ written from inside: linux/xdg-open's)
    mkdir -p "$RUN" "$CHROME" "$STATE" && chmod 700 "$RUN" "$STATE" && rm -f "$FIFO" "$RUN/pid" &&
        mkfifo -m 600 "$FIFO" || exit 1
    # (uptime and the tick count read 1 hour when the sandbox starts, a time namespace: linux/packet_redirect.sh;
    #  owner, 2026-11-16: "set uptime to 1 hour")
    boot_offset=$(( 3600 - $(cut -d. -f1 /proc/uptime) ))
    getent passwd | awk -F: -v OFS=: '{$5=""; print}' > "$STATE/passwd"   # (no real names)
    echo "nameserver 10.0.2.3" > "$STATE/resolv.conf"                      # (pasta's --dns-forward below)
    # (a wineserver of this prefix outside: a second one on the same prefix breaks it; ends a game started outside)
    WINEPREFIX=$PREFIX wineserver -k 2>/dev/null
    # The account's identity (the identity protocol, linux/RUN_ON_OWN_DISPLAY.md: one per account, kept, never shared):
    # its machine-id, MAC, host name, and its MachineGuid, InstallDate and ComputerName written into the prefix's
    # registry now, with no wineserver running to write over them. No identity, no sandbox.
    ID=$(python3 "$MM/linux/sandbox_identity.py" "$STATE" "$ACCOUNT" "$PREFIX") && [ -s "$ID/hostname" ] ||
        { echo "sandbox.sh: no identity for '$ACCOUNT' (linux/sandbox_identity.py)" >&2; exit 1; }
    HN=$(cat "$ID/hostname")
    # (third-party trackers the launcher's web page loads, from monitor-filter's audit: named to nowhere; owner, 2026-11-16)
    { printf '127.0.0.1 localhost\n127.0.1.1 %s\n' "$HN"
      for h in www.google-analytics.com analytics.google.com ssl.google-analytics.com www.googletagmanager.com \
               stats.g.doubleclick.net googleads.g.doubleclick.net connect.facebook.net www.facebook.com; do
          printf '0.0.0.0 %s\n:: %s\n' "$h" "$h"   # (both: an IPv6 lookup passed the IPv4 line by and asked DNS)
      done; } > "$STATE/hosts"
    extra=()
    for p in "$HOME/.local/share/applications" "$HOME/.config/mimeapps.list" "$HOME/.local/bin/nexon-launcher"; do
        [ -e "$p" ] && extra+=(--ro-bind "$p" "$p")   # (Chrome hands Nexon's nxl:// link back through these)
    done
    # /sys: only the GPU and the CPU (owner, 2026-11-16: monitor-filter's audit saw ~4,650 reads of USB vendor/product ids,
    # the ACPI tree, input, sound and disk models in the whole /sys): each render node's device, the drm and char-device
    # links to it, its PCI bus link, /sys/devices/system/cpu (Wine's processor topology). Monitors' EDIDs blank.
    sysargs=(--dir /sys --ro-bind /sys/devices/system/cpu /sys/devices/system/cpu)
    for r in /sys/class/drm/renderD*; do
        g=$(readlink -f "$r/device") && [ -d "$g" ] || continue
        sysargs+=(--ro-bind "$g" "$g")
        [ -L "/sys/bus/pci/devices/${g##*/}" ] && sysargs+=(--symlink "$(readlink "/sys/bus/pci/devices/${g##*/}")" "/sys/bus/pci/devices/${g##*/}")
    done
    for l in /sys/class/drm/* /sys/dev/char/226:*; do
        [ -L "$l" ] && [ -e "$l" ] && sysargs+=(--symlink "$(readlink "$l")" "$l")
    done
    [ -f /sys/class/drm/version ] && sysargs+=(--ro-bind /sys/class/drm/version /sys/class/drm/version)
    for f in /sys/class/drm/*/edid; do
        [ -e "$f" ] && extra+=(--ro-bind /dev/null "$(readlink -f "$f")")
    done
    : > "$STATE/empty"   # (an empty file, not /dev/null, which reads as "permission denied" on a read-only mount)
    for f in /etc/fstab /etc/crypttab /etc/ssh/ssh_host_*_key.pub; do   # (disk UUIDs, host keys: monitor-filter saw fstab read)
        [ -e "$f" ] && extra+=(--ro-bind "$STATE/empty" "$f")
    done
    # (pasta: its own namespace for the network, bubblewrap inside it for the rest; -T/-U none and --no-map-gw: nothing
    #  of this PC's own localhost reachable. The FIFO loop's first process is pasta > python3 (the time namespace) >
    #  bwrap > bwrap (the pid namespace's first) > bash: that fourth one is "pid", whose end ends everything inside)
    # shellcheck disable=SC2016
    MM_BOOT_OFFSET=$boot_offset setsid pasta --config-net -q -I eth0 -a 10.0.2.15 -n 24 -g 10.0.2.2 --dns-forward 10.0.2.3 \
        --ns-mac-addr "$(cat "$ID/mac")" -t none -u none -T none -U none --no-map-gw -P "$RUN/pasta.pid" -- \
      "$MM/linux/packet_redirect.sh" \
      bwrap --unshare-user --uid "$(id -u)" --gid "$(id -g)" --unshare-pid --unshare-ipc --unshare-uts \
        --hostname "$HN" --new-session \
        --ro-bind /usr /usr --ro-bind /etc /etc --ro-bind /opt /opt \
        --symlink usr/bin /bin --symlink usr/sbin /sbin --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
        --symlink usr/lib32 /lib32 \
        --ro-bind "$ID/machine-id" /etc/machine-id --ro-bind "$ID/hostname" /etc/hostname \
        --ro-bind "$STATE/hosts" /etc/hosts --ro-bind "$STATE/passwd" /etc/passwd \
        "${sysargs[@]}" --proc /proc --ro-bind /dev/null /proc/cmdline \
        --dev /dev --dev-bind /dev/dri /dev/dri \
        --tmpfs /tmp --ro-bind /tmp/.X11-unix /tmp/.X11-unix \
        --tmpfs /run --perms 0700 --dir "/run/user/$(id -u)" --bind "$RUN" /run/maple-sandbox \
        --ro-bind "$STATE/resolv.conf" "$(readlink -f /etc/resolv.conf)" \
        --tmpfs "$HOME" --bind "$PREFIX" "$PREFIX" --bind "$CHROME" "$CHROME" \
        --ro-bind "$MM/linux" "$MM/linux" --bind "$MM/logs/xdg-open.log" "$MM/logs/xdg-open.log" "${extra[@]}" \
        --clearenv --setenv HOME "$HOME" --setenv USER "$USER" --setenv LOGNAME "$USER" \
        --setenv PATH /usr/local/bin:/usr/bin:/bin --setenv LANG "${LANG:-C.UTF-8}" --setenv DISPLAY ":$N" \
        --setenv XDG_RUNTIME_DIR "/run/user/$(id -u)" --setenv WINEPREFIX "$PREFIX" --setenv WINEDEBUG -all \
        --setenv MM_IN_SANDBOX 1 --setenv MM_GOOGLE_ACCOUNT "$ACCOUNT" --chdir / \
        bash -c 'while :; do while IFS= read -r line; do
                     eval "set -- $line" && (exec setsid "$@" </dev/null >/dev/null 2>&1 &)
                 done < /run/maple-sandbox/requests; done' \
        </dev/null >>"$MM/logs/sandbox-$N.log" 2>&1 &
    for _ in $(seq 100); do   # (pasta > python3 (the time namespace) > bwrap > the pid namespace's first, a bwrap too)
        p=$(cat "$RUN/pasta.pid" 2>/dev/null) && p=$(pgrep -P "$p" -x python3) && p=$(pgrep -P "$p" -x bwrap) &&
            p=$(pgrep -P "$p" -x bwrap) && echo "$p" > "$RUN/pid" && break
        sleep 0.1
    done
    up || { echo "sandbox.sh: the sandbox for :$N didn't start (logs/sandbox-$N.log)" >&2; exit 1; }
    echo "$(date '+%F %T') sandbox for :$N started (pid $(cat "$RUN/pid"))" >> "$MM/logs/sandbox-$N.log"
fi
# (one line per request, shell-quoted; a FIFO write that small is atomic)
timeout 10 bash -c 'printf "%s\n" "$1" > "$2"' _ "$(printf '%q ' "$@")" "$FIFO" ||
    { echo "sandbox.sh: the sandbox for :$N didn't take the request" >&2; exit 1; }
