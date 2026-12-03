#!/bin/bash
# Gets this checkout ready to run the game on its own display (linux/RUN_ON_OWN_DISPLAY.md), fixing what it can and
# saying exactly what is left. Safe to run again and again.
#
#   linux/setup_own_display.sh          check and set up for display :5
#   MM_DISPLAY=:6 linux/setup_own_display.sh   the same for a second scraper on :6
#
# Works from the main checkout (~/MapleMarket) or from a worktree or fresh clone on the same PC: files git does not
# hold (config.local.json, the .venv) are linked from the main checkout when this one has none.
cd "$(dirname "$0")/.." || exit 1
HERE=$PWD
MAIN=${MM_MAIN:-$HOME/MapleMarket}          # the checkout that holds this PC's config.local.json and .venv
DISPLAY_N=${MM_DISPLAY:-:5}
ACCOUNT=physics11rz@gmail.com               # the Google account the game signs in with (owner, 2026-11-16)
PREFIX=$HOME/.wine-nexon
CHROME=$HOME/.config/google-chrome-maple; [ "$DISPLAY_N" = ":5" ] || CHROME=$CHROME-${DISPLAY_N#:}
ok() { echo "  ok    $*"; }
fix() { echo "  fixed $*"; }
todo() { echo "  TODO  $*"; TODO=$((TODO+1)); }
TODO=0
echo "== MapleMarket on its own display ($DISPLAY_N), checkout $HERE"

echo "-- programs"
for p in Xwayland xdpyinfo xwininfo wine google-chrome python3 bwrap pasta; do
    command -v "$p" >/dev/null && ok "$p" || todo "$p is missing: sudo apt install xwayland x11-utils python3-venv bubblewrap passt (Wine 11: winehq-stable; Chrome: google.com/chrome)"
done
command -v wine >/dev/null && { v=$(wine --version 2>/dev/null); case "$v" in wine-1[01].*) ok "$v";; *) todo "Wine is $v: Wine 10 or 11 is needed";; esac; }

echo "-- files git does not hold"
mkdir -p logs captures && ok "logs/ and captures/"
if [ -f config.local.json ]; then ok "config.local.json"
elif [ -f "$MAIN/config.local.json" ] && [ "$MAIN" != "$HERE" ]; then ln -s "$MAIN/config.local.json" config.local.json && fix "config.local.json linked from $MAIN"
else cp linux/config.local.example.json config.local.json
     todo "config.local.json made from linux/config.local.example.json: put in \"token\" (the owner's, from $MAIN/config.local.json on the main PC)"
fi
if [ -x .venv/bin/python ]; then ok ".venv"
elif [ -x "$MAIN/.venv/bin/python" ] && [ "$MAIN" != "$HERE" ]; then ln -s "$MAIN/.venv" .venv && fix ".venv linked from $MAIN"
else python3 -m venv .venv && .venv/bin/pip install -q -r requirements-linux.txt && fix ".venv made (requirements-linux.txt)" ||
     todo "make the venv: python3 -m venv .venv && .venv/bin/pip install -r requirements-linux.txt"
fi
python3 - <<EOF || TODO=$((TODO+1))
import json, os, sys
c = json.load(open('config.local.json'))
want = {'wine_prefix': '~/.wine-nexon', 'google_account': '$ACCOUNT', 'minimap_pinned': True, 'machine': 'linux'}
bad = [k for k, v in want.items() if c.get(k) != v]
lc = c.get('launcher_command', '')
if lc.endswith('relax/kf-launcher'):
    bad.append('launcher_command (still monitor-filter\'s kf-launcher: a killed block loop left it; set it to ~/.local/bin/nexon-launcher)')
elif not lc.endswith('nexon-launcher'):
    bad.append('launcher_command (should be /home/bob/.local/bin/nexon-launcher)')
if not c.get('token') or c['token'].startswith('<'):
    bad.append('token')
