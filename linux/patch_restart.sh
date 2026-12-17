#!/bin/bash
# After a game update's fixes are on main: a display's runner restarted onto main, and then watched until it reads by packets
# (New numbers alone need no restart since 2026-12-17: a running display takes them by itself, packet_numbers.follow.) (owner, 2026-12-17: "you should directly just fix everything and when it looks good, restart with the packet
# data. then monitor to see its working fine then done"). PATCH_UPDATE.md, step 5.
#   linux/patch_restart.sh N          restart :N at the first good moment, then look for 5 minutes in the game; exit 0: it reads by them
#   linux/patch_restart.sh N --check  only the look
# The game closes too when packet_proxy.py or packet_numbers.py's CODE changed (linux/pull_main.sh stops its sandbox then).
# A scraper: at once. A trader (--orders-only): not in a trip, and while its store stands the moment the store closes by
# itself; after 15 min at the next idle moment (owner, 2026-12-17: "traders you should give 15min"). Its keeper starts it again and pulls main.
n=$1; co=$HOME/MapleMarket-$n; cd "$co" 2>/dev/null || { sed -n 5,6p "$0" >&2; exit 2; }
say() { echo "$(date +%T) :$n $*"; }
log() { ls -t logs/crawl_*.log | head -1; }
trader() { pgrep -f "^[^ ]*python[^ ]* task_runner\.py --orders-only" | while read -r p; do [ "$(readlink "/proc/$p/cwd")" = "$co" ] && echo "$p"; done | grep -q .; }
store() {   # "opened closed", in seconds
    python3 - <<'P'
import json, datetime
def last(p, k):
    try:
        v = json.loads(open(p, "rb").read().splitlines()[-1])[k]
    except (OSError, ValueError, KeyError, IndexError):
        return 0
    return int(v if isinstance(v, (int, float)) else datetime.datetime.fromisoformat(v).timestamp())
def login():
    """When the game last signed in: a store from before it is gone (:9 on 2026-12-17: opened 03:37, the maintenance at 07:01)."""
    import glob, os
    at = 0
    for p in sorted(glob.glob("captures/packets/proxy-*.jsonl"), key=os.path.getmtime)[-1:]:
        for l in open(p, "rb"):
            if l.startswith(b'{"kind": "login_server"'):
                at = json.loads(l)["time_ns"] // 10**9
    return at
print(last("logs/store_listed.jsonl", "opened_at"), max(last("logs/store_closed.jsonl", "closed_at"), login()))
P
}
idle() {   # nothing under way: waiting for orders, for the maintenance, and the log quiet for 5 s
    local L s; L=$(log); s=$(stat -c %s "$L")
    grep -vE "HTTPError|poll answered|our mesos|top speed|our store sold|X protocol|Xlib" "$L" | tail -n 1 |
        grep -qE "waiting for buy orders|buy orders taken again|is now the (buyer|seller)|patrol: off|our store stands|while it lasts" || return 1
    sleep 5; [ "$(stat -c %s "$L")" = "$s" ]
}
look() {   # what the runner reads by: the newest recording's build, and the crawl log
    local P known unknown sd in
    P=$(ls -t captures/packets/proxy-*.jsonl 2>/dev/null | grep -v decoded | head -1)
    known=$(grep -a '"kind": "build"' "$P" 2>/dev/null | grep -av '"build": null' | tail -1 | grep -oE '"(build|known|numbers)": [^,}]*' | tr -d '"' | tr '\n' ' ')
    # (since the last known build: what didn't fit before the right numbers came says nothing)
    unknown=$(tac "$P" 2>/dev/null | sed '/"kind": "build".*"build": "0x/q' | grep -ac '"kind": "numbers_unknown"'); sd=$(grep -c "(server data)" "$(log)")
    in=$(grep -ac '"kind": "message"' "$P" 2>/dev/null)   # (kept only on a connection whose numbers are known)
    echo "${known:-no game connection yet} | messages kept: ${in:-0} | don't fit: ${unknown:-0} | shops read from packets: $sd | maps confirmed: $(grep -c "the server's map confirms" "$(log)")"
    [[ "$known" == *"known: true"* ]] && [ "${unknown:-0}" = 0 ] && [ "${in:-0}" -gt 0 ] && { trader || [ "$sd" -ge 10 ]; }
}
if [ "$2" != --check ]; then
    pgrep -f "keep_runner\.sh" | while read -r p; do readlink "/proc/$p/cwd"; done | grep -qx "$co" || { say "has no keeper: not touched"; exit 1; }
    old=$(log)
    if trader; then
        end=$(( $(date +%s) + 900 )); read -r o c <<<"$(store)"
        [ "$o" -gt "$c" ] && say "its store stands: waiting until it closes by itself"
        while :; do
            read -r o c <<<"$(store)"
            if [ "$o" -le "$c" ] || [ "$(date +%s)" -gt "$end" ]; then
                { [ $(( $(date +%s) - c )) -lt 20 ] || idle; } && break   # (just closed, or nothing under way)
            fi
            [ "$(date +%s)" -gt $(( end + 600 )) ] && { say "never idle in 25 min: not restarted"; exit 1; }
            sleep 2
        done
    fi
    say "stopping its runner (code $(git rev-parse --short HEAD))"
    DISPLAY=:$n timeout 120 .venv/bin/python tools/stop_runner.py 2>&1 | tail -n 1
    end=$(( $(date +%s) + 300 )); until [ "$(log)" != "$old" ] || [ "$(date +%s)" -gt "$end" ]; do sleep 3; done
    [ "$(log)" != "$old" ] || { say "no new run in 5 min"; tail -n 3 "logs/keep_runner_$n.log"; exit 1; }
    say "started again on $(git rev-parse --short HEAD)"
fi
# (5 minutes from its first connection to the game: the sign-in before it, about a minute, 3 at most, says nothing of the numbers)
if [ "$2" = --check ]; then end=0
else
    end=$(( $(date +%s) + 180 )); until grep -qE "back in the game" "$(log)" || [ "$(date +%s)" -gt "$end" ]; do sleep 5; done
    end=$(( $(date +%s) + 300 ))
fi
until r=$(look); ok=$?; [ $ok = 0 ] || [ "$(date +%s)" -gt "$end" ]; do sleep 5; done
[ $ok = 0 ] && say "ok: $r" || say "NOT by the new numbers yet: $r; last line: $(tail -n 1 "$(log)" | cut -c1-120)"
exit $ok
