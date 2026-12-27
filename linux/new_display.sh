#!/bin/bash
# A game display built from nothing, walled off from every other display on this PC (owner, 2026-12-02: "each new sandbox and
# wayland display should have a full completely walled off and separate everything. so there is never any overlap. so no more
# copying any from anything in one to another when you create a new sandbox wayland"; 2026-12-03: "if there was another wayland
# sandbox existing on that pc, you should have a full wall between the two that nothing is sharing any folders or data or access
# with each other. and that it should always prompt you to ask if you want to delete the old ones fully").
#
#   linux/new_display.sh N --machine NAME [--account EMAIL] [--keep-others | --delete-others M[,M...]]
#        a new display :N (5-19): its own checkout ~/MapleMarket-N, config, Wine prefix ~/.wine-nexon-N, Chrome folder, sandbox
#        state, VPN tunnel mmN and Nexon installer (its own download, through its own tunnel). First it asks about every other
#        display on this PC: delete it fully, or keep it (walled off either way). Run where no one can answer (an agent), it stops
#        with the list (exit 6) until the owner's answer is given: --keep-others (none deleted), or --delete-others 6,7 (those
#        deleted fully, the rest kept). A deleted display's VPN sign-in moves to mmN when mmN has none
#   linux/new_display.sh N --rebuild [--checkout DIR]
#        an existing display :N: its Wine prefix made again from nothing, the old one set aside next to it (kept; the owner has it
#        deleted once the new one runs). The checkout, account, its identity and own game marks stay; so does the Chrome sign-in,
#        unless that folder is a copy of another display's. Its checkout: the one whose config names :N's prefix (refused when
#        --checkout names another display's)
#   --installer FILE   Nexon's installer from this file (a copy; checked) instead of the display's own download
#   --dry-run          what it would do; nothing changes, nothing is deleted
#   --no-launcher      a new display's launcher not started at the end (by default it is, for the owner's sign-in at once)
#
# Walled off: everything a display writes is its own and no other display can see it. Its checkout (logs, captures, market.db,
# config.local.json with its machine name and account), its Wine prefix, its Chrome folder, its sandbox state (its accounts'
# identities and game marks), its VPN namespace and Mysterium sign-in, its X server, and its copy of Nexon's installer (deleted
# once installed: two downloads of the same size differed in their bytes, 2026-12-03). Its sandbox (linux/sandbox.sh) sees
# none of the home folder but its own prefix and Chrome folder, and its own X socket, /tmp and network. Read by every display
# alike, written by none: the system's programs (Wine, Chrome), this repo's code and .venv (the main checkout's), and the public
# files winetricks and Wine install from their caches (fonts, DXVK, Wine Mono: checked against their published checksums, the same
# bytes for anyone anywhere). Never cp -a a prefix, a Chrome folder or a sandbox state folder between displays: a copy carries the
# first one's install values (linux/display_walls.py), which made HOME-1's three displays one install to the game.
#
# When it ends, the prefix is recorded as built fresh (linux/display_walls.py birth): from then on linux/sandbox.sh refuses to
# start it if it ever shares an install value with another prefix; a new display's database is loaded from the server
# (sync_client.py --bootstrap). Stopped half way (no VPN sign-in yet, a slow download): run it again; each step done is skipped.
# Exit: 0 built; 1 stopped; 2 usage; 4 stopped half way, run again once the reason is fixed; 5 at the PC's limit (max_displays);
# 6 the owner's answer about the other displays is needed.
#
# Left for the owner after it (linux/NEW_PC_SETUP.md, part 4): the display's Chrome and Google sign-in, Nexon's account pages,
# and the game's download in the launcher.
set -u
usage() { sed -n '8,21p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2; }
N=${1:-}; shift 2>/dev/null
case "$N" in [5-9]|1[0-9]) ;; *) usage ;; esac
MODE=new MACHINE= ACCOUNT= CHECKOUT= DRY= OTHERS_ANSWER= DELETE= GIVEN_INSTALLER= START_LAUNCHER=1
while [ $# -gt 0 ]; do
    case "$1" in
        --machine) MACHINE=${2:-}; shift 2 ;;
        --account) ACCOUNT=${2:-}; shift 2 ;;
        --rebuild) MODE=rebuild; shift ;;
        --checkout) CHECKOUT=${2:-}; shift 2 ;;
        --keep-others) OTHERS_ANSWER=keep; shift ;;
        --delete-others) OTHERS_ANSWER=delete DELETE=$(tr ',' ' ' <<< "${2:-}" | tr -d ':'); shift 2 ;;
        --installer) GIVEN_INSTALLER=$(realpath -m "${2:-}"); shift 2 ;;
        --dry-run) DRY=1; shift ;;
        --no-launcher) START_LAUNCHER=; shift ;;
        *) usage ;;
    esac
