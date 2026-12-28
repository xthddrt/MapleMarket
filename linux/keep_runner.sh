#!/bin/bash
# Keep this folder's runner alive on its display (MM_DISPLAY, default :5) for $1 hours (default 12), a look every minute:
# - its process gone, or its crawl log not moved in STALL_MIN minutes: the runner started again (stopped first);
# - its Xwayland had a GPU hang and draws only black; or its log moves and it waits on nothing (waits_on_purpose), but no
#   room was read in NO_ROOM_MIN, or none since the runner's own fix failed (ALERT account_fix_stuck) or SKIPS_IN_A_ROW
#   rooms were skipped: the runner, the sandbox and the display's Xwayland stopped and started again;
# - its VPN exit moved (its address seen from inside mm<N> not the one the sandbox started under) and still so a minute
#   later, or with no runner up; or it reached nothing on DEAD_LOOKS looks in a row: all of them restarted too, without the
#   RESTART_GAP_S wait, a dead exit onto a new one.
# Restarts come RESTART_GAP_S apart; after MAX_RESTARTS in a row that got no room read, one every SLOW_GAP_MIN until rooms
# are read again (the count then from 0): never given up. A moved exit isn't counted; a dead one is, so a VPN that stays
# down slows the restarts. While the launcher's download moves (a new "(NN%)" line within DL_STALL_S) only a GPU hang
# restarts. The keeper ends after a stop on purpose (stop_now.txt, the uploader's too when the disk is full, or
# stop_after_pass.txt) and when Nexon blocked the account (account_block.py). At the end the runner is left running.
#
#   systemd-run --user --scope -q --unit=mm6-keeper-$(date +%H%M%S) bash -c \
#     'cd <this folder> && MM_DISPLAY=:6 setsid nohup linux/keep_runner.sh 12 >/dev/null 2>&1 </dev/null & disown'
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1
D=${MM_DISPLAY:-:5}; N=${D#:}
# (MM_RUNNER_ARGS: the runner's mode; the buyer's display: "--orders-only", whose log is quiet while no order comes, so
#  only a runner that is gone is started again, never a quiet one)
ARGS=${MM_RUNNER_ARGS:---mover --channel 1-40 --next oldest --repeat}
# (STALL_MIN: over the login's own 30 min wait in a maintenance; RESTART_GAP_S: owner, 2026-12-05)
END=$(( $(date +%s) + ${1:-12} * 3600 )); STALL_MIN=40; MAX_RESTARTS=6; RESTART_GAP_S=60; n=0; last=0
LOG=logs/keep_runner_$N.log
say() { echo "$(date '+%F %T') $*" >> "$LOG"; }
runner_up() {   # this folder's runner only (another display's runs from another folder)
  for p in $(pgrep -f "bin/python task_runner.py ${ARGS%% *}"); do
    [ "$(ps -o comm= -p "$p")" = python ] && [ "$(readlink "/proc/$p/cwd")" = "$PWD" ] && return 0
  done
  return 1
}
start() {   # $1: why (the runner's log says it: "Started ... (by the keeper: $1)")
  # (in a systemd scope of its own: an out-of-memory kill stops every process of a scope, in the keeper's the keeper too)
  local cmd="MM_STARTED_BY='keeper: ${1//\'/}' MM_DISPLAY=$D setsid nohup linux/own_display.sh .venv/bin/python task_runner.py $ARGS >> logs/own_display_run.log 2>&1 < /dev/null & disown"
  echo "=== $(date '+%F %T') keeper: start the runner on $D" >> logs/own_display_run.log
  systemd-run --user --scope -q --unit="mm$N-runner-k$(date +%H%M%S)" bash -c "$cmd" ||
    { say "systemd-run failed: the runner starts in the keeper's own scope"; bash -c "$cmd"; }
}
xwayland() { pgrep -u "$(id -u)" -f "^Xwayland $D( |\$)"; }
# (a hang alone isn't restarted: an Xwayland can go on drawing after one. linux-B's did twice, 2026-11-27, and
#  drew only black after the third; the runner's failures kept the crawl log moving, so STALL_MIN never came, and it tried
#  one channel for 5 h. So: a hang, and the whole display black on two screenshots 10 s apart.)
gpu_hung() {   # a GPU hang in this Xwayland process (its pid: hangs of an earlier one don't count)
  journalctl -k -b -q --no-pager 2>/dev/null | grep -q "Xwayland\[$1\] context reset due to GPU hang"
}
all_black() {   # every pixel of the display 0 (a screenshot that fails isn't black)
  .venv/bin/python -c "import sys; from PIL import ImageGrab; sys.exit(ImageGrab.grab(xdisplay='$D').getbbox() is not None)" 2>/dev/null
}
# (the runner goes first: it asks before each room whether the exit moved (exit_watch.drifted), notices a dead one when a
#  portal doesn't answer, and its restart rewrites the sandbox's record, so the keeper's next look finds nothing. The
#  keeper is for when the runner doesn't get there (owner, 2026-12-04): mini-7 :5 that day, 13 min black at "opening the
#  Nexon launcher")
DRIFT_GRACE_S=180   # (no look this soon after a restart: the new sandbox writes its exit record as it starts)
DEAD_LOOKS=3        # (looks a minute apart: the runner's own restart for a dead exit takes ~1-2 min, and goes first)
# (a stuck runner is restarted sooner than STALL_MIN (owner, 2026-12-04): its log can keep moving, as the account fix's
#  launcher tries do, so that never comes: linux-B :6 that day. Its logs: a fresh runner's first room within 6 min, then
#  99.9% within a minute of the last; after 2 rooms skipped in a row a room was read 2 times in 12, after 3 or more never,
#  nor after a failed account fix)
NO_ROOM_MIN=10
SKIPS_IN_A_ROW=2
# (a restart cuts the launcher's patch off, and a download that fills the tunnel makes the exit look dead: mini-10 :6,
#  2026-12-10, OWNER_DECISIONS 153. So nothing but a GPU hang restarts while the runner's log gets a new "(NN%)" or
#  "(verifying)" line within DL_STALL_S, "downloading" before PLAY or "updating" after it. A runner that is gone writes
#  none, and the hold ends.)
DL_STALL_S=180
DL_RE='account fix: the launcher is (updating|downloading) the game \(([0-9]+%|verifying)\)'
dl_key() {   # $1: the crawl log; its download lines counted (a new one each time the % moves), with its name
  local c; c=$(grep -c -E "$DL_RE" "$1" 2>/dev/null); echo "$1:${c:-0}"
}
# (each restart is a sign-in more: past MAX_RESTARTS in a row that didn't help (only those count: owner, 2026-12-01) they
#  slow down, but never end (owner, 2026-12-07). mini-8 :5 that day: all 6 used up in 8 min on a VPN that took 20 to come
#  back, the keeper gone, and a GPU hang after it left the display black for 3.5 h)
SLOW_GAP_MIN=10
waits_on_purpose() {   # $1: the crawl log; its last lines say the runner waits for something a restart can't hurry
  # ("new-to-fm: ": a new account's character being made and walked to the FM, or its stop waiting for a look,
  #  new_account.py; "downloading the game" counts here also once the download stands still)
  tail -n 40 "$1" 2>/dev/null | grep -q -E 'down for maintenance|under maintenance|; waiting for the owner|ALERT google_verify|ALERT nexon_code|stopped for the owner|=== buy order trip|=== the buyer waits|the launcher is downloading the game|new-to-fm: '
}
fix_failed() {   # $1: the crawl log; after its last room read ("Done: ..."), the runner's own fix failed ("ALERT
  #              account_fix_stuck", not a stop for the owner) or SKIPS_IN_A_ROW rooms were skipped (not for the
  #              database: the runner ends for that itself, DB_LOCKED_STOP): says which, not in the alert's own words (an
  #              account or an address could be in them, and this goes to the server with the log)
  awk -v k="$SKIPS_IN_A_ROW" '
    /^Done: / { a = 0; s = 0; next }
    /^ALERT account_fix_stuck: / && !/for the owner/ { a = 1 }
    /; skipping room [0-9]+$/ && !/database is locked/ { s++ }
    END { if (a) print "the runner'\''s own fix failed (ALERT account_fix_stuck)"; else if (s >= k) print s " rooms skipped in a row" }' "$1" 2>/dev/null
}
since_restart() {   # $1: a crawl log of a runner started after the last restart (its name: the runner's start), not the
  #                 one before it, still the newest while the new runner starts
  local t=${1//[!0-9]/}
  [ -n "$t" ] && [ "$t" -ge "$(date -d "@$last" '+%Y%m%d%H%M%S')" ]
}
vpn_script() {   # linux/vpn_netns.sh as this PC's sudo runs it (account_recover_mac._vpn_script): this checkout's, else the PC's own
  local s
  for s in "$PWD/linux/vpn_netns.sh" "${MM_MAIN:-$HOME/MapleMarket}/linux/vpn_netns.sh"; do
    [ -x "$s" ] && sudo -n "$s" signed_in "$N" >/dev/null 2>&1 && { echo "$s"; return; }
  done
  echo "$PWD/linux/vpn_netns.sh"
}
new_exit() {   # the dead exit's drop noted (vpn_quality) and its tunnel taken down, "new": the sandbox's start connects another
  #              (resumed, the same exit died again within 5 min: linux-B :6, 2026-12-04)
  .venv/bin/python -c "import sys, vpn_quality; vpn_quality.note_drop(sys.argv[1], 'reached nothing')" "$N" >> "$LOG" 2>&1
  if sudo -n "$(vpn_script)" down "$N" new >> "$LOG" 2>&1; then say "the VPN tunnel mm$N taken down: the sandbox's start connects a new exit"
  else say "the VPN tunnel mm$N couldn't be taken down: the sandbox starts on it as it is"; fi
}
exit_moved() {   # "70.52.x.x -> 99.240.x.x" when this display's VPN exit moved since its sandbox started (exit_watch.py),
  #                "nothing" when its tunnel passes nothing; exit 1 when it's as it started (or no tunnel to watch)
  .venv/bin/python - "$N" <<'PY' 2>/dev/null
import sys
import exit_watch as w
n = sys.argv[1]
if not w._vpn_on():   # (on this PC's own line, home_line.py: no tunnel to watch)
    sys.exit(1)
base = w.start_exit(n)
if not base:   # (no sandbox record yet: starting)
    sys.exit(1)
cur = w.seen_exit(n) or w.seen_exit(n)   # (a second try: one lost look isn't a dead exit)
if cur is None:
    print("nothing")
elif cur != base:
    print(f"{w.masked(base)} -> {w.masked(cur)}")
else:
    sys.exit(1)
PY
}
blocked() {   # Nexon blocked this checkout's account (account_block.py: the login saw its box): says so, else nothing
  local out; out=$(.venv/bin/python account_block.py check 2>/dev/null); [ $? -eq 3 ] && echo "$out"
}
# (a buy/sell runner, --orders-only, reads no rooms: its work is its loop's own lines, our store standing or set up, a buy,
#  the wait in the Entrance after one)
WORKED_RE='^Done: |our store stands|STORE ALREADY OPEN|^\[ *[0-9.]+s\] ADDED |BUY bought|back to waiting for buy orders'
worked() {   # a crawl log of a runner started after the last restart has a line of work done (WORKED_RE)
  local since f t
  since=$(date -d "@$last" '+%Y%m%d%H%M%S')
  for f in logs/crawl_*.log; do
    t=${f//[!0-9]/}   # (crawl_2026-12-01_015918.log: the runner's start)
    [ -n "$t" ] && [ "$t" -ge "$since" ] && grep -q -m1 -E "$WORKED_RE" "$f" && return 0
  done
  return 1
}
say "watching $D until $(date -d @$END '+%F %T')"
# (no runner at the keeper's start: the newest crawl log is an earlier run's, and a stop on purpose at its end isn't a word
#  to this keeper: :5 and :6 ended at once on the day before's, 2026-12-03. A runner already up at the start writes its stop
#  into that log: that one counts)
before=""; runner_up || before=$(ls -t logs/crawl_*.log 2>/dev/null | head -1)
rooms=""; room_at=$(date +%s)   # (the newest crawl log and its rooms read, and when that last changed)
dls=$(dl_key "$(ls -t logs/crawl_*.log 2>/dev/null | head -1)"); dl_at=0; dl_said=""   # (its download lines: as rooms;
#                                                       the ones there at the keeper's start aren't a download moving now)
slow=""   # (set once MAX_RESTARTS in a row didn't help: restarts SLOW_GAP_MIN apart)
while [ "$(date +%s)" -lt "$END" ]; do
  # (a blocked account gets no restart at all: each one signed in and logged in again under the box; owner, 2026-12-05)
  b=$(blocked)
  if [ -n "$b" ]; then
    runner_up && .venv/bin/python tools/stop_runner.py >> "$LOG" 2>&1
    say "$b: not started again; the keeper ends"; exit 0
  fi
  # (no runner at the keeper's start: the first look at once, not a minute on; owner, 2026-12-27)
  if [ -n "${looked:-}" ] || runner_up; then sleep 60; fi; looked=1
  why=""; display=""; drift=""; newexit=""
  crawl=$(ls -t logs/crawl_*.log 2>/dev/null | head -1)
  r="$crawl:$(grep -c '^Done: ' "$crawl" 2>/dev/null)"; [ "$r" != "$rooms" ] && { rooms=$r; room_at=$(date +%s); }
  k=$(dl_key "$crawl"); [ "$k" != "$dls" ] && { dls=$k; [ "${k##*:}" -gt 0 ] && dl_at=$(date +%s); }
  dl=""; [ $(( $(date +%s) - dl_at )) -lt "$DL_STALL_S" ] && { dl=1; room_at=$(date +%s); }   # (the download moving)
  xpid=$(xwayland | head -1)
  moved=""; [ -z "$dl" ] && [ $(( $(date +%s) - last )) -ge "$DRIFT_GRACE_S" ] && [ -n "$xpid" ] && moved=$(exit_moved)
  if [ "$moved" = nothing ]; then dead=$(( ${dead:-0} + 1 )); moved=""; else dead=0; fi
  [ -z "$moved" ] && drift_seen=""
  if [ -n "$xpid" ] && gpu_hung "$xpid" && all_black && sleep 10 && all_black; then
    why="Xwayland $D (pid $xpid) had a GPU hang and draws only black"; display=1
  elif [ -n "$dl" ]; then
    if [ "$dl_said" != "$crawl" ]; then
      say "the launcher is downloading the game ($(grep -o -E "$DL_RE" "$crawl" | tail -1 | sed -E 's/.*\(([^)]*)\)$/\1/')): no restart while it moves"
      dl_said=$crawl
    fi
  elif [ "$dead" -ge "$DEAD_LOOKS" ]; then
    why="the VPN exit has reached nothing for $dead looks and the runner hasn't restarted for it"; display=1; drift=dead; newexit=1
  elif [ "$dead" -gt 0 ]; then
    say "the VPN exit reaches nothing (look $dead of $DEAD_LOOKS): restarting then unless the runner does first"
  elif [ -n "$moved" ] && { [ "$moved" = "${drift_seen:-}" ] || ! runner_up; }; then   # (no runner to restart for it first: at once)
    why="the VPN exit moved ($moved) and the runner hasn't restarted for it"; display=1; drift=moved
  elif [ -n "$moved" ]; then
    say "the VPN exit moved ($moved): restarting in a minute unless the runner does first"; drift_seen=$moved
  elif ! runner_up; then
    # (the buy-order runner ended for the login limit, task_runner.close_client_for_limit: the game and launcher closed;
    #  the sandbox and this display closed here too (owner, 2026-11-25); the runner started again at the time it wrote, not
    #  counted as a restart)
    off=$(cat logs/offline_until 2>/dev/null)
    if [ -n "$off" ] && [ "$off" -gt "$(date +%s)" ]; then
      say "the runner logged out for the login limit: the sandbox and $D closed until $(date -d "@$off" '+%F %T')"
      DISPLAY=$D linux/sandbox.sh --stop >> "$LOG" 2>&1
      pkill -TERM -u "$(id -u)" -f "^Xwayland $D( |\$)"
      while [ "$(date +%s)" -lt "$off" ] && [ ! -f stop_now.txt ]; do sleep 30; done
      rm -f logs/offline_until
      [ -f stop_now.txt ] && { say "stop_now.txt found while out: not started again; the keeper ends"; exit 0; }
      say "the login limit has room again: starting the runner"
      start "the login limit has room again"; last=$(date +%s)
      continue
    fi
    asked=""; [ "$crawl" = "$before" ] || asked=$(tail -n 5 "$crawl" 2>/dev/null | grep -m1 -o -E 'stop_(now|after_pass)\.txt found')
    if [ -n "$asked" ]; then say "the runner stopped on purpose ($asked): not started again; the keeper ends"; exit 0; fi
    why="runner not running"
  elif [ "${ARGS%% *}" = --mover ]; then
    age=$(( $(date +%s) - $(stat -c %Y "$crawl" 2>/dev/null || date +%s) )); idle=$(( $(date +%s) - room_at ))
    failed=""; since_restart "$crawl" && failed=$(fix_failed "$crawl")
    if [ "$age" -gt $(( STALL_MIN * 60 )) ]; then why="crawl log $crawl quiet for $(( age / 60 )) min"
    elif [ -n "$failed" ] && ! waits_on_purpose "$crawl"; then
      why="$failed, no room read since"
      display=1
    elif [ "$idle" -gt $(( NO_ROOM_MIN * 60 )) ] && ! waits_on_purpose "$crawl"; then
      why="no room read for $(( idle / 60 )) min, the runner busy at something else (its log moving)"
      display=1
    fi
  fi
  [ -z "$why" ] && continue
  if [ $n -gt 0 ] && worked; then say "the runner worked after the last restart (rooms read, or its store and orders): restarts counted from 0 again"; n=0; slow=""; fi
  if [ "$drift" != moved ] && [ $n -ge $MAX_RESTARTS ]; then
    if [ -z "$slow" ]; then
      say "$why; $n restarts in a row without a room read: from now on one every $SLOW_GAP_MIN min until rooms are read"; slow=1
    fi
    [ $(( $(date +%s) - last )) -lt $(( SLOW_GAP_MIN * 60 )) ] && continue
  elif [ -z "$drift" ] && [ $(( $(date +%s) - last )) -lt $RESTART_GAP_S ]; then say "$why; last restart under $RESTART_GAP_S s ago, waiting"; continue; fi
  say "$why: restarting"
  runner_up && .venv/bin/python tools/stop_runner.py >> "$LOG" 2>&1
  if [ -n "$display" ]; then   # (as for the login limit above: the game and Chrome go with the sandbox and display)
    DISPLAY=$D linux/sandbox.sh --stop >> "$LOG" 2>&1
    [ -n "$newexit" ] && new_exit
    sleep 3   # (own_display.sh's watch, gone with the runner, would otherwise open the display again at once)
    pkill -TERM -u "$(id -u)" -f "^Xwayland $D( |\$)"
    for _ in $(seq 20); do xwayland >/dev/null || break; sleep 0.5; done
    pkill -KILL -u "$(id -u)" -f "^Xwayland $D( |\$)"
  fi
  drift_seen=""; dead=0; room_at=$(date +%s)
  last=$(date +%s); start "$why"   # (last before the start: the runner's crawl log is named after it)
  [ "$drift" = moved ] || n=$((n + 1))   # (a moved exit isn't a restart that didn't help: the next exit may well work)
done
say "${1:-12} h done; the runner is left running"
