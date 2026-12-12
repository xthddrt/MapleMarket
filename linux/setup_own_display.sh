#!/bin/bash
# One game display's check, run in its own checkout (linux/NEW_PC_SETUP.md, part 4): what is ready and what is left, each TODO
# with the command that does it. Changes nothing but making the checkout's logs/ and captures/ folders, and the launcher's link
# in ~/.local/bin. Safe to run again and again.
#
#   cd ~/MapleMarket-N && MM_DISPLAY=:N linux/setup_own_display.sh
#
# Walled off (owner, 2026-12-03: "a full wall between the two that nothing is sharing any folders or data or access"): the
# display's config.local.json is its own file, never a link to another checkout's (this script made such links until
# 2026-12-03), and its Wine prefix, Chrome folder and sandbox state are its own (linux/display_walls.py check).
cd "$(dirname "$0")/.." || exit 1
HERE=$PWD
MAIN=${MM_MAIN:-$HOME/MapleMarket}
DISPLAY_N=${MM_DISPLAY:-:5}; N=${DISPLAY_N#:}
case "$N" in [5-9]|1[0-9]) ;; *) echo "MM_DISPLAY=:N, N 5-19" >&2; exit 2 ;; esac
CHROME=$HOME/.config/google-chrome-maple; [ "$N" = 5 ] || CHROME=$CHROME-$N
ok() { echo "  ok    $*"; }
fix() { echo "  fixed $*"; }
todo() { echo "  TODO  $*"; TODO=$((TODO+1)); }
TODO=0
echo "== display $DISPLAY_N, checkout $HERE"
[ "$(realpath "$HERE")" = "$(realpath -m "$MAIN")" ] &&
    echo "  note  $HERE is the PC's own checkout: a display built since 2026-12-03 has its own, ~/MapleMarket-$N (linux/new_display.sh)"

echo "-- programs"
for p in Xwayland xdpyinfo xwininfo wine winetricks google-chrome python3 bwrap pasta curl openssl git; do
    command -v "$p" >/dev/null && ok "$p" || todo "$p is missing (linux/NEW_PC_SETUP.md, part 1)"
done
# (xdotool: no program here runs it, only a person following 4.4's keyboard-focus step; HOME-1, HOME-2, Mini-1 and Mini-5,
#  2026-12-03: a TODO on every display of PCs that ran for weeks without it)
command -v xdotool >/dev/null && ok xdotool ||
    echo "  note  xdotool isn't installed: only by hand, 4.4's keyboard-focus step (sudo apt install xdotool)"
command -v wine >/dev/null && { v=$(wine --version 2>/dev/null); case "$v" in wine-1[01].*) ok "$v";; *) todo "Wine is $v: Wine 10 or 11 is needed";; esac; }

echo "-- this display's own files"
mkdir -p logs captures && ok "logs/ and captures/"
if [ -L config.local.json ]; then
    todo "config.local.json is a link to $(readlink -f config.local.json): a display has its own file (build it with linux/new_display.sh $N, or replace the link by a copy with its own machine, account and prefix)"
elif [ ! -f config.local.json ]; then
    todo "no config.local.json: build this display with linux/new_display.sh $N --machine NAME --account EMAIL (part 4)"
