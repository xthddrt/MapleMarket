#!/bin/bash
# Keep this folder's runner alive on its display (MM_DISPLAY, default :5) for $1 hours (default 12): start it again when
# its process is gone; stop and start it when its crawl log hasn't moved in STALL_MIN minutes; stop the runner, the
# sandbox and the display's Xwayland and start them again when that Xwayland had a GPU hang and draws only black. At
# most MAX_RESTARTS restarts in a row that didn't get a room read, 10 min apart, then it gives up (a restart after which
# the runner read a room counts the restarts from 0 again). Not after a stop on purpose (stop_now.txt, the uploader's
# when the disk is full, or stop_after_pass.txt): the keeper ends too. At the end the runner is left running.
#
#   systemd-run --user --scope -q --unit=mm6-keeper-$(date +%H%M%S) bash -c \
#     'cd <this folder> && MM_DISPLAY=:6 setsid nohup linux/keep_runner.sh 12 >/dev/null 2>&1 </dev/null & disown'
#
# (Was logs/keep6.sh, not in git. Code review, 2026-11-22: its restart left the runner, the game and Chrome in the
#  keeper's own systemd scope, where one out-of-memory kill stops every process (OOMPolicy=stop), the keeper too: each
#  restart gets a scope of its own now. It started the runner again 4 times after disk-full stops on 2026-11-20. Its
#  30-minute limit was the runner's own longest wait, login.WAIT_AFTER_TRIES_S: 40 now.)
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1
D=${MM_DISPLAY:-:5}; N=${D#:}
# (MM_RUNNER_ARGS: the runner's mode; the buyer's display: "--orders-only", whose log is quiet while no order comes, so
#  only a runner that is gone is started again, never a quiet one)
ARGS=${MM_RUNNER_ARGS:---mover --channel 1-40 --next oldest --repeat}
END=$(( $(date +%s) + ${1:-12} * 3600 )); STALL_MIN=40; MAX_RESTARTS=6; n=0; last=0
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
worked() {   # a room read since the last restart: a crawl log of a runner started after it ("Done: ..." per room)
  local since f t
  since=$(date -d "@$last" '+%Y%m%d%H%M%S')
  for f in logs/crawl_*.log; do
    t=${f//[!0-9]/}   # (crawl_2026-12-01_015918.log: the runner's start)
    [ -n "$t" ] && [ "$t" -ge "$since" ] && grep -q -m1 '^Done: ' "$f" && return 0
  done
  return 1
}
say "watching $D until $(date -d @$END '+%F %T')"
# (no runner at the keeper's start: the newest crawl log is an earlier run's, and a stop on purpose written at its end was
#  that run's, not a word to this keeper. 2026-12-03 13:10: :5 and :6, started again on the owner's word, ended at once on
#  the "stop_now.txt found" their 2026-12-02 11:41 stop had left there; owner: "check if anything is stuck and get all 3
#  runners in". A runner already up at the start writes its stop into the newest log: that one counts)
before=""; runner_up || before=$(ls -t logs/crawl_*.log 2>/dev/null | head -1)
while [ "$(date +%s)" -lt "$END" ]; do
  sleep 60
  why=""; display=""
  crawl=$(ls -t logs/crawl_*.log 2>/dev/null | head -1)
  xpid=$(xwayland | head -1)
  if [ -n "$xpid" ] && gpu_hung "$xpid" && all_black && sleep 10 && all_black; then
    why="Xwayland $D (pid $xpid) had a GPU hang and draws only black"; display=1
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
    age=$(( $(date +%s) - $(stat -c %Y "$crawl" 2>/dev/null || date +%s) ))
    [ "$age" -gt $(( STALL_MIN * 60 )) ] && why="crawl log $crawl quiet for $(( age / 60 )) min"
  fi
  [ -z "$why" ] && continue
  if [ $n -gt 0 ] && worked; then say "rooms were read after the last restart: restarts counted from 0 again"; n=0; fi
  if [ $n -ge $MAX_RESTARTS ]; then say "$why; $n restarts in a row without a room read: giving up"; exit 1; fi
  if [ $(( $(date +%s) - last )) -lt 600 ]; then say "$why; last restart under 10 min ago, waiting"; continue; fi
  say "$why: restarting"
  runner_up && .venv/bin/python tools/stop_runner.py >> "$LOG" 2>&1
  if [ -n "$display" ]; then   # (as for the login limit above: the game and Chrome go with the sandbox and display)
    DISPLAY=$D linux/sandbox.sh --stop >> "$LOG" 2>&1
    sleep 3   # (own_display.sh's watch, gone with the runner, would otherwise open the display again at once)
    pkill -TERM -u "$(id -u)" -f "^Xwayland $D( |\$)"
    for _ in $(seq 20); do xwayland >/dev/null || break; sleep 0.5; done
    pkill -KILL -u "$(id -u)" -f "^Xwayland $D( |\$)"
  fi
  last=$(date +%s); start "$why"; n=$((n + 1))   # (last before the start: the runner's crawl log is named after it)
done
say "${1:-12} h done; the runner is left running"
