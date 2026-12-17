#!/bin/bash
# Waits until Claude's server answers: the Wi-Fi, the name lookup and the server are all there. A user service can't wait for
# the network by itself (After=network-online.target says nothing in a user's unit), and Claude Code's Remote Control that
# starts without one gives up once and runs on with nobody able to reach it (linux-home-2's reboot, 2026-12-17: started at
# 08:21:03, given up at 08:21:07.0, the Wi-Fi there at 08:21:07.2; owner: "the home-2-NA session disappearing ... fix it").
# Both of a PC's ways to run Claude without the app use it: linux/claude-remote-control.service, linux/claude_session.sh.
#   linux/net_wait.sh          waits as long as it takes
#   linux/net_wait.sh --once   one look: exit 0 when it's there
# MM_CLAUDE_NET: another address to ask (a test's).
NET=${MM_CLAUDE_NET:-https://api.anthropic.com/}
there() { curl -s -o /dev/null --max-time 8 "$NET"; }   # (any answer will do, a 404 too)
[ "$1" = --once ] && { there; exit; }
there && exit 0
echo "no network yet: waiting for it"; t=$SECONDS
until there; do sleep 2; done
echo "the network is there, after $(( SECONDS - t )) s"
