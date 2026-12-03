#!/bin/bash
# A game display built from nothing, sharing nothing with any other display (owner, 2026-12-02: "each new sandbox and wayland
# display should have a full completely walled off and separate everything. so there is never any overlap. so no more copying
# any from anything in one to another when you create a new sandbox wayland"; "this should apply to existing 3 account one pc
# like home1 and home2 as well").
#
#   linux/new_display.sh N --machine NAME [--account EMAIL]   a new display :N (6-19; 5 on a new PC): its checkout ~/MapleMarket-N,
#                                                              config, Wine prefix ~/.wine-nexon-N; its Chrome folder, sandbox state
#                                                              and VPN tunnel mmN are its own from the first start
#   linux/new_display.sh N --rebuild [--checkout DIR]          an existing display :N: its Wine prefix made again from nothing, the old
#                                                              one set aside next to it (kept; delete it by hand once the new one runs).
#                                                              The checkout, account, its identity and own game marks stay; so does the
#                                                              Chrome sign-in, unless that folder is a copy of another display's
#   add --dry-run to see what it would do
#
# Nothing comes from another display. The prefix is made by wineboot, winetricks and Nexon's installer: the same public files for
# everyone (Wine's Mono and Gecko in ~/.cache/wine, the fonts and DXVK in ~/.cache/winetricks, NexonLauncherSetup.exe in
# ~/.cache/maple-market); the launcher updates itself from Nexon through the display's VPN, and the game is downloaded by the
# launcher once the owner has signed in. Never cp -a a prefix, a Chrome folder or a sandbox state folder from one display to another:
# a copy carries the first one's install values (linux/display_walls.py), which made HOME-1's three displays one install to the game.
# When it ends, the prefix is recorded as built fresh (linux/display_walls.py birth); from then on linux/sandbox.sh refuses to start
# it if it ever shares an install value with another prefix. Stopped half way (no VPN sign-in yet, a timeout): run it again, each
# step that is done is skipped.
#
# Needs: the display not running (stop its runner first); for the launcher's steps its VPN signed in (mmN), or "vpn_netns": false
# (a buyer). Left for the owner (linux/NEW_PC_SETUP.md, "More displays"): the Google sign-in in the display's Chrome, the launcher's
# first sign-in, and the game's download in the launcher.
set -u
usage() { sed -n '7,15p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2; }
N=${1:-}; shift 2>/dev/null
case "$N" in [5-9]|1[0-9]) ;; *) usage ;; esac
MODE=new MACHINE= ACCOUNT= CHECKOUT= DRY=
while [ $# -gt 0 ]; do
    case "$1" in
        --machine) MACHINE=${2:-}; shift 2 ;;
        --account) ACCOUNT=${2:-}; shift 2 ;;
        --rebuild) MODE=rebuild; shift ;;
        --checkout) CHECKOUT=${2:-}; shift 2 ;;
        --dry-run) DRY=1; shift ;;
        *) usage ;;
    esac