done
MAIN=$(realpath -m "${MM_MAIN:-$HOME/MapleMarket}")   # (the PC's own checkout: its code, .venv and PC-wide config; never a new display's)
HERE=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)   # (this script's linux/: its display_walls.py, sandbox_identity.py, ...)
WALLS=$HERE/display_walls.py
if [ -z "$CHECKOUT" ]; then
    # (an existing display's: the checkout whose config names its prefix, not one found by its number: on HOME-2 ~/MapleMarket-5
    #  is :9's, and "5 --rebuild" would have taken it: :9's prefix set aside under :5's Chrome and identity. A display from before
    #  2026-12-03 may run in the main checkout: :5 on most PCs)
    [ "$MODE" = rebuild ] && CHECKOUT=$(python3 "$WALLS" checkout "$N" 2>/dev/null)
    [ -n "$CHECKOUT" ] || CHECKOUT=$HOME/MapleMarket-$N
    [ "$MODE" = rebuild ] && [ ! -e "$CHECKOUT" ] && [ "$N" = 5 ] && CHECKOUT=$MAIN
fi
CHECKOUT=$(realpath -m "$CHECKOUT")
STATE=$HOME/.config/maple-sandbox-$N
CHROME=$HOME/.config/google-chrome-maple; [ "$N" = 5 ] || CHROME=$CHROME-$N
BUILDING=$STATE/building   # (a build of this display under way: a run again goes on with it)
BUILD=$STATE/build         # (the build's own downloads: Nexon's installer; deleted at the end)
INSTALLER=$BUILD/NexonLauncherSetup.exe
LAUNCHER="drive_c/Program Files (x86)/Nexon/Nexon Launcher"
export PATH=/opt/wine-stable/bin:$PATH WINEDEBUG=-all
say() { local l; l="$(date '+%F %T') $*"; echo "$l"; [ -d "$CHECKOUT/logs" ] && echo "$l" >> "$CHECKOUT/logs/new_display.log"; return 0; }
die() { say "STOP: $1"; [ -n "$DRY" ] && [ "${2:-1}" = 4 ] && { echo "  (dry run: going on as if done)"; return 0; }; exit "${2:-1}"; }
do_() { if [ -n "$DRY" ]; then echo "  would: $*"; else "$@"; fi; }
nonempty() { [ -e "$1" ] && [ -n "$(ls -A "$1" 2>/dev/null)" ]; }
prefix_of() { python3 -c "import json,os,sys; print(os.path.expanduser(json.load(open(sys.argv[1])).get('wine_prefix','')))" "$CHECKOUT/config.local.json"; }
sandbox_up() { local p; p=$(cat "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/maple-sandbox-$N/pid" 2>/dev/null) && kill -0 "$p" 2>/dev/null; }
runner_here() {   # (a runner or keeper whose working folder is this checkout)
    local p; for p in $(pgrep -f 'task_runner\.py|keep_runner\.sh'); do [ "$(readlink "/proc/$p/cwd")" = "$CHECKOUT" ] && return 0; done; return 1; }
