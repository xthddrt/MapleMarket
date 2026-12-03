#!/bin/bash
# Deletes a game display the owner no longer uses, or what a rebuild set aside, for the space (owner, 2026-12-02: "all mini-pcs and
# work-pc can have at most 2 full sandbox displays. and home- can have atmost 4. so anything that is not used needs to be deleted for
# storage purposes. so building a new one if you are at limit inform owner and they can decide what to delete").
#
#   linux/remove_display.sh N [--checkout DIR]                 what deleting display :N removes, and the space it frees: nothing deleted
#   linux/remove_display.sh N [--checkout DIR] --yes           deletes it fully: its Wine prefix and anything set aside from it, its
#                                                              Chrome folder (and set-asides), its sandbox state (the accounts'
#                                                              identities and game marks), its X server window, its VPN namespace, and
#                                                              its checkout ~/MapleMarket-N with its logs, captures and market.db (a
#                                                              worktree; the main checkout ~/MapleMarket stays: the PC's code, .venv and
#                                                              config). linux/new_display.sh runs this for the displays the owner says
#                                                              to delete before building a new one
#   linux/remove_display.sh N --set-asides [--yes]             only what a rebuild of :N set aside (linux/new_display.sh --rebuild)
#
# Only on the owner's word: what to delete is the owner's call, display by display (linux/display_walls.py space lists what each
# takes). It refuses a display that is running, and deletes only folders named the way displays name them (~/.wine-nexon*,
# ~/.config/google-chrome-maple*, ~/.config/maple-sandbox-N, a worktree ~/MapleMarket-*). The VPN's Mysterium sign-in
# (/root/mystvpn-mmN) is kept: a new display takes it (sudo linux/vpn_netns.sh take NEW N; linux/new_display.sh does it itself).
set -u
usage() { sed -n '7,13p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2; }
N=${1:-}; shift 2>/dev/null
case "$N" in [5-9]|1[0-9]) ;; *) usage ;; esac
CHECKOUT= YES= ASIDES=
while [ $# -gt 0 ]; do
    case "$1" in
        --checkout) CHECKOUT=${2:-}; shift 2 ;;
        --yes) YES=1; shift ;;
        --set-asides) ASIDES=1; shift ;;
        *) usage ;;
    esac
done
MAIN=${MM_MAIN:-$HOME/MapleMarket}
WALLS=$(dirname "$(readlink -f "$0")")/display_walls.py
# (the display's checkout: the one whose config names its prefix, not one found by its number: on HOME-2 ~/MapleMarket-5 is :9's,
#  so ":5" would have taken :9's prefix and set-asides (found 2026-12-03, before any harm); every display's own ~/MapleMarket-N since 2026-12-03, and :5 of
#  before then ran in the main checkout)
if [ -z "$CHECKOUT" ]; then
    CHECKOUT=$(python3 "$WALLS" checkout "$N" 2>/dev/null)
    [ -n "$CHECKOUT" ] || { CHECKOUT=$HOME/MapleMarket-$N; [ "$N" = 5 ] && [ ! -e "$CHECKOUT" ] && CHECKOUT=$MAIN; }
fi
CHECKOUT=$(realpath -m "$CHECKOUT")
owner=$(python3 "$WALLS" whose "$CHECKOUT" 2>/dev/null)
if [ -n "$owner" ] && [ "$owner" != "$N" ]; then
    echo "refusing: $CHECKOUT is :$owner's checkout (its config names :$owner's prefix), not :$N's; nothing deleted. :$N's is the one python3 linux/display_walls.py checkout $N prints (--checkout DIR)" >&2
    exit 1
fi
STATE=$HOME/.config/maple-sandbox-$N
CHROME=$HOME/.config/google-chrome-maple; [ "$N" = 5 ] || CHROME=$CHROME-$N
PREFIX=
[ -f "$CHECKOUT/config.local.json" ] &&
    PREFIX=$(python3 -c "import json,os,sys; p=json.load(open(sys.argv[1])).get('wine_prefix'); print(os.path.realpath(os.path.expanduser(p)) if p else '')" "$CHECKOUT/config.local.json")
[ -n "$PREFIX" ] || PREFIX=$(cat "$STATE/prefix" 2>/dev/null)

# (only what a display's folders are called: a config naming ~ or / as its prefix deletes nothing)
ours() {
    case "$1" in
        "$HOME"/.wine-nexon|"$HOME"/.wine-nexon[-.]*|"$HOME"/.config/google-chrome-maple|"$HOME"/.config/google-chrome-maple[-.]*) return 0 ;;
        "$HOME"/.config/maple-sandbox-[0-9]|"$HOME"/.config/maple-sandbox-[0-9][0-9]) return 0 ;;
    esac
    return 1
}
sandbox_up() { local p; p=$(cat "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/maple-sandbox-$N/pid" 2>/dev/null) && kill -0 "$p" 2>/dev/null; }
runner_here() { local p; for p in $(pgrep -f 'task_runner\.py|keep_runner\.sh'); do [ "$(readlink "/proc/$p/cwd")" = "$CHECKOUT" ] && return 0; done; return 1; }

