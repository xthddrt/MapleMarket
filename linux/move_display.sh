#!/bin/bash
# A display out of the PC's own checkout into one of its own (owner, 2026-12-03: "you should have a full wall between the two that
# nothing is sharing any folders or data or access with each other"; on HOME-1's and HOME-2's :5, still in ~/MapleMarket: "Yes,
# close them"). A display built before 2026-12-03 (:5 on most PCs) runs in ~/MapleMarket, the PC's own checkout: the code and
# .venv every display reads, and the PC's config (server, token, limit), with that one display's name, account, logs and database
# beside them.
#
#   linux/move_display.sh N [--to DIR] [--dry-run]
#        display :N, now in the PC's checkout ~/MapleMarket, into DIR (default ~/MapleMarket-N; when that is another display's,
#        as HOME-2's ~/MapleMarket-5 is :9's, move that one first, below): a worktree of main on a branch of its own, the PC's .venv linked in
#        (code, read only), a config.local.json of its own (every key of the main one but max_displays: its machine name, account,
#        prefix, buyer keys, the server and token), and its data moved there (DATA below: its databases, logs, captures, upload
#        state, stop files). The main config keeps the PC's keys only (PC_KEYS below); the whole old one is kept in the display's
#        sandbox state, mode 600. The machine name stays, so its rows go on uploading as before; its Wine prefix, Chrome folder,
#        sandbox state and VPN tunnel stay where they are.
#        A display in a checkout of its own already, named after another number (HOME-1's :6 in ~/MapleMarket-2), is renamed
#        to DIR instead (git worktree move): on HOME-2, "move_display.sh 9" first frees ~/MapleMarket-5 for :5
#   --dry-run   what it would do; nothing changes
#
# Refused while :N runs (its sandbox, or a runner, keeper, uploader or own_display.sh working in its checkout), and while any
# program works in what moves or holds a file of it open (another display's buyer reading its database). The display's own
# systemd timers that run from there (made with systemd-run: the buyer report) are stopped first and made again from DIR after.
# Other checkouts' config paths into what moved (a buyer's "crawl_db") are made to name the new place, each change shown.
# Stopped half way: run it again; each step done is skipped. After it, the display's runner starts from DIR
# (linux/NEW_PC_SETUP.md 4.7).
set -u
usage() { sed -n '8,18p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2; }
N=${1:-}; shift 2>/dev/null
case "$N" in [5-9]|1[0-9]) ;; *) usage ;; esac
TO= DRY=
while [ $# -gt 0 ]; do
    case "$1" in
        --to) TO=${2:-}; shift 2 ;;
        --dry-run) DRY=1; shift ;;
        *) usage ;;
    esac
done
MAIN=$(realpath -m "${MM_MAIN:-$HOME/MapleMarket}")
TO=$(realpath -m "${TO:-$HOME/MapleMarket-$N}")
HERE=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
WALLS=$HERE/display_walls.py
STATE=$HOME/.config/maple-sandbox-$N
# (what a display writes in its checkout, .gitignore's "data and per-machine state"; the top-level databases are globbed below)
DATA=(logs captures exports web_lists sync_state.json room_views.json task_args.txt tests/regress_state.json stop_now.txt
      stop_after_pass.txt calm_off.txt)
PC_KEYS=(server server_ip token interval_s launcher_command minimap_pinned ocr_threads max_displays)
say() { echo "$(date '+%F %T') $*"; }
die() { say "STOP: $1"; exit "${2:-1}"; }
do_() { if [ -n "$DRY" ]; then echo "  would: $*"; else "$@"; fi; }
prefix_in() { python3 -c "import json,os,sys; p=json.load(open(sys.argv[1])).get('wine_prefix'); print(os.path.realpath(os.path.expanduser(p)) if p else '')" "$1" 2>/dev/null; }

