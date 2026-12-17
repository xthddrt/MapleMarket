#!/bin/bash
# The game's own display's Wine (the launcher, the game, its anti-cheat) and the sign-in Chrome they open, walled in by
# bubblewrap inside a private network of pasta's (owner, 2026-11-16: "i don't want programs in the wayland monitor
# accessing anything outside of it"; "is the sandbox maximum blockage for privacy ... my hardware id").
#
#   linux/sandbox.sh <command> [args]   run it inside the sandbox of $DISPLAY (:5-:19), starting the sandbox if needed
#   linux/sandbox.sh --stop             end that sandbox and everything in it (the game too; its account noted out of
#                                       logs/online.json, the login limit's record)
#
# Inside: this display's X socket and no other (the desktop's :0 and gnome-shell's :1, and another game display, started
# with -ac, were reachable until 2026-11-18), the Wine prefix, this display's Chrome folder, of the repo only
# linux/nexon-launcher and linux/xdg-open (read-only; all of linux/ until 2026-11-22: this script names both accounts,
# other files this PC's real time zone and province) and logs/xdg-open.log, the one nxl:// handler (read-only), /usr /etc /sys and the GPU read-only,
# /opt with Wine and Chrome only, and the internet only, through pasta: its own interface, address (the account's own LAN address; 10.0.2.15 for an identity from before 2026-12-05) and MAC;
# no route to this PC's localhost services or the LAN (linux/packet_redirect.sh's fence), no abstract sockets outside.
# Not inside: the rest of the home folder (config.local.json and its token too), /run/user (D-Bus, keyring, SSH agent,
# audio, Wayland, the desktop's X cookie), /tmp, /var, every process outside; of /run/maple-sandbox only the request
# FIFO (its pid file is what --stop kills); of /etc the folders that describe this PC's setup (netplan, cups, ssh, ...);
# of /proc the hardware lists (PCI ids, disks, interrupts, modules, sound cards, swap files) and this boot's boot_id
# (the sandbox's own, new at each start, like its uptime); the account's Google address isn't in the programs'
# environment any more (xdg-open reads it from a file). linux/sandbox_audit.py checks all of this from outside.
# Hardware IDs: one identity per account (linux/sandbox_identity.py, the identity protocol): its own machine-id, MAC,
# host name, Windows MachineGuid and InstallDate, kept in ~/.config/maple-sandbox-N/id/<account>/, outside; the user
# list without real names; blank: disk, USB, Wi-Fi and Bluetooth serials and addresses,
# /etc/fstab (disk UUIDs), the SSH host keys,
# monitor EDIDs, the boot line; hidden: firmware variables; the account's own made-up board in place of the PC's make,
# model, BIOS and board serial (DMI), its own made-up graphics name and RAM size (linux/sandbox_hardware.py; the
# game still runs on the real ones; the CPU model is the real one, on purpose: the anti-cheat runs cpuid itself). Not hideable: a program that runs the cpuid instruction itself, the public IP.
#
# One sandbox per display, kept up like the display: every Wine program of a prefix must share one wineserver, and a
# process can't join a sandbox's namespaces later (nsenter, pasta PID: EPERM), so a loop inside runs what it's sent
# through a FIFO. linux/own_display.sh sets MM_SANDBOX to this script; linux/nexon-launcher and the scraper's sign-in
# Chrome come here when it's set. Process numbers inside are the sandbox's own: game_io/linux.py maps windows' back.
#
# No VPN: only a buyer/seller display (money_account set, not scrape_only) whose config.local.json says "vpn_netns": false
# (owner, 2026-11-24, the buyer's display: "keep the usual sandbox logic for everything except the ip address. so it uses our
# real ip address"; 2026-12-03: "make sure only buyer seller accounts use local ip address. and im ok with them sharing that
# as well"; home_line.py): pasta runs in this PC's own network, everything else as above (the fence, the redirect, the zone
# and region following the exit, now this PC's own). Anything else, a missing key and a scraper's "vpn_netns": false
# included, is the VPN: a scraper never uses the real IP, unless the owner allowed it for that display ("scraper_home_line"
# holding the owner's words, owner 2026-12-16: "only i can allow and is off by default"; home_line.py).
set -u
N=${DISPLAY:-}; N=${N#:}; N=${N%%.*}
case "$N" in [5-9]|1[0-9]) ;; *) echo "sandbox.sh: DISPLAY is '${DISPLAY:-}': only the game's own displays (:5-:19)" >&2; exit 1 ;; esac
[ -n "${MM_IN_SANDBOX:-}" ] && exec "$@"   # (already inside)
# Started from outside the Claude app (a keeper run as a systemd user service, cron, ssh): AppArmor labels it
# "unconfined", and Ubuntu's kernel.apparmor_restrict_unprivileged_userns=1 then refuses bwrap and pasta their user
# namespaces ("setting up uid map: Permission denied"). Run again under the Claude app's own profile, which allows them,
# as everything started from a Claude session had before (2026-12-06, the app relaunched after a crash; owner: "push and
# merge that so all future keepers can restart it"). Only when user namespaces are refused here and that profile takes.
if [ -z "${MM_AA_EXEC:-}" ] && ! unshare --user --map-root-user true 2>/dev/null &&
   aa-exec -p claude-desktop -- true 2>/dev/null; then
    MM_AA_EXEC=1 exec aa-exec -p claude-desktop -- "$0" "$@"