VPNS=
vpn() {   # linux/vpn_netns.sh through sudo: this script's own copy, else the main checkout's, whichever this PC's sudo allows (some
    # allow only one: Mini-1, 2026-12-02, "this PC's passwordless sudo covers only linux/vpn_netns.sh"); found once, then only it
    if [ -z "$VPNS" ]; then
        local s; for s in "$HERE/vpn_netns.sh" "$MAIN/linux/vpn_netns.sh"; do
            [ -x "$s" ] && sudo -n "$s" signed_in "$N" >/dev/null 2>&1 && { VPNS=$s; break; }
        done
        [ -n "$VPNS" ] || return 2
    fi
    sudo -n "$VPNS" "$@"
}
vpn_signed_in() {   # 0: mmN's mystvpn is signed in; 1: it isn't; 2: can't tell
    local out; out=$(vpn signed_in "$N" 2>/dev/null)
    case "$out" in yes) return 0 ;; no) return 1 ;; esac
    return 2
}
# (a PC's sign-ins are passed around, never bought for a new display: owner, 2026-12-27, mini-5: "you don't need any new
#  mysterium VPN. there is 2 per mini-pc which the 2 active displays use" and "the set up is there is 3 scrapers. and 2 is active
#  at any one point in time. so you shift the 2 mysterium VPN across displays ... put that in the code so next set up you don't
#  ask me this same stupid question again". A new display's tunnel with none takes the sign-in of a stopped display here, as
#  linux/shift_follow.sh does at each turn, and joins that display's shift group (add_to_shift_group); the owner's browser
#  approval only when no stopped display here holds one)
LENT=
borrow_sign_in() {   # 0: mmN signed in with a stopped display's sign-in (LENT: that display)
    local m co run
    while IFS=$'\t' read -r m _ _ co _ _ run; do
        [ "$m" != "$N" ] && [ "$run" = stopped ] && [ ! -e "$co/shift_hold.txt" ] || continue
        [ "$(vpn signed_in "$m" 2>/dev/null)" = yes ] || continue
        say "mm$N has no Mysterium sign-in: :$m's taken (:$m is stopped; this PC's shifts pass it back at its turn)"
        vpn take "$N" "$m" 2>&1 | while read -r l; do say "  $l"; done
        vpn_signed_in && { LENT=$m; return 0; }
    done < <(python3 "$WALLS" others "$N")
    return 1
}
add_to_shift_group() {   # :N into the shift_follow timer's group of the display whose sign-in it took, so the sign-ins go round
    # all of them (5+6+7: three displays, two sign-ins); the server gives :N its shift (central_server.MINI_ROTATIONS)
    local unit=$HOME/.config/systemd/user/mm-shift-follow.service
    [ -n "$LENT" ] && [ -f "$unit" ] || return 0
    python3 - "$unit" "$LENT" "$N" <<'EOF' && systemctl --user daemon-reload && say "shift timer: :$N in the group of :$LENT ($unit)"
import re, sys
unit, lent, n = sys.argv[1:]
text = open(unit).read()
def fix(line):
    out = []
    for t in line.split(" "):
        if re.fullmatch(r"\d+(\+\d+)*", t) and lent in t.split("+") and n not in t.split("+"):
            t += "+" + n
        out.append(t)
    return " ".join(out)
new = "\n".join(fix(l) if l.startswith("ExecStart=") else l for l in text.split("\n"))
if new == text:
    sys.exit(1)
open(unit, "w").write(new)
EOF
}
wine_running() { pgrep -f "^[A-Z]:.*$1" >/dev/null; }   # (a Windows program in a prefix: its command line starts with its drive;
# a pattern without the anchor matched this script's own caller, whose command line named the installer: 5 min lost, 2026-12-03)

echo "== display :$N, $MODE$( [ -n "$DRY" ] && echo ' (dry run: nothing changes)'), checkout $CHECKOUT"

# -- 1. what may be built here
if sandbox_up || runner_here; then
    die ":$N is running (its sandbox or a runner in $CHECKOUT): stop it first (in $CHECKOUT: touch stop_after_pass.txt, or .venv/bin/python tools/stop_runner.py; then DISPLAY=:$N linux/sandbox.sh --stop)"
fi
[ -f "$MAIN/config.local.json" ] && python3 -c "import json,sys; t=json.load(open(sys.argv[1])).get('token') or ''; sys.exit(0 if t and not t.startswith('<') else 1)" "$MAIN/config.local.json" ||
    die "the PC's config $MAIN/config.local.json has no token: linux/NEW_PC_SETUP.md part 3 first"
if [ "$MODE" = new ] && [ ! -e "$BUILDING" ]; then
    [ "$CHECKOUT" = "$MAIN" ] && die "a display never runs in the PC's own checkout $MAIN: a new display has its own, $HOME/MapleMarket-$N"
    [ -e "$CHECKOUT/config.local.json" ] && [ -e "$(prefix_of)/system.reg" ] && die "$CHECKOUT's display already has a prefix, $(prefix_of): rebuild it with --rebuild"
    nonempty "$STATE/id" && die "$STATE holds accounts that ran on :$N: it isn't a new display (--rebuild, or another N)"
    nonempty "$CHROME" && die "$CHROME isn't empty: it isn't a new display (--rebuild, or another N)"
    [ -e "$CHECKOUT/config.local.json" ] || [ -n "$MACHINE" ] || die "a new display needs --machine NAME (its name to the server; never used before)"
    # (letters, digits, - and _ only: the server refuses any other machine name, every upload a 400: mini-4 :8 as "mini-4.1",
    #  2026-12-03. The PCs tab shows a machine under a name of the owner's choosing, central_server.PC_NAMES: mini-4-8 as mini-4.1)
    [ -z "$MACHINE" ] || [[ "$MACHINE" =~ ^[A-Za-z0-9_-]+$ ]] ||
        die "the machine name '$MACHINE' has more than letters, digits, - and _: the server refuses it. Use <pc>-$N (e.g. mini-4-$N); the PCs tab's own name for it (e.g. mini-4.1) is set on the server, central_server.py PC_NAMES"
