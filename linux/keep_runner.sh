#!/bin/bash
# Keep this folder's runner alive on its display (MM_DISPLAY, default :5) for $1 hours (default 12): start it again when
# its process is gone; stop and start it when its crawl log hasn't moved in STALL_MIN minutes. At most MAX_RESTARTS
# restarts, 10 min apart, then it gives up. Not after a stop on purpose (stop_now.txt, the uploader's when the disk is
# full, or stop_after_pass.txt): the keeper ends too. At the end the runner is left running.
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
start() {
  local cmd="MM_DISPLAY=$D setsid nohup linux/own_display.sh .venv/bin/python task_runner.py $ARGS >> logs/own_display_run.log 2>&1 < /dev/null & disown"
  echo "=== $(date '+%F %T') keeper: start the runner on $D" >> logs/own_display_run.log
  systemd-run --user --scope -q --unit="mm$N-runner-k$(date +%H%M%S)" bash -c "$cmd" ||
    { say "systemd-run failed: the runner starts in the keeper's own scope"; bash -c "$cmd"; }
}
say "watching $D until $(date -d @$END '+%F %T')"
while [ "$(date +%s)" -lt "$END" ]; do
  sleep 60
  why=""
  crawl=$(ls -t logs/crawl_*.log 2>/dev/null | head -1)
  if ! runner_up; then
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
      start; last=$(date +%s)
      continue
    fi
    asked=$(tail -n 5 "$crawl" 2>/dev/null | grep -m1 -o -E 'stop_(now|after_pass)\.txt found')
    if [ -n "$asked" ]; then say "the runner stopped on purpose ($asked): not started again; the keeper ends"; exit 0; fi
    why="runner not running"
  elif [ "${ARGS%% *}" = --mover ]; then
    age=$(( $(date +%s) - $(stat -c %Y "$crawl" 2>/dev/null || date +%s) ))
    [ "$age" -gt $(( STALL_MIN * 60 )) ] && why="crawl log $crawl quiet for $(( age / 60 )) min"
  fi
  [ -z "$why" ] && continue
  if [ $n -ge $MAX_RESTARTS ]; then say "$why; $n restarts already: giving up"; exit 1; fi
  if [ $(( $(date +%s) - last )) -lt 600 ]; then say "$why; last restart under 10 min ago, waiting"; continue; fi
  say "$why: restarting"
  runner_up && .venv/bin/python tools/stop_runner.py >> "$LOG" 2>&1
  start; n=$((n + 1)); last=$(date +%s)
done
say "${1:-12} h done; the runner is left running"