done
MAIN=${MM_MAIN:-$HOME/MapleMarket}   # (the PC's main checkout: its .venv and its config's PC-wide keys)
[ -n "$CHECKOUT" ] || { [ "$N" = 5 ] && CHECKOUT=$MAIN || CHECKOUT=$HOME/MapleMarket-$N; }
CHECKOUT=$(realpath -m "$CHECKOUT")
STATE=$HOME/.config/maple-sandbox-$N
CHROME=$HOME/.config/google-chrome-maple; [ "$N" = 5 ] || CHROME=$CHROME-$N
BUILDING=$STATE/building   # (a build of this display under way: a run again goes on with it)
LAUNCHER="drive_c/Program Files (x86)/Nexon/Nexon Launcher"
INSTALLER=$HOME/.cache/maple-market/NexonLauncherSetup.exe
HERE=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)   # (this script's linux/: its display_walls.py and sandbox_identity.py)
WALLS=$HERE/display_walls.py
export PATH=/opt/wine-stable/bin:$PATH WINEDEBUG=-all
say() { local l; l="$(date '+%F %T') $*"; echo "$l"; [ -d "$CHECKOUT/logs" ] && echo "$l" >> "$CHECKOUT/logs/new_display.log"; return 0; }
die() { say "STOP: $1"; [ -n "$DRY" ] && [ "${2:-1}" = 4 ] && { echo "  (dry run: going on as if done)"; return 0; }; exit "${2:-1}"; }
do_() { if [ -n "$DRY" ]; then echo "  would: $*"; else "$@"; fi; }
nonempty() { [ -e "$1" ] && [ -n "$(ls -A "$1" 2>/dev/null)" ]; }
prefix_of() { python3 -c "import json,os,sys; print(os.path.expanduser(json.load(open(sys.argv[1])).get('wine_prefix','')))" "$CHECKOUT/config.local.json"; }
sandbox_up() { local p; p=$(cat "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/maple-sandbox-$N/pid" 2>/dev/null) && kill -0 "$p" 2>/dev/null; }
runner_here() {   # (a runner or keeper whose working folder is this checkout)
    local p; for p in $(pgrep -f 'task_runner\.py|keep_runner\.sh'); do [ "$(readlink "/proc/$p/cwd")" = "$CHECKOUT" ] && return 0; done; return 1; }
vpn_signed_in() {   # 0: mmN's mystvpn is signed in; 1: it isn't; 2: can't tell. Through linux/vpn_netns.sh, which every PC's sudo allows (a
    # plain `sudo -n test` needs more than some PCs' sudo gives: Mini-1, 2026-12-02, "this PC's passwordless sudo covers only linux/vpn_netns.sh")
    local s=$CHECKOUT/linux/vpn_netns.sh out; [ -x "$s" ] || s=$MAIN/linux/vpn_netns.sh
    out=$(sudo -n "$s" signed_in "$N" 2>/dev/null)
    case "$out" in yes) return 0 ;; no) return 1 ;; esac
    # (a checkout from before `signed_in`: the script's own copy, then a plain test where this PC's sudo allows one)
    out=$(sudo -n "$HERE/vpn_netns.sh" signed_in "$N" 2>/dev/null)
    case "$out" in yes) return 0 ;; no) return 1 ;; esac
    sudo -n true 2>/dev/null || return 2
    sudo -n test -d "/root/mystvpn-mm$N/mystvpn"
}
find_installer() {   # Nexon's public installer, the same file for everyone: the one kept in ~/.cache/maple-market, or one this PC has
    [ -f "$INSTALLER" ] && { echo "$INSTALLER"; return; }
    ls "$HOME"/Downloads/NexonLauncherSetup*.exe "$HOME"/.wine-nexon*/drive_c/NexonLauncherSetup.exe 2>/dev/null |
        while read -r f; do strings "$f" | grep -q 'Nullsoft.NSIS' && { echo "$f"; break; }; done
}

echo "== display :$N, $MODE$( [ -n "$DRY" ] && echo ' (dry run: nothing changes)'), checkout $CHECKOUT"

# -- 1. what may be built here
if sandbox_up || runner_here; then
    die ":$N is running (its sandbox or a runner in $CHECKOUT): stop it first (in $CHECKOUT: touch stop_after_pass.txt, or .venv/bin/python tools/stop_runner.py; then DISPLAY=:$N linux/sandbox.sh --stop)"
fi
if [ "$MODE" = new ] && [ ! -e "$BUILDING" ]; then
    [ -e "$CHECKOUT/config.local.json" ] && [ -e "$(prefix_of)/system.reg" ] && die "$CHECKOUT's display already has a prefix, $(prefix_of): rebuild it with --rebuild"
    nonempty "$STATE/id" && die "$STATE holds accounts that ran on :$N: it isn't a new display (--rebuild, or another N)"
    nonempty "$CHROME" && die "$CHROME isn't empty: it isn't a new display (--rebuild, or another N)"
    [ -e "$CHECKOUT/config.local.json" ] || [ -n "$MACHINE" ] || die "a new display needs --machine NAME (its name on the PCs tab; unique)"