fi
if [ "$MODE" = rebuild ]; then
    [ -f "$CHECKOUT/config.local.json" ] || die "no $CHECKOUT/config.local.json: which checkout is :$N's? (--checkout DIR)"
    owner=$(python3 "$WALLS" whose "$CHECKOUT" 2>/dev/null)
    [ -z "$owner" ] || [ "$owner" = "$N" ] ||
        die "$CHECKOUT is :$owner's checkout (its config names :$owner's prefix), not :$N's: nothing set aside or built. :$N's is the one python3 linux/display_walls.py checkout $N prints (--checkout DIR)"
fi

# -- 2. the other displays on this PC: each deleted fully, or kept; the owner's answer, never a guess
if [ "$MODE" = new ] && [ ! -e "$BUILDING" ]; then
    mapfile -t others < <(python3 "$WALLS" others "$N")
    if [ ${#others[@]} -eq 0 ]; then
        say "no other display on this PC"
    else
        echo "-- the other displays on this PC (each walled off from :$N; deleting one removes its Wine prefix, Chrome folder, sandbox"
        echo "   identity and game marks, checkout and VPN tunnel for good):"
        for o in "${others[@]}"; do
            IFS=$'\t' read -r m acct mach co sz used run <<< "$o"
            printf '   :%s  account %s, machine %s, %s, %s, last used %s, %s\n' "$m" "$acct" "$mach" "$co" "$sz" "$used" "$run"
        done
        if [ -z "$OTHERS_ANSWER" ] && [ -t 0 ] && [ -t 1 ]; then   # (the owner at this terminal: asked one by one, then once more)
            DELETE=
            for o in "${others[@]}"; do
                IFS=$'\t' read -r m acct mach _ _ _ run <<< "$o"
                read -r -p "   Delete :$m ($acct, $mach) fully? It can't be undone. [y/N] " a < /dev/tty
                case "$a" in y|Y|yes|YES) DELETE="$DELETE $m" ;; esac
            done
            if [ -n "$DELETE" ]; then
                read -r -p "   Delete$(for m in $DELETE; do printf ' :%s' "$m"; done) now? Type yes: " a < /dev/tty
                [ "$a" = yes ] || die "nothing deleted, nothing built (answered no)"
            fi
            OTHERS_ANSWER=asked
        fi
        if [ -z "$OTHERS_ANSWER" ]; then
            die "ask the owner about each display above: delete it fully, or keep it. Then run this again with --keep-others (none deleted) or --delete-others M[,M...] (those deleted, the rest kept). Nothing was built or deleted" 6
        fi
        for m in $DELETE; do
            line=$(printf '%s\n' "${others[@]}" | awk -F'\t' -v m="$m" '$1 == m')
            [ -n "$line" ] || die ":$m isn't one of the other displays here: nothing deleted, nothing built"
            IFS=$'\t' read -r _ _ _ co _ _ run <<< "$line"
            [ "$run" = stopped ] || die ":$m is running: stop it first (its runner, then DISPLAY=:$m linux/sandbox.sh --stop, then its window); nothing deleted, nothing built"
        done
        for m in $DELETE; do
            co=$(printf '%s\n' "${others[@]}" | awk -F'\t' -v m="$m" '$1 == m {print $4}')
            say "deleting :$m fully (the owner's answer)"
            do_ "$HERE/remove_display.sh" "$m" $( [ "$co" != - ] && echo --checkout "$co") --yes || die "deleting :$m failed: nothing built"
            # (its VPN sign-in to the new display's tunnel, when that has none: no new browser approval for the owner)
            if [ -z "$DRY" ] && [ "$(vpn signed_in "$N" 2>/dev/null)" = no ] && [ "$(vpn signed_in "$m" 2>/dev/null)" = yes ]; then
                vpn take "$N" "$m" | while read -r l; do say "$l"; done
            fi
        done
        [ -z "$DELETE" ] && say "kept: every other display (the owner's answer)"
    fi
fi

# -- 3. this PC's limit, once the owner's deletions are done (owner, 2026-12-02: "all mini-pcs and work-pc can have at most 2 full
#    sandbox displays. and home- can have atmost 4 ... building a new one if you are at limit inform owner and they can decide what
#    to delete")
if [ "$MODE" = new ] && [ ! -e "$BUILDING" ]; then
    read -r have limit < <(python3 -c "import sys; sys.path.insert(0, sys.argv[1]); import display_walls as dw; print(len(dw.displays_in_use()), dw.max_displays())" "$HERE")
    [ -n "$DRY" ] && have=$(( ${have:-0} - $(wc -w <<< "$DELETE") ))
    if [ "${have:-0}" -ge "${limit:-2}" ]; then
        python3 "$WALLS" space
        die "this PC has $have displays, its limit (max_displays in $MAIN/config.local.json: 3 on the Minis, 2 on WORK, 4 on the HOME PCs). Ask the owner which one to delete (--delete-others M); nothing was built" 5
    fi
fi

# -- 4. its name: never another checkout's here, never one the server has data from (a new database numbers its rows from 1 again,
#    and under an old name they would overwrite that machine's: sync_client.bootstrap refuses it)
if [ "$MODE" = new ] && [ ! -e "$BUILDING" ] && [ -n "$MACHINE" ]; then
    python3 - "$MACHINE" "$CHECKOUT" <<'EOF' || die "the machine name '$MACHINE' is another checkout's on this PC: pick another (--machine)"
import glob, json, os, sys
name, mine = sys.argv[1].lower(), os.path.realpath(sys.argv[2])
for cfg in glob.glob(os.path.expanduser("~/*/config.local.json")):
    if os.path.realpath(os.path.dirname(cfg)) != mine and (json.load(open(cfg)).get("machine") or "").lower() == name:
        sys.exit(1)
EOF
    (cd "$MAIN" && .venv/bin/python - "$MACHINE" <<'EOF'); rc=$?
import json, sys
import sync_client as sc
c = json.load(open("config.local.json"))
names = [u["machine"] for u in sc.get(c, "/api/status")["uploads"]]
sys.exit(3 if sys.argv[1] in names else 0)
EOF
    case $rc in
        0) say "machine name '$MACHINE': free on the server" ;;
        3) die "the server has data from machine '$MACHINE' already: a new display needs a name never used before (--machine)" ;;
        *) die "couldn't ask the server about '$MACHINE' (the token in $MAIN/config.local.json? the network?): nothing built" ;;
    esac
