#!/bin/bash
# Keep this folder's runner alive on its display (MM_DISPLAY, default :5) for $1 hours (default 12): start it again when
# its process is gone; stop and start it when its crawl log hasn't moved in STALL_MIN minutes; stop the runner, the
# sandbox and the display's Xwayland and start them again when that Xwayland had a GPU hang and draws only black, or when
# its log moves but no room was read in NO_ROOM_MIN (sign-in or launcher tries going round) or since the runner's own fix
# failed (ALERT account_fix_stuck) or since SKIPS_IN_A_ROW rooms skipped, and it waits on nothing. MAX_RESTARTS
# restarts in a row that didn't get a room read, RESTART_GAP_S apart, then one every SLOW_GAP_MIN until rooms are read
# again: never given up (a restart after which the runner read a room counts the restarts from 0 again). A VPN exit that
# moved (its address seen from inside mm<N> not the one the sandbox started under) and is still so a minute later, or one
# that reaches nothing on DEAD_LOOKS looks in a row: the runner, the sandbox and the display restarted at once, past the
# RESTART_GAP_S wait, a dead one onto a new exit (a moved exit not counted as a restart that didn't help; a dead one
# counted, so a VPN that stays down slows the restarts to SLOW_GAP_MIN). Nothing but a GPU hang while the runner's log
# shows the launcher's download moving (a new "(NN%)" line within DL_STALL_S). Not after a stop on purpose
# (stop_now.txt, the uploader's when the disk is full, or stop_after_pass.txt): the keeper ends too. Nor for an account
# Nexon blocked (account_block.py; the login saw its box): the keeper ends at its next look. At the end the runner is left running.
#
#   systemd-run --user --scope -q --unit=mm6-keeper-$(date +%H%M%S) bash -c \
#     'cd <this folder> && MM_DISPLAY=:6 setsid nohup linux/keep_runner.sh 12 >/dev/null 2>&1 </dev/null & disown'
#
# (Was logs/keep6.sh, not in git. Code review, 2026-11-22: its restart left the runner, the game and Chrome in the
#  keeper's own systemd scope, where one out-of-memory kill stops every process (OOMPolicy=stop), the keeper too: each
#  restart gets a scope of its own now. It started the runner again 4 times after disk-full stops on 2026-11-20. Its
#  30-minute limit was the runner's own longest wait, the login's in a maintenance: 40 now.)
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1
D=${MM_DISPLAY:-:5}; N=${D#:}
# (MM_RUNNER_ARGS: the runner's mode; the buyer's display: "--orders-only", whose log is quiet while no order comes, so
#  only a runner that is gone is started again, never a quiet one)
ARGS=${MM_RUNNER_ARGS:---mover --channel 1-40 --next oldest --repeat}
END=$(( $(date +%s) + ${1:-12} * 3600 )); STALL_MIN=40; MAX_RESTARTS=6; RESTART_GAP_S=60; n=0; last=0   # (gap 600 until 2026-12-05; owner: "make it 1min")
LOG=logs/keep_runner_$N.log
say() { echo "$(date '+%F %T') $*" >> "$LOG"; }
runner_up() {   # this folder's runner only (another display's runs from another folder)
  for p in $(pgrep -f "bin/python task_runner.py ${ARGS%% *}"); do
    [ "$(ps -o comm= -p "$p")" = python ] && [ "$(readlink "/proc/$p/cwd")" = "$PWD" ] && return 0
  done
  return 1
}
start() {   # $1: why (the runner's log says it: "Started ... (by the keeper: $1)", the PCs tab's unplanned restarts)
  local cmd="MM_STARTED_BY='keeper: ${1//\'/}' MM_DISPLAY=$D setsid nohup linux/own_display.sh .venv/bin/python task_runner.py $ARGS >> logs/own_display_run.log 2>&1 < /dev/null & disown"
  echo "=== $(date '+%F %T') keeper: start the runner on $D" >> logs/own_display_run.log
  systemd-run --user --scope -q --unit="mm$N-runner-k$(date +%H%M%S)" bash -c "$cmd" ||
    { say "systemd-run failed: the runner starts in the keeper's own scope"; bash -c "$cmd"; }
}
xwayland() { pgrep -u "$(id -u)" -f "^Xwayland $D( |\$)"; }
# (linux-B, 2026-11-27 02:56: the kernel reset the GPU for this display's Xwayland, "Xwayland[25453] context reset due
#  to GPU hang" (Intel HD 530, rcs0 preemption time out), and from then on it drew only black: the game, the launcher
#  and Chrome in it too. The runner, working from the screen, couldn't open the Esc menu or see the game's close
#  button; its failures kept the crawl log moving, so the STALL_MIN check never came, and it tried channel 33 every
#  40 s for 5 h. The same Xwayland had come through two hangs at 01:46 and 02:02 still drawing: a hang alone isn't
#  restarted, only one with the whole display black on two screenshots 10 s apart.)
gpu_hung() {   # a GPU hang in this Xwayland process (its pid: hangs of an earlier one don't count)
  journalctl -k -b -q --no-pager 2>/dev/null | grep -q "Xwayland\[$1\] context reset due to GPU hang"
}
all_black() {   # every pixel of the display 0 (a screenshot that fails isn't black)
  .venv/bin/python -c "import sys; from PIL import ImageGrab; sys.exit(ImageGrab.grab(xdisplay='$D').getbbox() is not None)" 2>/dev/null
}
# (linux-B :6, 2026-11-30 22:28 to 2026-12-01 04:03: its Xwayland hung on the GPU about once an hour, and every restart
#  worked, 200 to 360 rooms read after each; the 7th hang, at 04:02, found the 6 restarts used up and the keeper gave up
#  for good: the display stayed black, the runner tried Esc every few seconds, no shop read for 3 h. Owner, 2026-12-01:
#  "add a fix so you don't stall for 3h again". The limit is for restarts that don't help (each one a sign-in more):
#  only those in a row count.)
# (mini-7 :5, 2026-12-04 16:13: the exit moved to 70.52.x.x; the runner's own drift restart (room_mover.sweep, between
#  rooms) left the display black at "opening the Nexon launcher" for 13 min, and the keeper, which never looked at the
#  exit, would have waited for its 40-min stall check. Owner: "add more prompt restart when ip address change into the
#  keeper code". The runner asks before each room (exit_watch.drifted) and its restart rewrites the sandbox's record, so
#  a drift it handles is gone by the keeper's next look; one seen on two looks a minute apart is the keeper's. The same
#  exit at 16:32 then passed nothing, its address unchanged ("the VPN's exit reaches nothing"): the runner caught that one
#  at an unanswered portal, but in the launcher or at a login nothing asks, so the keeper looks for that too.)
DRIFT_GRACE_S=180   # (no look this soon after a restart: the new sandbox writes its exit record as it starts)
DEAD_LOOKS=3        # (looks a minute apart: the runner's own restart for a dead exit takes ~1-2 min, and goes first)
# (linux-B :6, 2026-12-04 17:05: the exit went dead; the runner's sandbox start resumed the same exit at 17:07 and it died
#  again within 5 min, and the account fix's launcher tries ran out one 240 s wait after another, its log moving all the
#  while, so the 40-min quiet check never came. Owner: "see why you are stalled. add logic to code to restart faster in
#  these kinds of stalled situation for keeper and restart runner". A dead exit the keeper restarts for is taken down for
#  a new one (vpn_netns.sh down N new), never resumed; and a runner whose log moves with no room read in NO_ROOM_MIN is
#  restarted as a quiet one is, unless it waits on purpose: the game's maintenance, the owner's turn, a buy-order trip.)
# (linux-B :6, 2026-12-04 20:30: a shop in room 7 stayed open after Esc and LEAVE STORE, the runner, sure it was out,
#  missed portal 8 three times, and the account fix's restart failed at its first step, "the game didn't close (3 tries,
#  30 s each)": ALERT account_fix_stuck, and the runner went on at a game it couldn't work, room 8 skipped, room 9 tried;
#  6 min with no room read when the owner saw it: "mini 2 is stuck you should improve keeper logic so it restart sooner
#  in these situations". :6's logs, 2026-11-30 to 12-04: a fresh runner's first room 2 min in (6 at most, one more that
#  had failed), 99.9% of 21,219 rooms within a minute of the last; 2 rooms skipped in a row followed by a room read 2
#  times in 12, 3 or more never; an account fix's alert that wasn't a stop for the owner never followed by a room. So,
#  no room since: the runner's own fix failed, or SKIPS_IN_A_ROW rooms skipped, is a restart at the next look, and no
#  room read for NO_ROOM_MIN (was 20) is one too. The 10-minute wait between restarts that didn't help still holds.)
NO_ROOM_MIN=10
SKIPS_IN_A_ROW=2
# (mini-10 :6, 2026-12-10 00:16: the launcher downloading the 12-09 patch, 28% and moving, and this keeper's look at the
#  exit said "reaches nothing" while the runner's own look restarted everything for it: the update cut off, UPDATE left
#  in PLAY's place, two more restarts for the runner's failed fix. Owner: "you shouldnt interrupt it and restart it when
#  its downloading". So while the runner's log shows the launcher's download moving, a new "(NN%)" or "(verifying)"
#  line within DL_STALL_S, before PLAY ("downloading") or after it ("updating"), nothing restarts it: not the exit, nor
#  no room read, nor a failed fix, nor a runner gone (it writes the lines: gone, they stop, and the hold ends). Only a GPU
#  hang still restarts. The runner's own exit look waits as long. waits_on_purpose's "downloading" (5acd0c8) still holds
#  the no-room and failed-fix restarts once it stops moving, while it's in the last 40 lines.)
DL_STALL_S=180
DL_RE='account fix: the launcher is (updating|downloading) the game \(([0-9]+%|verifying)\)'
dl_key() {   # $1: the crawl log; its download lines counted (a new one each time the % moves), with its name
  local c; c=$(grep -c -E "$DL_RE" "$1" 2>/dev/null); echo "$1:${c:-0}"
}
# (mini-8 :5, 2026-12-07: the VPN exit went dead at 03:37 and Mysterium took ~20 min to connect one again; every restart
#  at 03:37-03:45 found "no sandbox: its VPN isn't connected", the 6 were used up in 8 min, and the keeper gave up for
#  good. The runner's own sandbox start got the tunnel at 03:58 and read rooms until 04:17, when the Xwayland hung on the
#  GPU (i915 "context reset due to GPU hang") and drew only black: with no keeper left to restart the display, the runner
#  tried Esc for 3.5 h. Owner: "fix this in the code where you trigger a wayland restart in these situations". So the
#  limit no longer ends the keeper: past MAX_RESTARTS it restarts once every SLOW_GAP_MIN (fewer sign-ins while nothing
#  helps), and any room read brings the count, and the 1-minute gap, back.)
SLOW_GAP_MIN=10
waits_on_purpose() {   # $1: the crawl log; its last lines say the runner waits for something a restart can't hurry
  # (new-to-fm: a new account's character being made and walked to the FM by the runner, or its stop waiting for a
  #  look: new_account.py; owner, 2026-12-12: "so i can just say run scraper and it gets it done end to end")
  tail -n 40 "$1" 2>/dev/null | grep -q -E 'down for maintenance|under maintenance|; waiting for the owner|ALERT google_verify|ALERT nexon_code|stopped for the owner|=== buy order trip|=== the buyer waits|the launcher is downloading the game|new-to-fm: '
}
fix_failed() {   # $1: the crawl log; after its last room read ("Done: ..."), the runner's own fix failed ("ALERT
  #              account_fix_stuck", not a stop for the owner) or SKIPS_IN_A_ROW rooms were skipped (not for the
  #              database: the runner ends for that itself, DB_LOCKED_STOP): says which. (Not the alert's own words: an
  #              account or an address could be in them, and this goes to the PCs tab.)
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
if not w._vpn_on():   # (a buyer/seller on this PC's own line: no tunnel to watch)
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
#  the wait in the Entrance after one. Counterfeits :8, 2026-12-09: its 6 restarts of the evening (updates, by hand) all
#  counted as not helping, and the 7th, at 23:10, waited 10 min with its store up and no runner; owner: "fix the keeper
#  wait")
WORKED_RE='^Done: |our store stands|STORE ALREADY OPEN|^\[ *[0-9.]+s\] ADDED |BUY bought|back to waiting for buy orders'
worked() {   # the runner worked since the last restart: a crawl log of a runner started after it with a room read ("Done:
  local since f t   #  ..." per room), or a buy/sell runner's own loop (WORKED_RE)
  since=$(date -d "@$last" '+%Y%m%d%H%M%S')
  for f in logs/crawl_*.log; do
    t=${f//[!0-9]/}   # (crawl_2026-12-01_015918.log: the runner's start)
    [ -n "$t" ] && [ "$t" -ge "$since" ] && grep -q -m1 -E "$WORKED_RE" "$f" && return 0
  done
  return 1
}
say "watching $D until $(date -d @$END '+%F %T')"
# (no runner at the keeper's start: the newest crawl log is an earlier run's, and a stop on purpose written at its end was
#  that run's, not a word to this keeper. 2026-12-03 13:10: :5 and :6, started again on the owner's word, ended at once on
#  the "stop_now.txt found" their 2026-12-02 11:41 stop had left there; owner: "check if anything is stuck and get all 3
#  runners in". A runner already up at the start writes its stop into the newest log: that one counts)
before=""; runner_up || before=$(ls -t logs/crawl_*.log 2>/dev/null | head -1)
rooms=""; room_at=$(date +%s)   # (the newest crawl log and its rooms read, and when that last changed)
dls=$(dl_key "$(ls -t logs/crawl_*.log 2>/dev/null | head -1)"); dl_at=0; dl_said=""   # (its download lines: as rooms;
#                                                       the ones there at the keeper's start aren't a download moving now)
slow=""   # (set once MAX_RESTARTS in a row didn't help: restarts SLOW_GAP_MIN apart)
while [ "$(date +%s)" -lt "$END" ]; do
  # (mini-5 :8, 2026-12-05 03:29-05:58: Nexon blocked the account, and 7 restarts in 2.5 h each signed in and logged in
  #  again under the box before the keeper gave up. Owner: "why didn't you restart sooner ... see if you can improve
  #  restart logic"; then "Stop on block box": a blocked account gets no restart at all)
  b=$(blocked)
  if [ -n "$b" ]; then
    runner_up && .venv/bin/python tools/stop_runner.py >> "$LOG" 2>&1
    say "$b: not started again; the keeper ends"; exit 0
  fi
  # (no runner at the keeper's start: the first look at once, not a minute on; owner, 2026-12-27, mini-9 :5's keeper
  #  started for a new account sat 2 min with no runner: "whatever the issue was make it fast")
  if [ -n "${looked:-}" ] || runner_up; then sleep 60; fi; looked=1
  why=""; display=""; drift=""; newexit=""
  crawl=$(ls -t logs/crawl_*.log 2>/dev/null | head -1)
  r="$crawl:$(grep -c '^Done: ' "$crawl" 2>/dev/null)"; [ "$r" != "$rooms" ] && { rooms=$r; room_at=$(date +%s); }
  k=$(dl_key "$crawl"); [ "$k" != "$dls" ] && { dls=$k; [ "${k##*:}" -gt 0 ] && dl_at=$(date +%s); }
  dl=""; [ $(( $(date +%s) - dl_at )) -lt "$DL_STALL_S" ] && { dl=1; room_at=$(date +%s); }   # (the download moving)
  xpid=$(xwayland | head -1)
  moved=""; [ -z "$dl" ] && [ $(( $(date +%s) - last )) -ge "$DRIFT_GRACE_S" ] && [ -n "$xpid" ] && moved=$(exit_moved)
  [ "$moved" = nothing ] && dead=$(( ${dead:-0} + 1 )) || dead=0
  [ "$moved" = nothing ] && moved=""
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
    #  the sandbox and this display closed here too, owner 2026-11-25: "exit the entire client. so close the entire
    #  wayland"; the runner started again at the time it wrote, not counted as a restart)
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