fi
if [ "$MODE" = rebuild ]; then
    [ -f "$CHECKOUT/config.local.json" ] || die "no $CHECKOUT/config.local.json: which checkout is :$N's? (--checkout DIR)"
fi
# (a new display only within this PC's limit: owner, 2026-12-02, "all mini-pcs and work-pc can have at most 2 full sandbox displays. and
#  home- can have atmost 4 ... building a new one if you are at limit inform owner and they can decide what to delete")
if [ "$MODE" = new ] && [ ! -e "$BUILDING" ]; then
    read -r have limit < <(python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import display_walls as dw; print(len(dw.displays_in_use()), dw.max_displays())" "$HERE")
    if [ "${have:-0}" -ge "${limit:-2}" ]; then
        python3 "$WALLS" space
        die "this PC has $have displays, its limit (max_displays in ~/MapleMarket/config.local.json: 2 on the Minis and WORK, 4 on the HOME PCs). Ask the owner which one to delete (linux/remove_display.sh N); nothing was built" 5
    fi
fi

# -- 2. checkout and config (new): a worktree of main on a branch of its own; PC-wide keys only from the main checkout's config
if [ ! -e "$CHECKOUT/.git" ]; then
    git -C "$MAIN" show-ref -q --verify "refs/heads/display-$N" && die "the branch display-$N exists already: pick another N, or --checkout"
    do_ git -C "$MAIN" fetch -q origin && do_ git -C "$MAIN" worktree add -q -b "display-$N" "$CHECKOUT" origin/main || die "git worktree add failed"
    do_ ln -s "$MAIN/.venv" "$CHECKOUT/.venv"
fi
[ -n "$DRY" ] || mkdir -p "$CHECKOUT/logs" "$CHECKOUT/captures"
if [ ! -f "$CHECKOUT/config.local.json" ]; then
    # (the server, the token and the PC's settings; never another display's account, machine name, prefix or roles: a buyer's keys
    #  are set by hand after, linux/NEW_PC_SETUP.md step 4)
    do_ python3 - "$MAIN/config.local.json" "$CHECKOUT/config.local.json" "$N" "$MACHINE" "$ACCOUNT" <<'EOF' || die "no config made"
import json, os, sys
src, dst, n, machine, account = sys.argv[1:]
c = json.load(open(src))
keep = ("server", "server_ip", "token", "interval_s", "launcher_command", "minimap_pinned", "ocr_threads")
out = {k: c[k] for k in keep if k in c}
out.update({"scrape_only": True, "wine_prefix": "~/.wine-nexon" + ("" if n == "5" else f"-{n}"), "machine": machine, "google_account": account})
fd = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as f:
    json.dump(out, f, indent=2)
print(f"  config: machine {machine}, prefix {out['wine_prefix']}, account {'set' if account else 'none yet'}, token {'copied' if out.get('token') else 'MISSING'}")
EOF
fi
PREFIX=$( [ -f "$CHECKOUT/config.local.json" ] && prefix_of || echo "$HOME/.wine-nexon$( [ "$N" = 5 ] || echo "-$N")")
VPN=$( [ -f "$CHECKOUT/config.local.json" ] && python3 -c "import json,sys; print(0 if json.load(open(sys.argv[1])).get('vpn_netns', True) is False else 1)" "$CHECKOUT/config.local.json" || echo 1)
say "prefix $PREFIX, Chrome $CHROME, state $STATE, $( [ "$VPN" = 1 ] && echo "VPN mm$N" || echo "no VPN (vpn_netns false)")"

# (a rebuild's dry run: the old prefix is still in place, so every step below would look done; each is shown as it will run.
#  HOME-2, 2026-12-02: "the dry run checks the OLD prefix ... and the dry run says nothing about them")
PLAN=; [ -n "$DRY" ] && [ "$MODE" = rebuild ] && [ ! -e "$BUILDING" ] && PLAN=1
# -- prerequisites of the launcher's steps, checked before anything is set aside or built: a rebuild that then stopped at the launcher
#    left the display with no launcher (Mini-1, 2026-12-02: "the real run would set the prefix aside, wineboot and winetricks a new one,
#    then stop at step 6 every time, leaving :5 with no launcher")
if [ -n "$PLAN" ] || [ "$MODE" = rebuild ] || [ ! -f "$PREFIX/$LAUNCHER/bin/nexon_client/nexon_client.exe" ]; then
    if [ "$VPN" = 1 ]; then
        vpn_signed_in; case $? in
            1) die "mm$N's VPN isn't signed in; nothing was set aside or built. The owner: sudo linux/vpn_netns.sh up $N, then sudo linux/vpn_netns.sh auth $N (approve the link it prints), or move a retired display's sign-in (linux/NEW_PC_SETUP.md, More displays, step 1). Then run this again" 4 ;;
            2) die "can't tell whether mm$N's VPN is signed in (sudo -n linux/vpn_netns.sh signed_in $N didn't answer: pull main into $CHECKOUT first); nothing was set aside or built" 4 ;;
        esac
    fi
    [ -n "$(find_installer)" ] || die "no NexonLauncherSetup.exe on this PC; nothing was set aside or built. The owner downloads it from nexon.com into ~/Downloads (or $INSTALLER), then run this again" 4
