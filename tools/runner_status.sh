#!/bin/bash
# Is this checkout's runner scraping? One look, about a second (owner, 2026-11-24). SCRAPING: a runner is up and this
# checkout's crawl log moved in the last 2 minutes. (The runner and keeper found may be another checkout's on this PC.)
#
#   tools/runner_status.sh
cd "$(dirname "$0")/.." || exit 2
pid=$(pgrep -f '^\.venv/bin/python task_runner.py' | head -1)
log=$(ls -t logs/crawl_*.log 2>/dev/null | head -1)
age=$(( $(date +%s) - $(stat -c %Y "$log" 2>/dev/null || echo 0) ))
if [ -n "$pid" ] && [ "$age" -lt 120 ]; then verdict=SCRAPING
elif [ -n "$pid" ]; then verdict="UP BUT STALLED (log quiet ${age}s)"
else verdict=DOWN; fi
echo "$verdict"
echo "  account:  $(python3 -c "import json;print(json.load(open('config.local.json')).get('google_account',''))" 2>/dev/null)"
echo "  log:      $log (written ${age}s ago)"
echo "  now:      $(grep -E '^(Channel [0-9]+: rooms|Room [0-9]+:)' "$log" | tail -2 | tr '\n' ' ')"
echo "  shops:    $(grep -cE '^\s+\[[0-9]+/[0-9]+\] [0-9:]{8} opening shop' "$log") opened this run; last: $(grep -E '^Done:' "$log" | tail -1)"
echo "  keeper:   $(pgrep -f '[k]eep_runner.sh' >/dev/null && echo up || echo none)"
last=$(tail -1 logs/alerts.jsonl 2>/dev/null | python3 -c "import json,sys;a=json.loads(sys.stdin.read());print(a['at'][11:19],a['kind'])" 2>/dev/null)
echo "  alert:    ${last:-none}"