fi
PREFIX= VPN=1
if [ -f config.local.json ]; then
    PREFIX=$(python3 - <<'EOF'
import json, os, sys
c = json.load(open("config.local.json"))
bad = []
if not c.get("token") or str(c["token"]).startswith("<"):
    bad.append("token (the server's: NEW_PC_SETUP.md part 3)")
for k in ("machine", "google_account", "wine_prefix"):
    if not c.get(k):
        bad.append(k)
import re
if c.get("machine") and not re.fullmatch(r"[A-Za-z0-9_-]+", c["machine"]):
    bad.append(f"machine '{c['machine']}': letters, digits, - and _ only (the server refuses it: every upload HTTP 400; "
               "the PCs tab's own name is central_server.py PC_NAMES)")
if not str(c.get("launcher_command", "")).endswith("nexon-launcher"):
    bad.append("launcher_command (~/.local/bin/nexon-launcher)")
if c.get("minimap_pinned") is not True:
    bad.append("minimap_pinned (true)")
print(("  ok    config.local.json: machine %s, account %s, %s" % (c.get("machine"), c.get("google_account"),
       "buyer" if c.get("scrape_only") is False else "scraper")) if not bad else "  TODO  config.local.json: " + ", ".join(bad),
      file=sys.stderr)
print(os.path.expanduser(c.get("wine_prefix") or ""))
sys.exit(1 if bad else 0)
EOF
    ) || TODO=$((TODO+1))
    VPN=1; [ "$(python3 home_line.py config.local.json)" = home ] && VPN=0   # (this PC's own line: only a buyer/seller, home_line.py)
fi
if [ -x .venv/bin/python ]; then ok ".venv$( [ -L .venv ] && echo " (the PC's: $(readlink .venv))")"
else todo "no .venv: ln -s $MAIN/.venv .venv (the PC's Python, part 2)"
fi
if [ "$(readlink -f "$HOME/.local/bin/nexon-launcher")" = "$(readlink -f "$MAIN/linux/nexon-launcher")" ]; then
    ok "~/.local/bin/nexon-launcher -> $(readlink -f "$HOME/.local/bin/nexon-launcher")"
else mkdir -p "$HOME/.local/bin" && ln -sf "$MAIN/linux/nexon-launcher" "$HOME/.local/bin/nexon-launcher" && fix "~/.local/bin/nexon-launcher -> $MAIN/linux/nexon-launcher"
fi
[ -f market.db ] && ok "market.db" || todo "no market.db: .venv/bin/python sync_client.py --bootstrap (here; needs a machine name the server has no data from)"

echo "-- walls (linux/display_walls.py)"
if [ -n "$PREFIX" ] && [ -f "$PREFIX/system.reg" ]; then
    out=$(python3 linux/display_walls.py check "$N" "$PREFIX"); rc=$?
    case $rc in
        0) ok "$(head -1 <<< "$out")" ;;
        3) todo "$(head -1 <<< "$out")" ;;
        *) todo "$(head -1 <<< "$out")"; sed -n '2,$p' <<< "$out" | sed 's/^/        /' ;;
    esac
else todo "no Wine prefix at ${PREFIX:-?}: linux/new_display.sh $N (part 4)"
fi

echo "-- the game"
[ -n "$PREFIX" ] && [ -f "$PREFIX/drive_c/Program Files (x86)/Nexon/Nexon Launcher/bin/nexon_client/nexon_client.exe" ] &&
    ok "the Nexon launcher" || todo "no Nexon launcher in the prefix: linux/new_display.sh $N goes on where it stopped"
[ -n "$PREFIX" ] && [ -f "$PREFIX/drive_c/Nexon/Library/maplestorycw/appdata/MapleStory.exe" ] && ok "MapleStory installed" ||
    echo "  note  MapleStory isn't installed yet: the runner's first start downloads it (the launcher's MapleStory tab, Classic World, DOWNLOAD; account_recover_mac.play)"

echo "-- the VPN (mm$N)"
if [ "$VPN" = 0 ]; then ok "none: vpn_netns false (a buyer)"
else
    case "$(sudo -n linux/vpn_netns.sh signed_in "$N" 2>/dev/null || sudo -n "$MAIN/linux/vpn_netns.sh" signed_in "$N" 2>/dev/null)" in
        yes) ok "mm$N signed in to Mysterium" ;;
        no) todo "mm$N isn't signed in: sudo linux/vpn_netns.sh up $N, then the owner approves sudo linux/vpn_netns.sh auth $N (part 4, step 4.2)" ;;
        *) todo "can't ask linux/vpn_netns.sh through sudo (passwordless sudo: part 1)" ;;
    esac
