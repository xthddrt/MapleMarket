#!/bin/bash
# Every offline test (tests/test_*.py), several at a time (owner, 2026-12-03: "i feel like the entire suite is too bloated
# if it takes this long to test everything"): one after another they took 6 min 15 s; 10 at a time 63 s, each test's
# result the same. Only tests/test_*.py: the other scripts in tests/ drive the game live. DISPLAY and WAYLAND_DISPLAY
# unset, so nothing reaches a screen (the few tests that need one say "Can't open the X display"). Never from a runner's
# own checkout (its logs and market.db are the runner's): it refuses while this checkout's task_runner.py runs.
#   tests/run_offline.sh [jobs]        jobs: tests at a time (default: half the CPU threads, at most 10)
# A test that doesn't pass (its last line ending "FAILURES: 0", or "OK") is run once more alone: a few measure real time
# and can miss under load (test_quick_checks, test_room_park). Prints each that still doesn't pass with its last line,
# then a count and the time taken.
cd "$(dirname "$(readlink -f "$0")")/.." || exit 2
ROOT=$PWD
for p in $(pgrep -f "task_runner\.py" 2>/dev/null); do
    [ "$(readlink "/proc/$p/cwd" 2>/dev/null)" = "$ROOT" ] && { echo "a runner is running from $ROOT: run the tests from another checkout"; exit 2; }
done
PY=${MM_PYTHON:-$ROOT/.venv/bin/python}
[ -x "$PY" ] || PY=python3
J=${1:-$(( $(nproc) / 2 ))}; [ "$J" -gt 10 ] && J=10; [ "$J" -lt 1 ] && J=1
out=$(mktemp); t0=$(date +%s)
ls tests/test_*.py | env -u DISPLAY -u WAYLAND_DISPLAY PY="$PY" xargs -P "$J" -I{} sh -c \
    'r=$(timeout 300 "$PY" "{}" 2>&1 | tail -1 | cut -c1-120); printf "%s\t%s\n" "$(basename "{}" .py)" "$r"' > "$out"
passed() { case "$1" in *"FAILURES: 0"|OK) return 0;; esac; return 1; }
again=$(mktemp)
while IFS=$'\t' read -r t r; do
    if ! passed "$r"; then   # (alone this time)
        r=$(env -u DISPLAY -u WAYLAND_DISPLAY timeout 300 "$PY" "tests/$t.py" 2>&1 | tail -1 | cut -c1-120)
    fi
    printf "%s\t%s\n" "$t" "$r"
done < <(LC_ALL=C sort "$out") > "$again"
n=0; bad=0
while IFS=$'\t' read -r t r; do
    n=$((n + 1)); passed "$r" || { bad=$((bad + 1)); printf "%-32s %s\n" "$t" "$r"; }
done < "$again"
echo "$((n - bad)) of $n pass ($(( $(date +%s) - t0 )) s, $J at a time)"
rm -f "$out" "$again"