busy() {   # :N's sandbox up, or its runner, keeper, uploader, own_display.sh or pull working in $1: says which
    local pid p
    pid=$(cat "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/maple-sandbox-$N/pid" 2>/dev/null) && kill -0 "$pid" 2>/dev/null &&
        { echo "its sandbox is running (DISPLAY=:$N linux/sandbox.sh --stop)"; return 0; }
    for p in $(pgrep -f 'task_runner\.py|keep_runner\.sh|sync_client\.py|own_display\.sh|pull_main\.sh'); do
        [ "$(readlink "/proc/$p/cwd")" = "$1" ] &&
            { echo "pid $p works in $1, $(ps -o args= -p "$p" | cut -c1-80) (touch stop_after_pass.txt, or .venv/bin/python tools/stop_runner.py)"; return 0; }
    done
    return 1
}
holders() {   # $@: what moves; any program working in it or holding a file of it open: listed, 0
    local out; out=$(python3 "$WALLS" users "$@") && return 1
    echo "  working in what moves, or holding its files open (stop them first):"
    printf '%s\n' "$out" | awk -F'\t' '{printf "    pid %s: %s (%s)\n", $1, $2, $3}'
    return 0
}
# (:N's systemd user units running from what moves: HOME-1's :8 buyer report, a transient timer every 5 minutes in its
#  checkout, 2026-12-03. Transient ones are stopped before the move and made again from DIR after it; one from a unit file
#  stops the move: its file names the old path)
STOPS=() AGAIN=()
plan_units() {   # $1 old, [--main]
    local out unit timer active kind cmd
    out=$(python3 "$WALLS" units "$N" "$1" "$TO" ${2:-}) && return 0
    while IFS=$'\t' read -r unit timer active kind cmd; do
        [ "$kind" = transient ] || die "$unit runs from $1 and comes from a unit file (systemctl --user cat $unit): change its paths to $TO by hand, then run this again; nothing moved"
        say "$unit$( [ "$timer" != - ] && echo " (started by $timer)") runs from $1: stopped before the move, made again from $TO after it"
        STOPS+=($( [ "$timer" != - ] && echo "$timer") "$unit") AGAIN+=("$cmd")
    done <<< "$out"
}
stop_units() {   # (a transient timer's service goes when the timer stops: each on its own, a service gone already is no error)
    local u; for u in "${STOPS[@]}"; do
        if [ -n "$DRY" ]; then echo "  would: systemctl --user stop $u"
        elif systemctl --user is-active -q "$u" || systemctl --user list-units --all --no-legend "$u" | grep -q .; then
            systemctl --user stop "$u" 2>/dev/null; fi
    done
}
start_units() {
    local c
    for c in "${AGAIN[@]}"; do
        if [ -n "$DRY" ]; then echo "  would: $c"
        elif bash -c "$c" >/dev/null 2>&1; then say "made again: $c"
        else say "COULDN'T make it again; run it by hand: $c"; fi
    done
}
repoint() {   # OLD NEW pairs: other checkouts' config paths into what moved (a buyer's crawl_db), made to name the new place
    local how="repointed"; [ -n "$DRY" ] && how="would repoint"   # (was "${DRY:-repointed: }": "1" in a dry run, HOME-1)
    python3 "$WALLS" repoint "$@" ${DRY:+--dry-run} | while read -r l; do [ -n "$l" ] && echo "  $how: $l"; done
}
finish() {
    [ -n "$DRY" ] && { echo "dry run: nothing changed"; exit 0; }
    local got; got=$(python3 "$WALLS" checkout "$N" 2>/dev/null)
    [ "$got" = "$TO" ] || die ":$N's checkout reads as '${got:-none}', not $TO: look at both configs"
    say ":$N's checkout is $TO now. Its runner starts from there as before (linux/NEW_PC_SETUP.md 4.7; a buyer's with its"
    echo "  MM_RUNNER_ARGS), e.g.: systemd-run --user --scope -q --unit=mm$N-keeper-\$(date +%H%M%S) bash -c 'cd $TO && MM_DISPLAY=:$N setsid nohup linux/keep_runner.sh 12 >/dev/null 2>&1 </dev/null & disown'"
    echo "  Then python3 linux/display_walls.py: no 'note ... is a display's checkout and the PC's own' line"
    exit 0
}

FROM=$(python3 "$WALLS" checkout "$N" 2>/dev/null) && FROM=$(realpath -m "$FROM")
echo "== display :$N from ${FROM:-?} to $TO$( [ -n "$DRY" ] && echo ' (dry run: nothing changes)')"
[ "$TO" = "$MAIN" ] && die "--to is the main checkout itself"

# -- 0. a display in a checkout of its own already, under another number's name (HOME-1's :6 in ~/MapleMarket-2, HOME-2's :9 in
#    ~/MapleMarket-5): renamed to DIR (git worktree move; everything in it goes along), so every display is ~/MapleMarket-N
if [ -n "$FROM" ] && [ "$FROM" != "$MAIN" ]; then
    [ "$FROM" = "$TO" ] && { say ":$N's checkout is $TO already. Nothing to do"; exit 0; }
    [ -e "$TO" ] && die "$TO exists (python3 linux/display_walls.py whose $TO): give another with --to DIR, or move that one first; nothing moved"
    [ -f "$FROM/.git" ] || die "$FROM isn't a worktree of $MAIN: nothing moved"
    why=$(busy "$FROM") && die ":$N is running: $why; nothing moved"
    holders "$FROM" && die "programs use $FROM (above): stop them, then run this again; nothing moved"
    plan_units "$FROM"
    stop_units
    do_ git -C "$MAIN" worktree move "$FROM" "$TO" ||
        die "git worktree move failed; nothing moved. Stopped for it, to be started again from $FROM: ${STOPS[*]:-none}"
    start_units
    repoint "$FROM" "$TO"
    finish