fi
MM=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
RUN=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/maple-sandbox-$N
FIFO=$RUN/requests
STATE=$HOME/.config/maple-sandbox-$N   # (the sandbox's own IDs, outside it)

XSOCK=/tmp/.X11-unix/X$N   # (only this one goes inside)

up() { [ -p "$FIFO" ] && kill -0 "$(cat "$RUN/pid" 2>/dev/null)" 2>/dev/null; }
# The display's X server was started again since this sandbox began (its window closed and the keeper reopened it): the
# socket inside is the old server's file, a new game there can't reach the new server. A sandbox from before this check
# has no $RUN/xino and is left alone.
xgone() { [ -s "$RUN/xino" ] && [ "$(stat -c %i "$XSOCK" 2>/dev/null)" != "$(cat "$RUN/xino")" ]; }

if [ "${1:-}" = "--stop" ]; then
    if up; then
        p=$(cat "$RUN/pid"); kill -9 "$p"   # (its first process: the kernel ends every other one inside, pasta follows)
        echo "sandbox.sh: :$N's sandbox stopped (pid $p), the game in it too"
        echo "$(date '+%F %T') sandbox for :$N stopped (pid $p)" >> "$MM/logs/sandbox-$N.log"
        # (the account out of the game from now in the login limit's record, logs/online.json (online.py; owner, 2026-11-25:
        #  a logout counts as out): the runner's own stop leaves it in, as its game may play on. Not while this checkout's
        #  runner runs (it holds logs/runner.lock and notes itself), and only for the account this sandbox ran)
        [ -f "$MM/logs/online.json" ] && [ -f "$STATE/google_account" ] && flock -n "$MM/logs/runner.lock" true 2>/dev/null &&
            python3 -c 'import json, sys; sys.path.insert(0, sys.argv[1]); import online; ran = open(sys.argv[2]).read().strip(); ran == json.load(open(sys.argv[1] + "/config.local.json")).get("google_account", "") and online.note(False)' "$MM" "$STATE/google_account" 2>/dev/null
    else
        echo "sandbox.sh: no sandbox was running for :$N"
    fi
    rm -f "$FIFO" "$RUN/pid" "$RUN/xino"; exit 0
