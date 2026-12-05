#!/bin/bash
# A display's screen in the owner's browser from anywhere, for what only the owner may type (owner, 2026-12-05: Nexon's
# "Verify Your Account" email code for chin on work-1 :5, the owner at another PC: "is there a way you can set up remote
# desktop access for me so i can through this computer enter that code"; then "can we push and merge this").
# Served only on this PC's Tailscale address (the owner's tailnet: their own devices), never the LAN, so no VNC password.
# One view at a time. Off between uses: an open view lets a click land in a running runner's game.
#
#   linux/remote_view.sh start N    the view of display :N; prints the link (open it on a PC signed in to the same tailnet)
#   linux/remote_view.sh stop
#   linux/remote_view.sh status
#
# Needs: sudo apt install x11vnc novnc python3-websockify; Tailscale (tailscale.com/download) signed in to the owner's
# account: sudo tailscale up --accept-dns=false --hostname=<PCs tab name>   (DNS left alone: the VPN sandboxes' resolvers)
set -u
cd "$(dirname "$0")/.." || exit 1
mkdir -p logs
PIDS=$PWD/logs/remote_view.pids; LOG=$PWD/logs/remote_view.log; PORT=6080; NOVNC=${NOVNC:-/usr/share/novnc}

launch() {   # launch <name> <cmd>: in a scope and session of its own (a caller's session ending doesn't end it); pid kept
  local c="echo \$\$ >> '$PIDS'; exec $2"
  if command -v systemd-run >/dev/null; then
    systemd-run --user --scope -q --unit="mm-remote-view-$1-$(date +%H%M%S)" setsid bash -c "$c" </dev/null >>"$LOG" 2>&1 &
  else setsid bash -c "$c" </dev/null >>"$LOG" 2>&1 & fi
}
ours() { grep -qaE 'x11vnc|websockify' "/proc/$1/cmdline" 2>/dev/null; }   # (a pid reused since is left alone)
stop() {
  [ -f "$PIDS" ] || return 0
  for p in $(cat "$PIDS"); do ours "$p" && { pkill -TERM -P "$p" 2>/dev/null; kill "$p" 2>/dev/null; }; done
  rm -f "$PIDS"
}
link() { echo "http://$1:$PORT/vnc.html?autoconnect=1&resize=scale"; }

case "${1:-}" in
start)
  N=${2:-}
  case "$N" in [1-9]|[1-9][0-9]) ;; *) echo "usage: $0 start N (the display :N)" >&2; exit 2 ;; esac
  for t in x11vnc websockify tailscale; do command -v $t >/dev/null || { echo "$t isn't installed (see this script's top)" >&2; exit 1; }; done
  [ -f "$NOVNC/vnc.html" ] || { echo "noVNC isn't in $NOVNC (sudo apt install novnc)" >&2; exit 1; }
  IP=$(tailscale ip -4 2>/dev/null | head -1)
  [ -n "$IP" ] || { echo "Tailscale isn't up on this PC (sudo tailscale up --accept-dns=false)" >&2; exit 1; }
  stop
  V=$((5900 + N))
  # (x11vnc refuses any X display once it sees the Wayland session's variables; the nested Xwayland :N is plain X)
  launch "vnc$N" "env -u WAYLAND_DISPLAY XDG_SESSION_TYPE=x11 x11vnc -display :$N -localhost -rfbport $V -forever -shared -nopw -noxdamage"
  for _ in $(seq 20); do ss -ltn 2>/dev/null | grep -q "127.0.0.1:$V " && break; sleep 0.5; done
  ss -ltn 2>/dev/null | grep -q "127.0.0.1:$V " || { stop; echo "x11vnc didn't start on :$N (see $LOG)" >&2; exit 1; }
  launch "web$N" "websockify --web '$NOVNC' $IP:$PORT 127.0.0.1:$V"
  for _ in $(seq 20); do ss -ltn 2>/dev/null | grep -q "$IP:$PORT " && break; sleep 0.5; done
  ss -ltn 2>/dev/null | grep -q "$IP:$PORT " || { stop; echo "websockify didn't start on $IP:$PORT (see $LOG)" >&2; exit 1; }
  echo "display :$N is viewable at $(link "$IP") (until: $0 stop)" ;;
stop) stop; echo "remote view stopped" ;;
status)
  live=""; [ -f "$PIDS" ] && for p in $(cat "$PIDS"); do ours "$p" && live="$live $p"; done
  if [ -n "$live" ]; then echo "on (pids$live): $(link "$(tailscale ip -4 2>/dev/null | head -1)")"; else echo "off"; fi ;;
*) echo "usage: $0 start N | stop | status" >&2; exit 2 ;;
esac