fi

# -- 5. checkout and config (new): a worktree of main on a branch of its own; PC-wide keys only from the main checkout's config
if [ ! -e "$CHECKOUT/.git" ]; then
    git -C "$MAIN" show-ref -q --verify "refs/heads/display-$N" && die "the branch display-$N exists already: pick another N, or --checkout"
    do_ git -C "$MAIN" fetch -q origin && do_ git -C "$MAIN" worktree add -q -b "display-$N" "$CHECKOUT" origin/main || die "git worktree add failed"
    do_ ln -s "$MAIN/.venv" "$CHECKOUT/.venv"   # (the PC's Python and its packages: code, read only, nothing of a display's)
fi
[ -n "$DRY" ] || mkdir -p "$CHECKOUT/logs" "$CHECKOUT/captures"
if [ ! -f "$CHECKOUT/config.local.json" ]; then
    # (its own file, never a link: the server, the token and the PC's settings, then its own name, account and prefix; a buyer's
    #  keys are set by hand after, linux/NEW_PC_SETUP.md part 4)
    do_ python3 - "$MAIN/config.local.json" "$CHECKOUT/config.local.json" "$N" "$MACHINE" "$ACCOUNT" <<'EOF' || die "no config made"
import json, os, sys
src, dst, n, machine, account = sys.argv[1:]
c = json.load(open(src))
keep = ("server", "server_ip", "token", "interval_s", "launcher_command", "minimap_pinned", "ocr_threads")
out = {k: c[k] for k in keep if k in c}
out.update({"scrape_only": True, "wine_prefix": f"~/.wine-nexon-{n}", "machine": machine, "google_account": account})
fd = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as f:
    json.dump(out, f, indent=2)
print(f"  config: machine {machine}, prefix {out['wine_prefix']}, account {'set' if account else 'none yet'}, token {'copied' if out.get('token') else 'MISSING'}")
EOF
fi
[ -L "$CHECKOUT/config.local.json" ] && die "$CHECKOUT/config.local.json is a link to another checkout's config: a display has its own (move the link away, run this again)"
PREFIX=$( [ -f "$CHECKOUT/config.local.json" ] && prefix_of || echo "$HOME/.wine-nexon-$N")
# (this PC's own line only for a buyer/seller whose config says "vpn_netns": false, home_line.py; anything else, an error too: its VPN)
VPN=1; [ -f "$CHECKOUT/config.local.json" ] && [ "$(python3 "$HERE/../home_line.py" "$CHECKOUT/config.local.json")" = home ] && VPN=0
say "prefix $PREFIX, Chrome $CHROME, state $STATE, $( [ "$VPN" = 1 ] && echo "VPN mm$N" || echo "no VPN (vpn_netns false)")"