fi

echo "-- the display"
if DISPLAY=$DISPLAY_N xdpyinfo >/dev/null 2>&1; then
    ok "$DISPLAY_N is up"
    ps -eo args | grep -q "[X]wayland $DISPLAY_N .*-noreset" && ok "$DISPLAY_N runs with -noreset" ||
        todo "$DISPLAY_N runs without -noreset (it will pop over the desktop): close its window; own_display.sh starts it right"
else ok "$DISPLAY_N is not up (linux/own_display.sh starts it)"
fi

echo "-- its Chrome ($CHROME)"
python3 - "$CHROME" "$HERE/config.local.json" <<'EOF' || TODO=$((TODO+1))
import json, os, sys
d, cfg = sys.argv[1:]
account = ((json.load(open(cfg)).get("google_account") if os.path.isfile(cfg) else "") or "").lower()
for prof in sorted(os.listdir(d)) if os.path.isdir(d) else []:
    p = os.path.join(d, prof, "Preferences")
    if os.path.exists(p):
        emails = [(a.get("email") or "").lower() for a in json.load(open(p)).get("account_info", [])]
        if account and account in emails:
            print(f"  ok    signed in to {account} ({prof})")
            sys.exit(0)
print(f"  TODO  sign this display's Chrome in to {account or 'its google_account'}: the owner, in the display's window, at the")
print("        launcher's first \"Continue with Google\" (part 4, step 4.4). Never copy a signed-in Chrome folder here.")
sys.exit(1)
EOF

# (every game PC runs the desktop's extras off: owner, 2026-12-12, linux-B: "switch off all the gnome extras and have that as
#  a default setting of todo in the set up guide"; linux/NEW_PC_SETUP.md part 1, step 7)
echo "-- this PC's memory (linux/memtrim.sh)"
TRIM=$HERE/linux/memtrim.sh; [ -x "$TRIM" ] || TRIM=$MAIN/linux/memtrim.sh
if [ ! -x "$TRIM" ]; then todo "no linux/memtrim.sh in $HERE or $MAIN: git pull there"
elif left=$("$TRIM" --check); then ok "the desktop's extras off"
else todo "the desktop's extras are on ($(echo "$left" | tr '\n' ',' | sed 's/,$//; s/,/, /g')): linux/memtrim.sh --apply (no sudo; part 1, step 7)"
fi
# (a PC of 8 GB, the Minis, runs compressed swap: owner, 2026-12-12; linux/MINI_PC_MEMORY.md, step 2)
if [ "$(awk '/^MemTotal:/ {print int($2 / 1048576)}' /proc/meminfo)" -lt 12 ]; then
    ZRAM=$HERE/linux/zram.sh; [ -x "$ZRAM" ] || ZRAM=$MAIN/linux/zram.sh
    if [ ! -x "$ZRAM" ]; then todo "no linux/zram.sh in $HERE or $MAIN: git pull there"
    elif left=$("$ZRAM" --check); then ok "compressed swap (zram) set"
    else todo "compressed swap (zram) not set ($(echo "$left" | head -2 | tr '\n' ';' | sed 's/;$//; s/;/; /g')): the owner, sudo linux/zram.sh --apply (linux/MINI_PC_MEMORY.md, step 2)"
    fi
fi

echo
if [ "$TODO" -eq 0 ]; then
    echo "== ready. The runner through its keeper (part 4, step 4.7):"
    echo "   systemd-run --user --scope -q --unit=mm$N-keeper-\$(date +%H%M%S) bash -c 'cd $HERE && MM_DISPLAY=$DISPLAY_N setsid nohup linux/keep_runner.sh 24 >/dev/null 2>&1 </dev/null & disown'"
else
    echo "== $TODO thing(s) left (TODO above), then run this again"
fi