fi

# -- 1. what may be moved: :N in the main checkout, DIR new (or this move's own, half done), nothing of :N running
[ -f "$MAIN/config.local.json" ] || die "no $MAIN/config.local.json"
[ -L "$MAIN/config.local.json" ] && die "$MAIN/config.local.json is a link: move it away first"
main_prefix=$(prefix_in "$MAIN/config.local.json")
to_prefix=$( [ -f "$TO/config.local.json" ] && prefix_in "$TO/config.local.json")
if [ -z "$main_prefix" ]; then
    if [ -n "$to_prefix" ] && [ "$(python3 "$WALLS" whose "$TO" 2>/dev/null)" = "$N" ]; then
        say ":$N is in $TO already; the main config holds no display's keys. Nothing to do"; exit 0
    fi
    die "the main config names no Wine prefix: no display runs in $MAIN"
fi
owner=$(python3 "$WALLS" whose "$MAIN" 2>/dev/null)
if [ "$owner" != "$N" ]; then
    whom="no display's here"; [ -n "$owner" ] && whom=":$owner's"
    die "$MAIN's config names the prefix $main_prefix ($whom), not :$N's: nothing moved"
fi
if [ -e "$TO" ]; then
    # (half done before: DIR is this move's, its config naming the same prefix; anything else there is another display's)
    [ -n "$to_prefix" ] && [ "$to_prefix" = "$main_prefix" ] ||
        die "$TO exists and isn't :$N's (python3 linux/display_walls.py whose $TO): give another with --to DIR; nothing moved"
    say "$TO is this move's, half done: going on"
