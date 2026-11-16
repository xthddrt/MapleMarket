#!/bin/bash
# Inside linux/sandbox.sh's private network (pasta's namespace, before bubblewrap; root there, nobody outside): the
# game's connections to ports 8400-8999 go through packet_proxy.py, which records the channel servers' shop messages
# for packet_shop.py; then runs the rest of its command line (bubblewrap) in this process.
#
# The redirect is added only once the proxy listens, and taken away when the proxy ends: a connection never meets a
# proxy that isn't there. Its own connections carry mark 0x4d4d and aren't redirected. No sudo: the rule lives in
# this namespace only.
MM=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
PORT=18400
LOG=$MM/logs/packet_proxy.log
SANDBOX=$$   # (exec below: this process becomes the sandbox; the proxy ends with it)
( "$MM/.venv/bin/python" "$MM/packet_proxy.py" --port $PORT --until-gone $SANDBOX >>"$LOG" 2>&1
  nft delete table ip mm_packets 2>/dev/null ) &
for _ in $(seq 50); do ss -Hltn "sport = :$PORT" | grep -q . && break; sleep 0.1; done
if ss -Hltn "sport = :$PORT" | grep -q . && nft -f - <<EOF
table ip mm_packets {
    chain out {
        type nat hook output priority -100; policy accept;
        meta mark != 0x4d4d tcp dport 8400-8999 redirect to :$PORT
    }
}
EOF
then echo "$(date '+%F %T') packet_redirect: the game's ports 8400-8999 go through packet_proxy.py" >>"$LOG"
else echo "$(date '+%F %T') packet_redirect: no redirect (proxy not listening, or nft failed): shops read from the screen" >>"$LOG"
fi
exec "$@"