fi

# -- 3. rebuild: the old prefix set aside (its account's own marks saved first, so they can go back in: sandbox_identity.switch_markers)
if [ "$MODE" = rebuild ] && [ ! -e "$BUILDING" ]; then
    aside=$PREFIX.set-aside-$(date +%Y%m%d-%H%M)
    if [ -e "$PREFIX" ]; then
        do_ python3 "$HERE/sandbox_identity.py" save-marks "$STATE" "$PREFIX" >/dev/null
        do_ mv "$PREFIX" "$aside" && [ -z "$DRY" ] && say "old prefix set aside: $aside (kept)"
    fi
    do_ rm -f "$STATE/prefix-birth.json"
    # (a Chrome folder with another one's install value is a copy: set aside too, and the owner signs the new one in)
    if python3 -c "import sys; sys.path.insert(0, sys.argv[2]); import display_walls as dw; sys.exit(0 if dw.chrome_shares(sys.argv[1]) else 1)" \
            "$CHROME" "$HERE"; then
        do_ mv "$CHROME" "$CHROME.set-aside-$(date +%Y%m%d-%H%M)" && [ -z "$DRY" ] && say "$CHROME was a copy of another display's Chrome folder: set aside; the owner signs the new one in"
    fi
fi
[ -n "$DRY" ] || { mkdir -p "$STATE" && chmod 700 "$STATE" && echo "$MODE $(date '+%F %T')" > "$BUILDING"; }

# -- 4. the display, for wineboot's and the installers' windows: its X server only, as linux/own_display.sh starts it (not
#    own_display.sh itself, which starts the sandbox on a prefix not made yet)
build_display() {
    DISPLAY=:$N xdpyinfo >/dev/null 2>&1 && return 0
    systemd-run --user --scope -q --unit="mm$N-build-$(date +%H%M%S)" bash -c \
        "WAYLAND_DISPLAY=${WAYLAND_DISPLAY:-wayland-0} setsid nohup Xwayland :$N -geometry 1440x900 -decorate -ac -noreset >> '$CHECKOUT/logs/xwayland.log' 2>&1 < /dev/null & disown"
    for _ in $(seq 60); do DISPLAY=:$N xdpyinfo >/dev/null 2>&1 && return 0; sleep 1; done
    die "the display :$N didn't come up (logs/xwayland.log)"
}
end_build_display() {
    [ -n "$DRY" ] && return 0
    DISPLAY=:$N "$CHECKOUT/linux/sandbox.sh" --stop >/dev/null 2>&1
    local u; for u in $(systemctl --user list-units --type=scope --no-legend | awk -v n="mm$N-build-" 'index($1, n) == 1 {print $1}'); do
        systemctl --user stop "$u"; done
    pkill -f "^Xwayland :$N( |\$)"
}
[ -n "$DRY" ] || build_display

