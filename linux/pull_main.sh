#!/bin/bash
# The newest main before a runner starts (owner, 2026-11-27: "anytime a runner runs, they should pull maplemarket repo main
# if possible and run the most up to date code"): this folder fast-forwarded to GitHub's main when it can be; otherwise (no
# network, a commit of its own, a local edit that main changes too, e.g. learned portal dots) it runs what it has and says
# why. When the pull brings a new packet_proxy.py or packet_numbers.py, the display's sandbox ($1) is stopped, to start
# again with them (the proxy runs inside it). linux/own_display.sh runs it before every start; MM_NO_PULL=1 skips it.
#   linux/pull_main.sh :6
cd "$(dirname "$0")/.." || exit 0
[ -n "${MM_NO_PULL:-}" ] && exit 0
now() { date '+%F %T'; }
before=$(git rev-parse HEAD 2>/dev/null) || exit 0
if ! GIT_TERMINAL_PROMPT=0 timeout 60 git fetch -q origin main 2>/dev/null; then
    echo "$(now) pull: GitHub not reached: running ${before:0:7}"; exit 0
fi
if ! out=$(git merge --ff-only FETCH_HEAD 2>&1); then
    echo "$(now) pull: main not pulled, not a fast-forward of ${before:0:7} ($(echo "$out" | grep -m1 -iE 'error|fatal|not possible' | cut -c1-120)): running ${before:0:7}"
    exit 0
fi
after=$(git rev-parse HEAD)
if [ "$before" = "$after" ]; then
    echo "$(now) pull: main ${after:0:7}, already up to date"; exit 0
fi
echo "$(now) pull: ${before:0:7} -> ${after:0:7} ($(git rev-list --count "$before..$after") commits of main)"
if [ -n "$1" ] && git diff --name-only "$before" "$after" | grep -qxE 'packet_proxy\.py|packet_numbers\.py'; then
    echo "$(now) pull: the packet proxy changed: the sandbox on $1 stopped, to start again with it"
    DISPLAY=$1 linux/sandbox.sh --stop
fi
exit 0