fi
why=$(busy "$MAIN") && die ":$N is running: $why; nothing moved"
# (what moves: DATA and the top-level databases; the PC's checkout itself stays)
items=("${DATA[@]}")
for f in "$MAIN"/*.db "$MAIN"/*.db-wal "$MAIN"/*.db-shm "$MAIN"/*.db-journal "$MAIN"/market.db.before-*; do
    [ -e "$f" ] && items+=("${f#"$MAIN"/}")
done
files=() dirs=()
for i in "${items[@]}"; do
    [ -e "$MAIN/$i" ] || continue
    if [ -d "$MAIN/$i" ] && [ ! -L "$MAIN/$i" ]; then dirs+=("$MAIN/$i"); else files+=("$MAIN/$i"); fi
done
# (a database or state file in use: no move. A file in one of the folders (logs/) that a program of the PC holds open, :N being
#  stopped: the PC's, and it stays; the rest of the folder moves. WORK, 2026-12-03: the PC's 13-day research job writes
#  ~/MapleMarket/logs/refit_watch.out)
[ ${#files[@]} -eq 0 ] || ! holders "${files[@]}" || die "programs use :$N's files in $MAIN (above): stop them, then run this again; nothing moved"
HELD= held=
if [ ${#dirs[@]} -gt 0 ] && held=$(python3 "$WALLS" users "${dirs[@]}"); [ -n "$held" ]; then
    say "held open by programs of the PC (not :$N's: it is stopped), so these stay in $MAIN; the rest of their folders moves:"
    printf '%s\n' "$held" | awk -F'\t' '{printf "    %s (pid %s: %s)\n", $3, $1, $2}'
    HELD=$(printf '%s\n' "$held" | cut -f3 | sort -u)
fi
is_held() {   # $1: a path; held itself, or holding a held file
    local h; while IFS= read -r h; do [ -n "$h" ] || continue; [ "$h" = "$1" ] && return 0; [[ "$h" == "$1/"* ]] && return 0; done <<< "$HELD"
    return 1
}
plan_units "$MAIN" --main

# -- 2. its checkout: a worktree of main on a branch of its own, the PC's .venv (code, read only)
if [ ! -e "$TO/.git" ]; then
    branch=display-$N
    git -C "$MAIN" show-ref -q --verify "refs/heads/$branch" && branch=display-$N-$(date +%Y%m%d-%H%M)
    do_ git -C "$MAIN" fetch -q origin || die "git fetch failed; nothing moved"
    do_ git -C "$MAIN" worktree add -q -b "$branch" "$TO" origin/main || die "git worktree add failed; nothing moved"
    [ -n "$DRY" ] || say "checkout $TO: a worktree of main on the branch $branch"
fi
[ -e "$TO/.venv" ] || [ -L "$TO/.venv" ] || do_ ln -s "$MAIN/.venv" "$TO/.venv"

# -- 3. its config: its own file, never a link (every key of the main one but the PC's limit)
if [ ! -f "$TO/config.local.json" ]; then
    if [ -n "$DRY" ]; then
        echo "  would: write $TO/config.local.json (mode 600): every key of $MAIN/config.local.json but max_displays"
    else
        python3 - "$MAIN/config.local.json" "$TO/config.local.json" <<'EOF' || die "no config made in $TO"
import json, os, sys
src, dst = sys.argv[1:]
c = json.load(open(src))
out = {k: v for k, v in c.items() if k != "max_displays"}
fd = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as f:
    json.dump(out, f, indent=2)
print(f"  config {dst}: {', '.join(sorted(out))} (machine {out.get('machine') or '-'})")
EOF
    fi
fi

# -- 4. its data, moved (one file system: a rename, nothing copied); its timers stopped first, made again from DIR after
stop_units
left=() moved=()
for i in "${items[@]}"; do
    [ -e "$MAIN/$i" ] || [ -L "$MAIN/$i" ] || continue
    if [ -n "$HELD" ] && is_held "$MAIN/$i"; then
        # (a folder with a file the PC's own program holds: every other entry moves, one by one; the held ones stay)
        do_ mkdir -p "$TO/$i"
        n=0 kept=0
        for e in "$MAIN/$i"/* "$MAIN/$i"/.[!.]*; do
            [ -e "$e" ] || [ -L "$e" ] || continue
            if is_held "$e"; then kept=$((kept + 1)); continue; fi
            if [ -e "$TO/$i/${e##*/}" ]; then left+=("$i/${e##*/}"); continue; fi
            n=$((n + 1))
            [ -n "$DRY" ] || mv "$e" "$TO/$i/" || die "moving $e failed: run this again (what moved stays moved)"
        done
        echo "  ${DRY:+would have }moved $n entries of $i/; $kept held open stay in $MAIN/$i"
        moved+=("$MAIN/$i" "$TO/$i")
        continue
    fi
    if [ -e "$TO/$i" ]; then
        # (a folder the worktree made empty is replaced; anything with content in both is left for a look)
        if [ -d "$TO/$i" ] && [ -z "$(ls -A "$TO/$i" 2>/dev/null)" ]; then do_ rmdir "$TO/$i"; else left+=("$i"); continue; fi
    fi
    [ "$(dirname "$TO/$i")" = "$TO" ] || do_ mkdir -p "$(dirname "$TO/$i")"
    do_ mv "$MAIN/$i" "$TO/$i" || die "moving $i failed: run this again (what moved stays moved)"
    [ -n "$DRY" ] || echo "  moved $i"
    moved+=("$MAIN/$i" "$TO/$i")
done
[ ${#left[@]} -eq 0 ] || say "in both $MAIN and $TO, left in $MAIN for a look: ${left[*]}"
[ ${#moved[@]} -eq 0 ] || repoint "${moved[@]}"

# -- 5. the main config: the PC's keys only (the old one kept in the display's sandbox state)
if [ -n "$DRY" ]; then
    echo "  would: keep $MAIN/config.local.json as $STATE/config-before-move-<time>.json (mode 600), then keep in it only: ${PC_KEYS[*]}"
else
    python3 - "$MAIN/config.local.json" "$STATE" "${PC_KEYS[@]}" <<'EOF' || die "the main config wasn't changed: run this again"
import json, os, sys, time
src, state, keys = sys.argv[1], sys.argv[2], sys.argv[3:]
c = json.load(open(src))
os.makedirs(state, mode=0o700, exist_ok=True)
fd = os.open(os.path.join(state, f"config-before-move-{time.strftime('%Y%m%d-%H%M%S')}.json"), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w") as f:
    json.dump(c, f, indent=2)
out = {k: c[k] for k in keys if k in c}
tmp = src + ".tmp"
fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as f:
    json.dump(out, f, indent=2)
os.replace(tmp, src)
print(f"  main config: kept {', '.join(sorted(out))}; moved out {', '.join(sorted(set(c) - set(out))) or 'nothing'}")
EOF
fi

# -- 6. what's left in the main checkout that the move didn't take (local edits, untracked files: a look, not moved)
rest=()
while IFS= read -r line; do
    p=${line:3}; p=${p%/}
    case "/$p/" in */__pycache__/*|/.venv/|/.venv-research/*|/.claude/*|/central/*|/research/*|/config.local.json/) continue ;; esac
    [ -n "$DRY" ] && printf '%s\n' "${items[@]}" | grep -qxF "$p" && continue   # (would be moved)
    rest+=("$line")
done < <(git -C "$MAIN" status --porcelain --ignored --untracked-files=normal 2>/dev/null)
[ ${#rest[@]} -eq 0 ] || { echo "  in $MAIN still (not moved: the PC's, or a local edit; look before deleting anything):"; printf '    %s\n' "${rest[@]}"; }
start_units
finish