items=()
for a in "$PREFIX".set-aside-* "$CHROME".set-aside-*; do [ -e "$a" ] && items+=("$a"); done
if [ -z "$ASIDES" ]; then
    [ -n "$PREFIX" ] && [ -e "$PREFIX" ] && items+=("$PREFIX")
    [ -e "$CHROME" ] && items+=("$CHROME")
    [ -e "$STATE" ] && items+=("$STATE")
fi
worktree=
if [ -z "$ASIDES" ] && [ "$CHECKOUT" != "$(realpath -m "$MAIN")" ] && [ -f "$CHECKOUT/.git" ]; then
    case "$CHECKOUT" in "$HOME"/MapleMarket-*) worktree=$CHECKOUT ;; esac
fi

echo "== display :$N$( [ -n "$ASIDES" ] && echo ': what its rebuild set aside'), checkout $CHECKOUT"
[ ${#items[@]} -gt 0 ] || [ -n "$worktree" ] || { echo "nothing to delete"; exit 0; }
for i in "${items[@]}"; do
    ours "$i" || { echo "refusing: $i isn't named like a display's folder (its config's wine_prefix?); nothing deleted" >&2; exit 1; }
    echo "  $(du -sh "$i" 2>/dev/null | cut -f1)	$i"
done
[ -n "$worktree" ] && echo "  $(du -sh "$worktree" 2>/dev/null | cut -f1)	$worktree (the checkout: git worktree remove, and its branch)"
[ -z "$ASIDES" ] && [ "$CHECKOUT" = "$(realpath -m "$MAIN")" ] && echo "  (the main checkout $MAIN stays: the PC's .venv and code)"
echo "  frees $(du -sch "${items[@]}" ${worktree:+"$worktree"} 2>/dev/null | tail -1 | cut -f1)"
[ -n "$YES" ] || { echo "nothing deleted: add --yes once the owner has said to delete this"; exit 0; }

if [ -z "$ASIDES" ] && { sandbox_up || runner_here; }; then
    echo "refusing: :$N is running (its sandbox or a runner in $CHECKOUT); stop it first. Nothing deleted" >&2; exit 1
fi
if [ -z "$ASIDES" ]; then
    # (its window too, when nothing else of it runs: the X server own_display.sh left (started in the display's checkout) or a
    #  build left (started from the main one); never one of another home's, a test's or another user's)
    for p in $(pgrep -f "^Xwayland :$N( |\$)"); do
        case "$(readlink "/proc/$p/cwd")" in "$CHECKOUT"|"$(realpath -m "$MAIN")") kill "$p" && echo "its X server :$N closed" ;; esac
    done
    # (the checkout's copy, else the PC's own: whichever this PC's sudo runs, as linux/sandbox.sh asks it)
    vpn=$CHECKOUT/linux/vpn_netns.sh
    { [ -x "$vpn" ] && sudo -n "$vpn" signed_in "$N" >/dev/null 2>&1; } || vpn=$MAIN/linux/vpn_netns.sh
    [ -x "$vpn" ] && sudo -n "$vpn" down "$N" >/dev/null 2>&1 &&
        echo "VPN namespace mm$N down (its Mysterium sign-in kept in /root/mystvpn-mm$N: a new display takes it with sudo linux/vpn_netns.sh take NEW $N)"
fi
for i in "${items[@]}"; do
    rm -rf -- "$i" && echo "deleted $i"
done
if [ -z "$ASIDES" ] && [ "$CHECKOUT" = "$(realpath -m "$MAIN")" ] && [ -f "$MAIN/config.local.json" ] && [ ! -L "$MAIN/config.local.json" ]; then
    # (a display that ran in the PC's own checkout: its keys out of the PC's config, which keeps the PC's only; mini-4's still
    #  named the deleted z561 display's machine, account and prefix a day after, 2026-12-03)
    python3 - "$MAIN/config.local.json" <<'EOF'
import json, os, sys
p = sys.argv[1]
c = json.load(open(p))
keep = ("server", "server_ip", "token", "interval_s", "launcher_command", "minimap_pinned", "ocr_threads", "max_displays")
out = {k: c[k] for k in keep if k in c}
if out != c:
    fd = os.open(p + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(out, f, indent=2)
    os.replace(p + ".tmp", p)
    print(f"the PC's config keeps the PC's keys only; out: {', '.join(sorted(set(c) - set(out)))}")
EOF
    echo "its data in $MAIN stays (market.db, sync_state.db, logs/, captures/): the owner decides"
fi
if [ -n "$worktree" ]; then
    branch=$(git -C "$worktree" symbolic-ref -q --short HEAD)
    git -C "$MAIN" worktree remove --force "$worktree" && echo "deleted $worktree" &&
        { [ -z "$branch" ] || git -C "$MAIN" branch -q -D "$branch" && echo "deleted the branch $branch"; }
fi
exit 0