fi
[ $# -gt 0 ] || { echo "usage: DISPLAY=:5 linux/sandbox.sh <command> [args] | --stop" >&2; exit 2; }

# One start at a time per display: a retry that came while a slow start (the VPN's reconnect, the exit's lookup) was
# still running saw "not up" too and started a second sandbox on the same prefix (code review, 2026-11-22). Held to
# the end of this script; the sandbox itself doesn't keep it (9>&- at pasta below).
mkdir -p "$RUN" && chmod 700 "$RUN" && exec 9>"$RUN/start.lock" && flock -w 300 9 ||
    { echo "sandbox.sh: another start of :$N's sandbox has run for 5 minutes (or $RUN can't be written)" >&2; exit 1; }
if up && xgone; then
    echo "$(date '+%F %T') the X server of :$N started again: its sandbox starts again with it" >> "$MM/logs/sandbox-$N.log"
    kill -9 "$(cat "$RUN/pid")"; rm -f "$FIFO" "$RUN/pid" "$RUN/xino"
fi
if ! up; then
    for _ in $(seq 30); do [ -S "$XSOCK" ] && break; sleep 0.5; done   # (the display's keeper opens it again within 5 s)
    [ -S "$XSOCK" ] || { echo "sandbox.sh: $XSOCK isn't there: the display :$N isn't up (linux/own_display.sh opens it)" >&2; exit 1; }
    command -v pasta >/dev/null || { echo "sandbox.sh: pasta is missing: sudo apt install passt" >&2; exit 1; }
    # (this PC's own line only for a buyer/seller whose config says "vpn_netns": false, or a scraper the owner allowed,
    #  home_line.py; any other display its VPN, a scraper's "vpn_netns": false without the owner's allowance too, said in the log)
    read -r VPN PREFIX ACCOUNT < <(python3 -c "import json,os,sys;sys.path.insert(0,'$MM');import home_line;c=json.load(open('$MM/config.local.json'));print(0 if home_line.uses_home_line(c) else 1,os.path.expanduser(c.get('wine_prefix','~/.wine')),c.get('google_account',''))")
    python3 "$MM/home_line.py" "$MM/config.local.json" 2>&1 >/dev/null | sed "s/^/$(date '+%F %T') /" >> "$MM/logs/sandbox-$N.log"
    CHROME=$HOME/.config/google-chrome-maple; [ "$N" = 5 ] || CHROME=$CHROME-$N   # (as linux/xdg-open)
    touch "$MM/logs/xdg-open.log"   # (the one file of logs/ written from inside: linux/xdg-open's)
    # Chrome's profile lock names the host that took it: one left by another account's identity (its own host name)
    # reads as "in use on another computer" and Chrome never shows the sign-in page (2026-11-19, remathrepa after
    # physics11rz; also 2026-11-17). No Chrome of this folder running: the lock is stale, and the folder's list of
    # profiles can be cleaned of the ones that aren't in it (sandbox_cookies.py --chrome, below).
    chromearg=()
    pgrep -u "$(id -u)" -f -- "--user-data-dir=$CHROME( |\$)" >/dev/null ||
        { rm -f "$CHROME"/Singleton{Lock,Cookie,Socket}; chromearg=(--chrome "$CHROME"); }
    mkdir -p "$RUN" "$CHROME" "$STATE" && chmod 700 "$RUN" "$STATE" && rm -f "$FIFO" "$RUN/pid" "$RUN/xino" &&
        mkfifo -m 600 "$FIFO" && stat -c %i "$XSOCK" > "$RUN/xino" || exit 1   # (xino: which X server this sandbox has)
    # (uptime and the tick count read 1 hour when the sandbox starts, a time namespace: linux/packet_redirect.sh;
    #  owner, 2026-11-16: "set uptime to 1 hour")
    boot_offset=$(( 3600 - $(cut -d. -f1 /proc/uptime) ))
    getent passwd | awk -F: -v OFS=: '{$5=""; print}' > "$STATE/passwd"   # (no real names)
    # (pasta's --dns-forward below. A lookup lost in the tunnel waits 1 s, not glibc's 5, before it asks again: through
    #  mm6 on linux-B, 2026-11-29, 6 of 20 queries to 1.1.1.1 got no answer, and each one the sign-in Chrome and the
    #  launcher sent stalled 5, 10 or 15 s; Google's sign-in page "Next" seemed to do nothing, the launcher showed its
    #  Error 404 page. Chrome and Wine both read these options)
    printf 'nameserver 10.0.2.3\noptions timeout:1 attempts:4\n' > "$STATE/resolv.conf"
    # Walled off from every other display here (owner, 2026-12-02: "each new sandbox and wayland display should have a full completely
    # walled off and separate everything. so there is never any overlap"; linux/display_walls.py): a prefix built fresh by
    # linux/new_display.sh that now shares a value made once per install with another prefix (a copy since) doesn't start; one from
    # before it (copied from another display's, the way every display was made until then) starts, with the warning in the log,
    # until it is rebuilt (linux/new_display.sh N --rebuild). STATE/prefix: which prefix this display runs (display_walls.py's report)
    printf '%s\n' "$PREFIX" > "$STATE/prefix"
    walls=$(python3 "$MM/linux/display_walls.py" check "$N" "$PREFIX" 2>&1); wrc=$?
    [ $wrc = 0 ] || printf '%s %s\n' "$(date '+%F %T')" "$walls" >> "$MM/logs/sandbox-$N.log"
    [ $wrc = 1 ] && { printf 'sandbox.sh: %s\n' "$walls" >&2; exit 1; }
    # (a wineserver of this prefix outside: a second one on the same prefix breaks it; ends a game started outside)
    WINEPREFIX=$PREFIX wineserver -k 2>/dev/null
    # The account's identity (the identity protocol, linux/RUN_ON_OWN_DISPLAY.md: one per account, kept, never shared):
    # its machine-id, MAC, host name, and its MachineGuid, InstallDate and ComputerName written into the prefix's
    # registry now, with no wineserver running to write over them. No identity, no sandbox. The machine-id also goes at
    # /var/lib/dbus/machine-id: Wine's SMBIOS system UUID (WMI, mid2) comes from there; without it every account
    # showed Wine's placeholder deaddead-dead-dead-dead-deaddeaddead (2026-11-22).
    ID=$(python3 "$MM/linux/sandbox_identity.py" "$STATE" "$ACCOUNT" "$PREFIX") && [ -s "$ID/hostname" ] ||
        { echo "sandbox.sh: no identity for '$ACCOUNT' (linux/sandbox_identity.py)" >&2; exit 1; }
    HN=$(cat "$ID/hostname")
    # The account's own Windows user name (owner, 2026-12-05: "i want to adjust the own windows username a new one. that should be in the
    # sandbox"; linux/sandbox_identity.py win_user): Wine takes C:\users\<name> and USERNAME from USER, and the passwd line of this uid
    # says it too. An identity made before has none: the PC's own login name, as before (its prefix's profile is under it).
    WINUSER=$(tr -d '\n' < "$ID/win_user" 2>/dev/null)
    getent passwd | awk -F: -v OFS=: -v me="$(id -un)" -v w="$WINUSER" 'w != "" && $1 == me {$1 = w} {$5=""; print}' > "$STATE/passwd"
    # The account's own LAN address (owner, 2026-12-05: "iovation can this be adjusted for each wayland sandbox to be unique?",
    # "Yes, build it"; linux/sandbox_identity.py lan): iovation's fingerprint in the launcher's browser reads the WebRTC addresses,
    # which were 10.0.2.15 (VirtualBox's and QEMU's NAT default) on every display. The gateway is also the DNS forwarder, as a home
    # router is. An identity from before has none: as it was. (Its own screen size too until the owner's "revert ... wayland window
    # sizing thing", 2026-12-05: every display is 1440x900 again.)
    LAN_ADDR=10.0.2.15; LAN_GW=10.0.2.2; LAN_DNS=10.0.2.3
    if [ -s "$ID/lan" ] && read -r a g < "$ID/lan" && [ -n "${a:-}" ] && [ -n "${g:-}" ]; then LAN_ADDR=$a; LAN_GW=$g; LAN_DNS=$g; fi
    case "$LAN_ADDR$LAN_GW" in *[!0-9.]*) echo "sandbox.sh: the LAN address in $ID/lan isn't an address" >&2; exit 1 ;; esac
    printf 'nameserver %s\noptions timeout:1 attempts:4\n' "$LAN_DNS" > "$STATE/resolv.conf"
    # (third-party trackers the launcher's web page loads, from monitor-filter's audit: named to nowhere; owner, 2026-11-16)
    # Google Analytics left open for a display whose config says "analytics": true (owner, 2026-12-05, mini-5 :10: Nexon's
    # Create Your New Account answered "A system error has occurred. (Error 2024/1902)"; "unblock analytics for :10 and
    # restart"). Only its four hosts: the ad, Facebook and Chrome-updater ones stay named to nowhere
    GA="www.google-analytics.com analytics.google.com ssl.google-analytics.com www.googletagmanager.com"
    python3 -c "import json,sys;sys.exit(0 if json.load(open('$MM/config.local.json')).get('analytics') is True else 1)" 2>/dev/null && GA=""
    { printf '127.0.0.1 localhost\n127.0.1.1 %s\n' "$HN"
      # (Chrome's component updater and field-trial seed: the kernel, RAM size and CPU features; sign-in doesn't use them; owner, 2026-11-22)
      for h in $GA stats.g.doubleclick.net googleads.g.doubleclick.net connect.facebook.net www.facebook.com \
               update.googleapis.com clients2.google.com clientservices.googleapis.com; do
          printf '0.0.0.0 %s\n:: %s\n' "$h" "$h"   # (both: an IPv6 lookup passed the IPv4 line by and asked DNS)
      done; } > "$STATE/hosts"
    # Chrome hands Nexon's nxl:// link back to the launcher through xdg-open: the one handler that takes it, a list of
    # default programs that names only it, and the launcher's script. (All of ~/.local/share/applications and the
    # desktop's own mimeapps.list went inside: this PC's other programs and its default ones; code review, 2026-11-22)
    # The handler file is this display's own, written here, not the PC's: Wine's or an old setup's can name one display's
    # prefix (HOME-2, 2026-12-03: its WINEPREFIX was :5's, seen by every sandbox, and :6's nxl link would have gone to a
    # prefix not there). Inside, WINEPREFIX is this display's (--setenv below), which linux/nexon-launcher takes.
    extra=()
    if [ -e "$HOME/.local/bin/nexon-launcher" ]; then
        nxl=$HOME/.local/share/applications/nexon-launcher-nxl.desktop
        printf '[Desktop Entry]\nType=Application\nName=Nexon Launcher (nxl links)\nExec=%s %%u\nMimeType=x-scheme-handler/nxl;\nNoDisplay=true\nTerminal=false\n' \
            "$HOME/.local/bin/nexon-launcher" > "$STATE/nexon-launcher-nxl.desktop"
        printf '[Default Applications]\nx-scheme-handler/nxl=%s\n' "${nxl##*/}" > "$STATE/mimeapps.list"
        extra+=(--ro-bind "$STATE/nexon-launcher-nxl.desktop" "$nxl" --ro-bind "$STATE/mimeapps.list" "$HOME/.config/mimeapps.list")
    fi
    [ -e "$HOME/.local/bin/nexon-launcher" ] &&
        extra+=(--ro-bind "$HOME/.local/bin/nexon-launcher" "$HOME/.local/bin/nexon-launcher")
    # /sys: only the GPU and the CPU (owner, 2026-11-16: monitor-filter's audit saw ~4,650 reads of USB vendor/product ids,
    # the ACPI tree, input, sound and disk models in the whole /sys): each render node's device, the drm and char-device
    # links to it, its PCI bus link, /sys/devices/system/cpu (Wine's processor topology). Monitors' EDIDs blank.
    sysargs=(--dir /sys --ro-bind /sys/devices/system/cpu /sys/devices/system/cpu --ro-bind "$ID/dmi" /sys/class/dmi/id)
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
    # Sound: no sound device goes inside, so DirectSound found none and the game sent "Sound_DX8: DirectX 8.1 initialization failed" (C 0x194,
    # 0x88780078) in every run, next to the analytics' sound device "Realtek(R) Audio" (client-server docs/CATEGORIES.md, "Sandbox tells";
    # owner, 2026-11-24: "see what we can do to fix that"). ALSA's default is a null sink, in the home that exists only inside: Wine's ALSA
    # driver then has a default device to open (it opens with the null PCM; checked with libasound in a bubblewrap without /dev/snd).
    printf 'pcm.!default {\n  type null\n}\n' > "$STATE/asoundrc"
    extra+=(--ro-bind "$STATE/asoundrc" "$HOME/.asoundrc")
    # (disk UUIDs, host keys: monitor-filter saw fstab read; passwd-: the user list's backup, real names and all)
    for f in /etc/fstab /etc/crypttab /etc/ssh/ssh_host_*_key.pub /etc/passwd-; do
        [ -e "$f" ] && extra+=(--ro-bind "$STATE/empty" "$f")
    done
    # What a Wine program reaches through its Z: drive is all of this root, and the anti-cheat walks files, not only
    # asks Windows (owner, 2026-11-18: "see if we are properly blocking all NGS communications with outside programs and
    # files and information"; linux/sandbox_audit.py checks each from outside):
    # /etc: the folders that say how this PC is set up, empty (network and VPN setup, printers, firewall, Wi-Fi, ...)
    etcargs=()
    for d in netplan NetworkManager wpa_supplicant network networkd-dispatcher cups cupshelpers ufw openvpn bluetooth \
             sudoers.d credstore.encrypted gdm3 netns; do   # (netns: every game display's VPN namespace by name)
        [ -d "/etc/$d" ] && etcargs+=(--tmpfs "/etc/$d" --remount-ro "/etc/$d")
    done
    # /opt: Wine and Chrome only (it listed the other programs installed here)
    optargs=(--tmpfs /opt)
    for d in wine-stable google; do
        [ -d "/opt/$d" ] && optargs+=(--ro-bind "/opt/$d" "/opt/$d")
    done
    # Wine's WMI names itself (sound "Wine Audio Device", sent in plain text by the game's analytics; disk "Wine Disk Drive",
    # hashed into its mid2; BIOS, manufacturer, CD drive): the account's own patched wbemprox.dll over Wine's, inside only
    # (owner, 2026-11-22; linux/sandbox_wbemprox.py)
    for a in x86_64-windows i386-windows; do
        w=/opt/wine-stable/lib/wine/$a/wbemprox.dll
        [ -f "$w" ] && python3 "$MM/linux/sandbox_wbemprox.py" "$w" "$ID/wine/$a/wbemprox.dll" "$(cat "$ID/machine-id")" &&
            optargs+=(--ro-bind "$ID/wine/$a/wbemprox.dll" "$w")
    done
    # The account's own RAM size and graphics name (the CPU model stays the real one: owner, 2026-11-22: "Use real CPU name"), one made-up value each for every channel (the registry, WMI, the game's
    # own reports): Wine's ntdll.so with them in place of sysinfo()'s, /proc/meminfo with it, a
    # Vulkan layer that renames every graphics card (owner, 2026-11-22: "can we not also sandbox cpu model, graphics name and
    # 15GB of RAM?"; linux/sandbox_hardware.py, linux/vk_name_layer.c)
    hwargs=()
    python3 "$MM/linux/sandbox_hardware.py" "$ID" /opt/wine-stable/lib/wine/x86_64-unix/ntdll.so /proc/meminfo /proc/cpuinfo ||
        echo "sandbox.sh: no RAM/graphics names for $ACCOUNT (linux/sandbox_hardware.py failed; Wine's own stay)" >&2
    [ -f "$ID/wine/x86_64-unix/ntdll.so" ] &&
        optargs+=(--ro-bind "$ID/wine/x86_64-unix/ntdll.so" /opt/wine-stable/lib/wine/x86_64-unix/ntdll.so)
    [ -d "$ID/vklayer" ] && hwargs+=(--ro-bind "$ID/vklayer" /etc/opt/vklayer --setenv VK_LAYER_PATH /etc/opt/vklayer
                                     --setenv VK_INSTANCE_LAYERS VK_LAYER_MM_gpu_name)
    # Vulkan without Mesa's software renderer (lavapipe): Wine lists every Vulkan device as a graphics card, and
    # "llvmpipe (LLVM ...)" is Linux-only (hashed into mid2). The real GPU's driver stays. (--setenv: --clearenv drops an
    # exported variable, which is why the 2026-11-22 fix before this one did nothing)
    vk=$(ls /usr/share/vulkan/icd.d/*.json 2>/dev/null | grep -v '/lvp_icd' | paste -sd:)
    [ -n "$vk" ] && hwargs+=(--setenv VK_DRIVER_FILES "$vk" --setenv VK_ICD_FILENAMES "$vk")
    # /proc: a boot_id of its own (this boot's is the same in every sandbox of this PC, and unique to the PC), and the
    # hardware lists empty (PCI ids, disks, interrupts, kernel modules, sound cards, swap files, ACPI). Nothing in the
    # steady state reads them (a 200 s trace of the game and its anti-cheat, 2026-11-18).
    python3 -c 'import uuid; print(uuid.uuid4())' > "$STATE/boot_id"   # (a new boot at each start, like its uptime)
    procargs=(--ro-bind "$STATE/boot_id" /proc/sys/kernel/random/boot_id)
    for f in modules partitions diskstats interrupts misc devices key-users swaps; do
        procargs+=(--ro-bind "$STATE/empty" "/proc/$f")
    done
    for d in bus asound scsi acpi; do
        [ -d "/proc/$d" ] && procargs+=(--tmpfs "/proc/$d" --remount-ro "/proc/$d")
    done
    for f in meminfo cpuinfo; do
        [ -f "$ID/$f" ] && procargs+=(--ro-bind "$ID/$f" "/proc/$f")   # (the account's RAM size and CPU model)
    done
    # (the account's Google address for linux/xdg-open: a file, not the environment every program inside can read)
    printf '%s\n' "$ACCOUNT" > "$STATE/google_account"
    # (pasta: its own namespace for the network, bubblewrap inside it for the rest; -T/-U none and --no-map-gw: nothing
    #  of this PC's own localhost reachable. The FIFO loop's first process is pasta > python3 (the time namespace) >
    #  bwrap > bwrap (the pid namespace's first) > bash: that fourth one is "pid", whose end ends everything inside)
    # This display's own residential VPN, always (owner, 2026-11-21: each runner its own; "in the sandbox mode for
    # maplerunner it needs vpn"): pasta runs inside linux/vpn_netns.sh's namespace mm$N, as this user, where it can
    # send only through that tunnel; DNS to 1.1.1.1 through it (ip netns exec's /etc/netns/mm$N/resolv.conf: pasta's
    # -D 1.1.1.1 forwarded nothing, 2026-11-21). No tunnel, no sandbox (never this PC's own address).
    # A dropped tunnel (or a reboot) is connected again where it was, preferring its last IP (owner, 2026-11-22)
    # (or is up in a country that isn't one of vpn_netns.sh's VPN_COUNTRIES: connected again in one that is)
    # linux/vpn_netns.sh through sudo: this checkout's copy, else the PC's own (~/MapleMarket), whichever this PC's sudo
    # allows: some allow only the PC's (Mini-1 and Mini-2, 2026-12-03: a display moved into ~/MapleMarket-5 got "a password
    # is required" for every call, and no sandbox; linux/new_display.sh's vpn() asks the same way)
    VPNS=$MM/linux/vpn_netns.sh
    if [ "$VPN" = 1 ] && ! sudo -n "$VPNS" signed_in "$N" >/dev/null 2>&1; then
        m=${MM_MAIN:-$HOME/MapleMarket}/linux/vpn_netns.sh
        [ -x "$m" ] && sudo -n "$m" signed_in "$N" >/dev/null 2>&1 && VPNS=$m
    fi
    [ "$VPN" = 0 ] || sudo -n "$VPNS" check "$N" 2>> "$MM/logs/sandbox-$N.log" || {
        echo "$(date '+%F %T') :$N's VPN (mm$N) isn't connected, or not in an allowed country: connecting again" >> "$MM/logs/sandbox-$N.log"
        sudo -n "$VPNS" up "$N" >> "$MM/logs/sandbox-$N.log" 2>&1 &&
            sudo -n "$VPNS" connect "$N" >> "$MM/logs/sandbox-$N.log" 2>&1; }
    [ "$VPN" = 0 ] || sudo -n "$VPNS" check "$N" || {
        echo "$(date '+%F %T') no sandbox for :$N: its VPN (mm$N) isn't connected" >> "$MM/logs/sandbox-$N.log"
        touch "$MM/logs/sandbox-$N.novpn"   # (login.py: the next round of tries in WAIT_NO_VPN_S, not 5 min)
        echo "sandbox.sh: :$N's VPN (mm$N) isn't connected: sudo linux/vpn_netns.sh up $N, then connect $N <country> [city] (linux/RUN_ON_OWN_DISPLAY.md)" >&2
        exit 1; }
    # This PC's tunnels and the Mysterium plan each is signed in to, to the PCs tab (vpn_plans.py; owner, 2026-12-10: two plans
    # of 10 lines, "build something that our server or website knows this and its in the pc tab"). In the background: no wait
    ( cd "$MM" && timeout 90 python3 "$MM/vpn_plans.py" report >> "$MM/logs/vpn_plans.log" 2>&1 & )
    # Where this exit really is (owner, 2026-11-22: "fix the region and time zone to follow the live exit"): asked of the exit itself, from inside
    # mm$N as this user, the way pasta reaches it (the history line is what mystvpn says, not the address the internet sees: it was a
    # day stale). The time zone (TZ, /etc/timezone) and Wine's country (user.reg Geo, NGS geo_id) follow it, and so does the cookie cleaner's
    # region. Not determinable (no exit IP; or no region and a new IP): no start, never UTC (linux/sandbox_exit.py; the audit's `exit`)
    [ "$VPN" = 0 ] && export MM_NO_VPN=1   # (sandbox_exit.py asks from this PC's own network)
    exitout=$(python3 "$MM/linux/sandbox_exit.py" "$N" "$STATE" "$PREFIX" 2>"$STATE/exit.err"); rc=$?
    tee -a "$MM/logs/sandbox-$N.log" < "$STATE/exit.err" >/dev/null
    # A tunnel that mystvpn calls connected but that reaches nothing is connected again, once per start (2026-11-23
    # 09:00: :6's exit went dead, `check` kept passing, and every start was refused for 40 minutes)
    if [ $rc != 0 ] && [ "$VPN" = 1 ] && grep -q "exit IP of mm$N can't be read" "$STATE/exit.err"; then
        echo "$(date '+%F %T') :$N's VPN exit reaches nothing: connecting again where it was" >> "$MM/logs/sandbox-$N.log"
        sudo -n "$VPNS" connect "$N" >> "$MM/logs/sandbox-$N.log" 2>&1
        exitout=$(python3 "$MM/linux/sandbox_exit.py" "$N" "$STATE" "$PREFIX" 2>"$STATE/exit.err"); rc=$?
        tee -a "$MM/logs/sandbox-$N.log" < "$STATE/exit.err" >/dev/null
    fi
    [ $rc = 0 ] && read -r TZN EXIT_REGION <<< "$exitout" || {
        cat "$STATE/exit.err" >&2
        echo "sandbox.sh: no sandbox for :$N: the location of its VPN exit can't be determined (above; logs/sandbox-$N.log). Check the tunnel: sudo linux/vpn_netns.sh status $N" >&2
        exit 1; }
    # Only an exit the internet places in one of vpn_netns.sh's VPN_COUNTRIES (owner, 2026-12-02: "lets only use vpn from
    # Canada, nothing from USA going forward until i change it"). `check` goes by the country mystvpn says; this is the live
    # exit's own. Elsewhere: a new exit (down, up, connect: in an allowed country), once per start; still elsewhere: no start
    # (the same for a live exit IP in its BLOCKED_EXITS; owner, 2026-12-17: "ones we will nto use")
    live_ip() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("ip") or "")' "$STATE/exit-region.json" 2>/dev/null; }
    if [ "$VPN" = 1 ] && ! sudo -n "$VPNS" allowed "$N" "${EXIT_REGION%%;*}" "$(live_ip)"; then
        echo "$(date '+%F %T') :$N's VPN exit (${EXIT_REGION%%;*}) is a blocked IP or not in an allowed country: a new exit" >> "$MM/logs/sandbox-$N.log"
        { sudo -n "$VPNS" down "$N" && sudo -n "$VPNS" up "$N" &&
            sudo -n "$VPNS" connect "$N"; } >> "$MM/logs/sandbox-$N.log" 2>&1
        exitout=$(python3 "$MM/linux/sandbox_exit.py" "$N" "$STATE" "$PREFIX" 2>"$STATE/exit.err"); rc=$?
        tee -a "$MM/logs/sandbox-$N.log" < "$STATE/exit.err" >/dev/null
        [ $rc = 0 ] && read -r TZN EXIT_REGION <<< "$exitout"
        if [ $rc != 0 ] || ! sudo -n "$VPNS" allowed "$N" "${EXIT_REGION%%;*}" "$(live_ip)"; then
            echo "$(date '+%F %T') no sandbox for :$N: its VPN exit is a blocked IP or isn't in an allowed country" >> "$MM/logs/sandbox-$N.log"
            touch "$MM/logs/sandbox-$N.novpn"   # (login.py: the next round of tries in WAIT_NO_VPN_S, as for no tunnel)
            echo "sandbox.sh: no sandbox for :$N: its VPN exit isn't in one of linux/vpn_netns.sh's VPN_COUNTRIES, or is in its BLOCKED_EXITS (logs/sandbox-$N.log)" >&2
            exit 1
        fi
    fi
    # Location a browser kept from an earlier visit (OneTrust's cookie `geolocation=CA;SK`, this PC's real province, under an Ontario
    # exit; the launcher's cache had served the answer from before the VPN): out of both cookie jars and the launcher's cache
    # unless it is this exit's. A jar that can't be cleaned means no start (owner, 2026-11-22; linux/sandbox_cookies.py)
    # Until the account has signed in once (logs/signed_in_exits.json): all the launcher's browser storage and caches, and
    # iovation's cookies from every jar (owner, 2026-12-05: "always remove old launcher cache in any wayland if we have still
    # not successfully signed in yet", "also clear all launcher tracking cookies or pretty much anything tracking the launcher does")
    jars=()
    for j in "$CHROME"/*/Cookies "$CHROME"/*/Network/Cookies "$PREFIX"/drive_c/users/*/AppData/Roaming/NexonLauncher/Network/Cookies; do
        [ -f "$j" ] && jars+=(--jar "$j")
    done
    python3 "$MM/linux/sandbox_cookies.py" "$EXIT_REGION" "$TZN" "${jars[@]}" \
        --cache "$(ls -d "$PREFIX"/drive_c/users/*/AppData/Roaming/NexonLauncher/Cache/Cache_Data 2>/dev/null | head -1)" \
        --state "$STATE/exit-region.json" "${chromearg[@]}" --account "$ACCOUNT" --signed "$MM/logs/signed_in_exits.json" \
        --launcher "$(ls -d "$PREFIX"/drive_c/users/*/AppData/Roaming/NexonLauncher 2>/dev/null | head -1)" \
        >> "$MM/logs/sandbox-$N.log" 2>&1 || {
        echo "sandbox.sh: :$N holds another region than its exit's in a cookie jar or cache, and it couldn't be removed (linux/sandbox_cookies.py; logs/sandbox-$N.log)" >&2
        exit 1; }
    # Chrome inside: no usage statistics and no crash reports (they carried the real kernel, Ubuntu release, user name and
    # a minidump to Google); a policy file where Chrome reads it (/etc/opt is empty on this PC)
    printf '{"MetricsReportingEnabled": false, "UrlKeyedAnonymizedDataCollectionEnabled": false}\n' > "$STATE/chrome-policy.json"
    mapfile -d '' envv < <(env -0)   # (sudo clears the environment; packet_redirect.sh and the proxies need it)
    innet=(sudo -n ip netns exec "mm$N" setpriv --reuid "$(id -u)" --regid "$(id -g)" --init-groups
           env -i "${envv[@]}" MM_BOOT_OFFSET="$boot_offset" MM_DNS_ADDR="$LAN_DNS")
    [ "$VPN" = 0 ] && innet=(env -i "${envv[@]}" MM_BOOT_OFFSET="$boot_offset" MM_DNS_ADDR="$LAN_DNS")   # (this PC's own network, as this user)
    echo "$(date '+%F %T') sandbox for :$N $([ "$VPN" = 0 ] && echo "on this PC's own network (no VPN: vpn_netns false)" || echo "in mm$N (its own VPN)")" >> "$MM/logs/sandbox-$N.log"
    # (env -i bwrap: --clearenv below cleans what bwrap starts, not bwrap itself, the first process inside, and anything
    #  inside reads /proc/1/environ: it held all 104 variables of this script's starter, the real host name
    #  (SESSION_MANAGER) among them, the same in every sandbox of this PC; code review, 2026-11-22; the audit's `env`)
    # shellcheck disable=SC2016
    MM_BOOT_OFFSET=$boot_offset setsid "${innet[@]}" pasta --config-net -q -I eth0 -a "$LAN_ADDR" -n 24 -g "$LAN_GW" \
        --dns-forward "$LAN_DNS" \
        --ns-mac-addr "$(cat "$ID/mac")" -M "$(cat "$ID/gateway-mac")" -t none -u none -T none -U none --no-map-gw -P "$RUN/pasta.pid" -- \
      "$MM/linux/packet_redirect.sh" \
      env -i "$(command -v bwrap)" --unshare-user --uid "$(id -u)" --gid "$(id -g)" --unshare-pid --unshare-ipc --unshare-uts \
        --hostname "$HN" --new-session \
        --ro-bind /usr /usr --ro-bind /etc /etc "${etcargs[@]}" "${optargs[@]}" \
        --symlink usr/bin /bin --symlink usr/sbin /sbin --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
        --symlink usr/lib32 /lib32 \
        --ro-bind "$ID/machine-id" /etc/machine-id --ro-bind "$ID/hostname" /etc/hostname \
        --ro-bind "$ID/machine-id" /var/lib/dbus/machine-id \
        --ro-bind "$STATE/hosts" /etc/hosts --ro-bind "$STATE/passwd" /etc/passwd --ro-bind "$STATE/timezone" /etc/timezone \
        --tmpfs /etc/opt --dir /etc/opt/chrome/policies/managed \
        --ro-bind "$STATE/chrome-policy.json" /etc/opt/chrome/policies/managed/maple.json \
        "${sysargs[@]}" --proc /proc --ro-bind /dev/null /proc/cmdline "${procargs[@]}" \
        --dev /dev --dev-bind /dev/dri /dev/dri \
        --tmpfs /tmp --perms 1777 --dir /tmp/.X11-unix --ro-bind "$XSOCK" "$XSOCK" \
        --tmpfs /run --perms 0700 --dir "/run/user/$(id -u)" --perms 0700 --dir /run/maple-sandbox \
        --bind "$FIFO" /run/maple-sandbox/requests --ro-bind "$STATE/google_account" /run/maple-sandbox/google_account \
        --ro-bind "$STATE/resolv.conf" "$(readlink -f /etc/resolv.conf)" \
        --tmpfs "$HOME" --bind "$PREFIX" "$PREFIX" --bind "$CHROME" "$CHROME" \
        --ro-bind "$MM/linux/nexon-launcher" "$MM/linux/nexon-launcher" --ro-bind "$MM/linux/xdg-open" "$MM/linux/xdg-open" \
        --bind "$MM/logs/xdg-open.log" "$MM/logs/xdg-open.log" "${extra[@]}" \
        --clearenv --setenv HOME "$HOME" --setenv USER "${WINUSER:-$USER}" --setenv LOGNAME "${WINUSER:-$USER}" \
        --setenv PATH /usr/local/bin:/usr/bin:/bin --setenv LANG "${LANG:-C.UTF-8}" --setenv TZ "$TZN" --setenv DISPLAY ":$N" \
        --setenv XDG_RUNTIME_DIR "/run/user/$(id -u)" --setenv WINEPREFIX "$PREFIX" --setenv WINEDEBUG -all \
        --setenv SSLKEYLOGFILE "$CHROME/chrome.keylog" --setenv MM_IN_SANDBOX 1 "${hwargs[@]}" --chdir / \
        bash -c 'while :; do while IFS= read -r line; do
                     eval "set -- $line" && (exec setsid "$@" </dev/null >/dev/null 2>&1 &)
                 done < /run/maple-sandbox/requests; done' \
        </dev/null >>"$MM/logs/sandbox-$N.log" 2>&1 9>&- &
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