# -- 5. Wine: a new prefix (wineboot makes its own ids), the real fonts, DXVK 2.3 for the game, no Direct3D for the launcher
if [ -n "$PLAN" ] || [ ! -f "$PREFIX/system.reg" ]; then
    ls ~/.cache/wine/wine-mono-*.msi >/dev/null 2>&1 || say "no Wine Mono in ~/.cache/wine: wineboot may ask on :$N to download it (click Install there)"
    do_ mkdir -p "$PREFIX"
    say "wineboot (a new prefix)"
    [ -n "$DRY" ] || WINEPREFIX=$PREFIX DISPLAY=:$N timeout 900 wineboot -i >> "$CHECKOUT/logs/new_display.log" 2>&1 ||
        die "wineboot failed (logs/new_display.log)"
    [ -n "$DRY" ] || WINEPREFIX=$PREFIX wineserver -w
fi
if [ -n "$PLAN" ] || ! grep -qx dxvk2030 "$PREFIX/winetricks.log" 2>/dev/null; then
    say "winetricks: corefonts tahoma dxvk2030 (linux/NEW_PC_SETUP.md step 3)"
    [ -n "$DRY" ] || { WINEPREFIX=$PREFIX DISPLAY=:$N timeout 1800 winetricks -q corefonts tahoma dxvk2030 >> "$CHECKOUT/logs/new_display.log" 2>&1 &&
        for d in d3d9 d3d10core d3d11 dxgi; do
            WINEPREFIX=$PREFIX DISPLAY=:$N wine reg add 'HKCU\Software\Wine\AppDefaults\nexon_client.exe\DllOverrides' /v "*$d" /d '' /f >/dev/null 2>&1
        done && WINEPREFIX=$PREFIX wineserver -w && grep -qx dxvk2030 "$PREFIX/winetricks.log"; } || die "winetricks failed (logs/new_display.log)"
fi

# -- 6. the launcher, installed and updated inside the display's sandbox (its identity, its VPN): never from this PC's own address
if [ "$VPN" = 1 ] && ! vpn_signed_in; then
    end_build_display
    die "mm$N's VPN isn't signed in (any more). The owner: sudo linux/vpn_netns.sh auth $N (approve the link it prints), or move a retired display's sign-in (linux/NEW_PC_SETUP.md, More displays, step 1). Then run this again: it goes on from here" 4
fi
if [ -n "$PLAN" ] || [ ! -f "$PREFIX/$LAUNCHER/nexon_launcher.exe" ]; then
    if [ ! -f "$INSTALLER" ]; then
        found=$(find_installer)
        [ -n "$found" ] || { end_build_display; die "no NexonLauncherSetup.exe: download it from nexon.com into ~/Downloads (or $INSTALLER), then run this again" 4; }
        # (a dry run goes on past a missing installer: nothing to show copied; Mini-1, 2026-12-02)
        [ -z "$found" ] || { do_ mkdir -p "$(dirname "$INSTALLER")" && do_ cp "$found" "$INSTALLER" &&
            say "installer: $found ($(sha1sum "$found" | cut -c1-12)) kept in $INSTALLER"; }
    fi
    say "the Nexon launcher, installed in :$N's sandbox"
    if [ -z "$DRY" ]; then
        cp "$INSTALLER" "$PREFIX/drive_c/NexonLauncherSetup.exe"
        (cd "$CHECKOUT" && DISPLAY=:$N timeout 300 linux/sandbox.sh wine 'C:\NexonLauncherSetup.exe' /S) ||
            { end_build_display; die "the sandbox didn't start (logs/sandbox-$N.log)"; }
        for _ in $(seq 100); do
            [ -f "$PREFIX/$LAUNCHER/nexon_launcher.exe" ] && ! pgrep -f 'NexonLauncherSetup\.ex[e]' >/dev/null && break; sleep 3
        done
        [ -f "$PREFIX/$LAUNCHER/nexon_launcher.exe" ] ||
            die "the installer didn't finish by itself in 5 min: click it through on :$N (untick the options at the end), then run this again" 4
        rm -f "$PREFIX/drive_c/NexonLauncherSetup.exe"
    fi