# (a rebuild's dry run: the old prefix is still in place, so every step below would look done; each is shown as it will run.
#  HOME-2, 2026-12-02: "the dry run checks the OLD prefix ... and the dry run says nothing about them")
PLAN=; [ -n "$DRY" ] && [ "$MODE" = rebuild ] && [ ! -e "$BUILDING" ] && PLAN=1
# -- 6. the launcher's prerequisites, before anything is set aside or built: the VPN signed in, and this display's own installer,
#    downloaded through its own tunnel (a rebuild that then stopped at the launcher left the display with no launcher, Mini-1,
#    2026-12-02)
[ -n "$DRY" ] || { mkdir -p "$STATE" && chmod 700 "$STATE"; }
if [ -n "$PLAN" ] || [ "$MODE" = rebuild ] || [ ! -f "$PREFIX/$LAUNCHER/bin/nexon_client/nexon_client.exe" ]; then
    if [ "$VPN" = 1 ]; then
        vpn_signed_in; r=$?
        if [ $r = 1 ] && [ -z "$DRY" ] && [ "$MODE" = new ]; then borrow_sign_in && r=0
        elif [ $r = 1 ] && [ -n "$DRY" ]; then say "  would: take the sign-in of a stopped display here, if one holds one"; r=0; fi
        case $r in
            1) die "mm$N's VPN isn't signed in and no stopped display here holds a sign-in to take; nothing was set aside or built. The owner: sudo linux/vpn_netns.sh up $N, then sudo linux/vpn_netns.sh auth $N (approve the link it prints). Then run this again" 4 ;;
            2) die "can't tell whether mm$N's VPN is signed in (sudo -n linux/vpn_netns.sh signed_in $N didn't answer: pull main into $MAIN first); nothing was set aside or built" 4 ;;
        esac
    fi
    if [ ! -f "$PREFIX/$LAUNCHER/nexon_launcher.exe" ] || [ -n "$PLAN" ] || [ "$MODE" = rebuild ]; then
        if [ ! -f "$INSTALLER" ] || ! python3 "$HERE/nexon_installer.py" check "$INSTALLER" >/dev/null; then
            do_ mkdir -p "$BUILD"
            if [ -n "$GIVEN_INSTALLER" ]; then
                say "installer: $GIVEN_INSTALLER (given), copied for :$N"
                do_ cp "$GIVEN_INSTALLER" "$INSTALLER" || die "can't copy $GIVEN_INSTALLER"
            elif [ "$VPN" = 1 ]; then
                say "installer: :$N's own download, from Nexon through mm$N"
                do_ vpn up "$N" >/dev/null
                do_ vpn connect "$N" >/dev/null || die "mm$N didn't connect (sudo linux/vpn_netns.sh connect $N says why); nothing was set aside or built" 4
                do_ vpn fetch "$N" "$(python3 "$HERE/nexon_installer.py" url)" "$INSTALLER" || die "the installer's download through mm$N failed; nothing was set aside or built. Run this again" 4
            else
                say "installer: :$N's own download, from Nexon (no VPN: a buyer)"
                do_ curl -sS --fail -L --max-time 900 --retry 2 -A 'Mozilla/5.0' -o "$INSTALLER" "$(python3 "$HERE/nexon_installer.py" url)" ||
                    die "the installer's download failed; nothing was set aside or built. Run this again" 4
            fi
            if [ -z "$DRY" ]; then
                chk=$(python3 "$HERE/nexon_installer.py" check "$INSTALLER") || { rm -f "$INSTALLER"; die "$chk; nothing was set aside or built" 4; }
                say "installer: $chk"
            fi
        fi
    fi
fi

# -- 7. rebuild: the old prefix set aside (its account's own marks saved first, so they can go back in: sandbox_identity.switch_markers)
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
[ -n "$DRY" ] || echo "$MODE $(date '+%F %T')" > "$BUILDING"