print('  ' + ('ok    config.local.json keys' if not bad else 'TODO  config.local.json: ' + ', '.join(bad)))
sys.exit(1 if bad else 0)
EOF

echo "-- the launcher"
if [ "$(readlink -f "$HOME/.local/bin/nexon-launcher")" = "$(readlink -f "$MAIN/linux/nexon-launcher")" ] || [ "$(readlink -f "$HOME/.local/bin/nexon-launcher")" = "$HERE/linux/nexon-launcher" ]; then
    ok "~/.local/bin/nexon-launcher -> $(readlink -f "$HOME/.local/bin/nexon-launcher")"
else mkdir -p "$HOME/.local/bin" && ln -sf "$MAIN/linux/nexon-launcher" "$HOME/.local/bin/nexon-launcher" && fix "~/.local/bin/nexon-launcher -> $MAIN/linux/nexon-launcher"
fi
[ -d "$PREFIX/drive_c/Program Files (x86)/Nexon/Nexon Launcher" ] && ok "Nexon launcher in $PREFIX" ||
    todo "build the display's prefix from nothing: linux/new_display.sh ${DISPLAY_N#:} (--rebuild for a display that ran before; linux/NEW_PC_SETUP.md, More displays)"
[ -f "$PREFIX/drive_c/Nexon/Library/maplestorycw/appdata/MapleStory.exe" ] && ok "MapleStory installed" ||
    todo "install MapleStory from the launcher (once, on $DISPLAY_N or the desktop)"
[ -x "$HOME/.local/bin/nexon-launcher-patch" ] && ok "nexon-launcher-patch" || todo "~/.local/bin/nexon-launcher-patch is missing (re-applies the app.asar patch after a launcher update; see linux/nexon-launcher)"

echo "-- the display"
if DISPLAY=$DISPLAY_N xdpyinfo >/dev/null 2>&1; then
    ok "$DISPLAY_N is up"
    ps -eo args | grep -q "[X]wayland $DISPLAY_N .*-noreset" && ok "$DISPLAY_N runs with -noreset" ||
        todo "$DISPLAY_N runs without -noreset (it will pop over the desktop): close its window; own_display.sh restarts it right"
else ok "$DISPLAY_N is not up yet (own_display.sh starts it)"
fi

echo "-- the sign-in Chrome for $DISPLAY_N ($CHROME)"
python3 - "$CHROME" "$ACCOUNT" <<'EOF' || TODO=$((TODO+1))
import json, os, sys
d, account = sys.argv[1], sys.argv[2]
for prof in sorted(os.listdir(d)) if os.path.isdir(d) else []:
    p = os.path.join(d, prof, 'Preferences')
    if os.path.exists(p):
        emails = [a.get('email') for a in json.load(open(p)).get('account_info', [])]
        if account in emails:
            print(f'  ok    signed in to {account} ({prof})'); sys.exit(0)
print(f'  TODO  sign this Chrome in to {account}, by hand (the owner types the password, never an agent):')
print(f'          linux/own_display.sh true   # opens the display window')
print(f'          DISPLAY=' + os.environ.get('MM_DISPLAY', ':5') + f' google-chrome --ozone-platform=x11 --user-data-dir="{d}" --profile-directory="Profile 2" https://accounts.google.com')
print('        Never copy a signed-in profile there: Google signs the copy out and holds new sign-ins for hours.')
sys.exit(1)
EOF

echo
if [ "$TODO" -eq 0 ]; then
    echo "== ready. Run the scraper on $DISPLAY_N:"
    echo "   cd $HERE && $( [ "$DISPLAY_N" = ":5" ] || echo "MM_DISPLAY=$DISPLAY_N ")linux/own_display.sh .venv/bin/python task_runner.py --mover --channel 1-40 --next oldest --repeat"
else
    echo "== $TODO thing(s) left (TODO above), then run this again"
fi