fi
CLIENT=$PREFIX/$LAUNCHER/bin/nexon_client/nexon_client.exe
if [ -n "$PLAN" ] || [ ! -f "$CLIENT" ]; then
    say "the launcher's own update, from Nexon through :$N's sandbox (about 250 MB)"
    # Nexon's own starter, nexon_launcher.exe, downloads the launcher's UI (nexon_client.exe) and then starts it; waited for here (not
    # linux/nexon-launcher --update, which ends the download after 3 min), up to 15 min, started again only when the launcher's folder
    # stopped growing for 3 min
    start_updater() { (cd "$CHECKOUT" && DISPLAY=:$N linux/sandbox.sh wine start /d 'C:\Program Files (x86)\Nexon\Nexon Launcher' nexon_launcher.exe); }
    if [ -n "$DRY" ]; then echo "  would: start nexon_launcher.exe in the sandbox and wait for nexon_client.exe"
    else
        start_updater || { end_build_display; die "the sandbox didn't start (logs/sandbox-$N.log)"; }
        last=0 still=0
        for _ in $(seq 180); do
            sleep 5
            [ -f "$CLIENT" ] && pgrep -f 'nexon_client\.ex[e]' >/dev/null && break
            size=$(du -sm "$PREFIX/$LAUNCHER" 2>/dev/null | cut -f1)
            if [ "${size:-0}" -gt "$last" ]; then last=$size still=0; else still=$((still + 1)); fi
            if [ "$still" -ge 36 ] && ! pgrep -f 'nexon_launcher\.ex[e]' >/dev/null; then
                say "the update stopped at $last MB: starting it again"; start_updater; still=0
            fi
        done
        [ -f "$CLIENT" ] || { end_build_display; die "the launcher's update didn't finish (logs/new_display.log): run this again" 4; }
        sleep 15   # (its window's first start: let it write its first files before the sandbox ends)
    fi
fi

# -- 7. done: recorded as built fresh, checked against every other prefix here
[ -n "$DRY" ] && { echo "== dry run: nothing changed"; exit 0; }
end_build_display
python3 "$WALLS" birth "$N" "$PREFIX" | while read -r l; do say "$l"; done
rm -f "$BUILDING"
python3 "$WALLS" check "$N" "$PREFIX" | while read -r l; do say "$l"; done
aside=$(ls -d "$PREFIX".set-aside-* "$CHROME".set-aside-* 2>/dev/null | tr '\n' ' ')
[ -z "$aside" ] || say "set aside, kept for now: $aside($(du -sch $aside 2>/dev/null | tail -1 | cut -f1)). Once :$N runs again, the owner decides: linux/remove_display.sh $N --set-asides --yes"
cat <<EOF
== :$N built from nothing. Left for the owner (linux/NEW_PC_SETUP.md, "More displays"):
   - the account: "google_account" in $CHECKOUT/config.local.json (and a buyer's keys, step 4)
   - its Chrome signed in to that account: DISPLAY=:$N google-chrome --ozone-platform=x11 --user-data-dir="$CHROME" --profile-directory="Profile 2" https://accounts.google.com
     (after cd $CHECKOUT && linux/own_display.sh true with MM_DISPLAY=:$N; unless it is still signed in from before the rebuild)
   - the first launcher start, signed in, and the game installed from it:
     cd $CHECKOUT && MM_DISPLAY=:$N systemd-run --user --scope --quiet --unit=mm-launcher-$N linux/own_display.sh linux/nexon-launcher
   - then the runner, through the keeper, with MM_DISPLAY=:$N
EOF