# -- 8. the display, for wineboot's and the installers' windows: its X server only, as linux/own_display.sh starts it (not
#    own_display.sh itself, which starts the sandbox on a prefix not made yet)
build_display() {
    DISPLAY=:$N xdpyinfo >/dev/null 2>&1 && return 0
    systemd-run --user --scope -q --unit="mm$N-build-$(date +%H%M%S)" bash -c \
        "WAYLAND_DISPLAY=${WAYLAND_DISPLAY:-wayland-0} setsid nohup Xwayland :$N -geometry 1440x900 -decorate -ac -noreset >> '$CHECKOUT/logs/xwayland.log' 2>&1 < /dev/null & disown"
    # (its socket file, not only its answer: the sandbox binds /tmp/.X11-unix/XN, and on Mini-5 2026-12-02 the first start
    #  found no such file yet: "bwrap: Can't find source path /tmp/.X11-unix/X7")
    for _ in $(seq 60); do DISPLAY=:$N xdpyinfo >/dev/null 2>&1 && [ -S "/tmp/.X11-unix/X$N" ] && return 0; sleep 1; done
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

# -- 9. Wine: a new prefix (wineboot makes its own ids), the real fonts, DXVK 2.3 for the game, no Direct3D for the launcher
if [ -n "$PLAN" ] || [ ! -f "$PREFIX/system.reg" ]; then
    ls ~/.cache/wine/wine-mono-*.msi >/dev/null 2>&1 || say "no Wine Mono in ~/.cache/wine: wineboot may ask on :$N to download it (click Install there)"
    do_ mkdir -p "$PREFIX"
    say "wineboot (a new prefix)"
    [ -n "$DRY" ] || WINEPREFIX=$PREFIX DISPLAY=:$N timeout 900 wineboot -i >> "$CHECKOUT/logs/new_display.log" 2>&1 ||
        die "wineboot failed (logs/new_display.log)"
    [ -n "$DRY" ] || WINEPREFIX=$PREFIX wineserver -w
fi
if [ -n "$PLAN" ] || ! grep -qx dxvk2030 "$PREFIX/winetricks.log" 2>/dev/null; then
    say "winetricks: corefonts tahoma dxvk2030"
    [ -n "$DRY" ] || { WINEPREFIX=$PREFIX DISPLAY=:$N timeout 1800 winetricks -q corefonts tahoma dxvk2030 >> "$CHECKOUT/logs/new_display.log" 2>&1 &&
        for d in d3d9 d3d10core d3d11 dxgi; do
            WINEPREFIX=$PREFIX DISPLAY=:$N wine reg add 'HKCU\Software\Wine\AppDefaults\nexon_client.exe\DllOverrides' /v "*$d" /d '' /f >/dev/null 2>&1
        done && WINEPREFIX=$PREFIX wineserver -w && grep -qx dxvk2030 "$PREFIX/winetricks.log"; } || die "winetricks failed (logs/new_display.log)"
fi

# -- 10. the launcher, installed and updated inside the display's sandbox (its identity, its VPN): never from this PC's own address
if [ "$VPN" = 1 ] && ! vpn_signed_in; then
    end_build_display
    die "mm$N's VPN isn't signed in (any more). The owner: sudo linux/vpn_netns.sh auth $N (approve the link it prints). Then run this again: it goes on from here" 4
fi
if [ -n "$PLAN" ] || [ ! -f "$PREFIX/$LAUNCHER/nexon_launcher.exe" ]; then
    say "the Nexon launcher, installed in :$N's sandbox"
    if [ -z "$DRY" ]; then
        [ -f "$INSTALLER" ] || { end_build_display; die "no installer in $BUILD: run this again (it downloads one)" 4; }
        cp "$INSTALLER" "$PREFIX/drive_c/NexonLauncherSetup.exe"
        (cd "$CHECKOUT" && DISPLAY=:$N timeout 300 linux/sandbox.sh wine 'C:\NexonLauncherSetup.exe' /S) ||
            { end_build_display; die "the sandbox didn't start (logs/sandbox-$N.log)"; }
        for _ in $(seq 100); do
            [ -f "$PREFIX/$LAUNCHER/nexon_launcher.exe" ] && ! wine_running 'NexonLauncherSetup\.exe' && break; sleep 3
        done
        [ -f "$PREFIX/$LAUNCHER/nexon_launcher.exe" ] ||
            die "the installer didn't finish by itself in 5 min: click it through on :$N (untick the options at the end), then run this again" 4
        rm -f "$PREFIX/drive_c/NexonLauncherSetup.exe"
    fi
fi
CLIENT=$PREFIX/$LAUNCHER/bin/nexon_client/nexon_client.exe
# (and the launcher's downloader, which the update writes after the UI already runs: mini-2 :16, 2026-12-25, ended at the UI and
#  without it; its launcher said "Verifying" for good, its log "spawn ...\nexon_runtime.exe ENOENT" every 5 s, until
#  linux/nexon-launcher --update in its sandbox)
RUNTIME=$PREFIX/$LAUNCHER/nexon_runtime.exe
if [ -n "$PLAN" ] || [ ! -f "$CLIENT" ] || [ ! -f "$RUNTIME" ]; then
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
            [ -f "$CLIENT" ] && [ -f "$RUNTIME" ] && wine_running 'nexon_client\.exe' && break
            size=$(du -sm "$PREFIX/$LAUNCHER" 2>/dev/null | cut -f1)
            if [ "${size:-0}" -gt "$last" ]; then last=$size still=0; else still=$((still + 1)); fi
            if [ "$still" -ge 36 ] && ! wine_running 'nexon_launcher\.exe'; then
                say "the update stopped at $last MB: starting it again"; start_updater; still=0
            fi
        done
        [ -f "$CLIENT" ] && [ -f "$RUNTIME" ] || { end_build_display; die "the launcher's update didn't finish (logs/new_display.log): run this again" 4; }
        sleep 15   # (its window's first start: let it write its first files before the sandbox ends)
    fi
fi

# -- 11. done: recorded as built fresh, checked against every other prefix here; the build's downloads deleted; a new display's
#    database loaded from the server
[ -n "$DRY" ] && { echo "== dry run: nothing changed"; exit 0; }
end_build_display
# (the build's exits carried Nexon's downloads, no account: forgotten, so the account's first start makes its own connection.
#  That exit may be one another display has or had: owner, 2026-12-07, "im ok with overlap mysterium vpn ip addresses. please
#  do not have a rule against that in the future". A rebuild keeps the account's own)
if [ "$MODE" = new ] && [ "$VPN" = 1 ]; then
    (cd "$CHECKOUT" && .venv/bin/python vpn_quality.py refresh >/dev/null 2>&1)   # (the unreliable exits, as the server has them)
    vpn forget "$N" >/dev/null 2>&1 && say "mm$N's build exits forgotten: its first start makes its own connection" ||
        say "mm$N's build exits couldn't be forgotten (sudo linux/vpn_netns.sh forget $N): its first start may take one of them"
fi
add_to_shift_group
python3 "$WALLS" birth "$N" "$PREFIX" "$INSTALLER" | while read -r l; do say "$l"; done   # (the installer's sha256 recorded: one file for two displays shows)
rm -f "$BUILDING"
rm -rf "$BUILD"
python3 "$WALLS" check "$N" "$PREFIX" | while read -r l; do say "$l"; done
if [ "$MODE" = new ] && [ ! -f "$CHECKOUT/market.db" ]; then
    (cd "$CHECKOUT" && .venv/bin/python sync_client.py --bootstrap 2>&1 | tail -1) | while read -r l; do say "database: $l"; done
fi
# (every game PC runs the desktop's extras off: owner, 2026-12-12, linux-B: "switch off all the gnome extras and have that as
#  a default setting"; user-level, no sudo; never the desktop's Chrome; linux/memtrim.sh --undo puts them back)
"$HERE/memtrim.sh" --apply 2>&1 | while read -r l; do say "memory: $l"; done
"$HERE/memtrim.sh" --check >/dev/null && say "memory: the desktop's extras off (linux/memtrim.sh)"
aside=$(ls -d "$PREFIX".set-aside-* "$CHROME".set-aside-* 2>/dev/null | tr '\n' ' ')
[ -z "$aside" ] || say "set aside, kept for now: $aside($(du -sch $aside 2>/dev/null | tail -1 | cut -f1)). Once :$N runs again, the owner decides: linux/remove_display.sh $N --set-asides --yes"
# (a new display's launcher started straight away, so its window is up for the owner's sign-in the moment the build ends;
#  owner, 2026-12-17, mini-1 :8: "you should have done that as soon as possible and automatically. fix the code to make that
#  happen". sbin in PATH: an agent's session may lack it, and the sandbox's fence needs nft. --no-launcher: not started)
LAUNCHED=
if [ "$MODE" = new ] && [ -n "$START_LAUNCHER" ]; then
    (cd "$CHECKOUT" && PATH="$HOME/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin" MM_DISPLAY=:$N \
        setsid nohup systemd-run --user --scope --quiet --unit="mm$N-launcher-$(date +%H%M%S)" linux/own_display.sh linux/nexon-launcher \
        >> logs/launcher_start.log 2>&1 < /dev/null &) &&
        LAUNCHED=1 && say "the launcher started on :$N for the owner's sign-in (its window: Xwayland on :$N; log $CHECKOUT/logs/launcher_start.log)"
fi
cat <<EOF
== :$N built from nothing, walled off. Next (linux/NEW_PC_SETUP.md, part 4, from step 4.4):
   - $( [ -n "$LAUNCHED" ] && echo "its launcher is starting now (a minute or so); again if closed:" || echo "start it with the launcher:")
       cd $CHECKOUT && MM_DISPLAY=:$N systemd-run --user --scope --quiet --unit=mm$N-launcher-\$(date +%H%M%S) linux/own_display.sh linux/nexon-launcher
   - the owner, in its window: Chrome's first-run terms, the Google sign-in ($(python3 -c "import json,sys; print(json.load(open(sys.argv[1])).get('google_account') or 'its account')" "$CHECKOUT/config.local.json")), Nexon's account pages (MapleStory itself: the runner's first start downloads it)
   - the runner through the keeper with MM_DISPLAY=:$N: on an account with no character it makes one and walks it to the FM
     itself (new_account.py, new-to-fm/new_to_fm.py), then scrapes
   - check it: MM_DISPLAY=:$N linux/setup_own_display.sh (in $CHECKOUT); once its sandbox runs, python3 linux/sandbox_audit.py :$N
     there: its own Windows user, LAN address, board of this CPU's era and the card's own name (winuser, lan, board, gpu),
     all made for a new account at its first start
EOF
