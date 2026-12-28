#!/bin/bash
# The newest main before a runner starts (owner, 2026-11-27): this folder fast-forwarded to GitHub's main when it can be;
# otherwise (no network, a commit of its own, a local edit that main changes too) it runs what it has and says why.
# When the pull brings a new packet_proxy.py, the display's sandbox ($1) is stopped, to start again with it (the proxy runs
# inside it). New numbers in packet_numbers.py don't need that: the running proxy reads them itself, unless its CODE was
# raised (an update that needs new code to be read). linux/own_display.sh runs it before every start; MM_NO_PULL=1 skips it.
#   linux/pull_main.sh :6
cd "$(dirname "$0")/.." || exit 0
[ -n "${MM_NO_PULL:-}" ] && exit 0
now() { date '+%F %T'; }
before=$(git rev-parse HEAD 2>/dev/null) || exit 0
# One pull at a time per repository: a PC's checkouts are git worktrees of one .git, and runners started at once failed on
# the shared ref ("cannot lock ref 'refs/remotes/origin/main'") and ran their old code (2026-11-28). The lock is held to
# the end (the merge too); after 120 s the pull goes ahead anyway.
common=$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null) && exec 8>>"$common/mm-pull.lock" &&
    { flock -w 120 8 || echo "$(now) pull: another checkout's pull held the lock 120 s: pulling anyway"; }
fetched=""
for try in 1 2 3; do
    if err=$(GIT_TERMINAL_PROMPT=0 timeout 60 git fetch -q origin main 2>&1); then fetched=1; break; fi
    [ "$try" -lt 3 ] && sleep "$try"
done
if [ -z "$fetched" ]; then
    echo "$(now) pull: GitHub not reached ($(echo "${err:-timed out}" | head -1 | cut -c1-120)): running ${before:0:7}"
    exit 0
fi
if ! out=$(git merge --ff-only FETCH_HEAD 2>&1); then
    # The runner's learned portal spots the only local edit: its counts carried onto main's file
    # (tools/portal_dots_merge.py), then the pull; the edit stays uncommitted as before. (Without it a display runs its old
    # code for good once another PC's learned spots reach main: :6, 2026-11-29)
    D=templates/portal_dots_linux.json; tmp=""; pulled=""
    if [ "$(git status --porcelain --untracked-files=no)" = " M $D" ] && tmp=$(mktemp) &&
        python3 tools/portal_dots_merge.py . FETCH_HEAD >/dev/null 2>&1 && cp "$D" "$tmp" && git checkout -q -- "$D"; then
        out=$(git merge --ff-only FETCH_HEAD 2>&1) && pulled=1
        cp "$tmp" "$D"
    fi
    [ -n "$tmp" ] && rm -f "$tmp"
    if [ -z "$pulled" ]; then
        echo "$(now) pull: main not pulled, not a fast-forward of ${before:0:7} ($(echo "$out" | grep -m1 -iE 'error|fatal|not possible' | cut -c1-120)): running ${before:0:7}"
        exit 0
    fi
    echo "$(now) pull: this checkout's learned portal spots carried onto main's"
fi
after=$(git rev-parse HEAD)
if [ "$before" = "$after" ]; then
    echo "$(now) pull: main ${after:0:7}, already up to date"; exit 0
fi
echo "$(now) pull: ${before:0:7} -> ${after:0:7} ($(git rev-list --count "$before..$after") commits of main)"
if [ -n "$1" ] && { git diff --name-only "$before" "$after" | grep -qx 'packet_proxy\.py' ||
    git diff "$before" "$after" -- packet_numbers.py | grep -q '^+CODE = '; }; then
    echo "$(now) pull: the packet proxy changed: the sandbox on $1 stopped, to start again with it"
    DISPLAY=$1 linux/sandbox.sh --stop
fi
exit 0
