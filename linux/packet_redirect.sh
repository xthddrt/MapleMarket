#!/bin/bash
# Inside linux/sandbox.sh's private network (pasta's namespace, before bubblewrap; root there, nobody outside): the
# fence (no LAN), then the game's connections to ports 8400-8999 through packet_proxy.py, which records the channel
# servers' shop messages for packet_shop.py; then runs the rest of its command line (bubblewrap) in this process.
#
# The fence (owner, 2026-11-16: "i want everything within the wayland to stay within wayland"): pasta passes any
# address on, and the LAN was reachable from inside (the router's web page and DNS, a printer's 80/631/9100). Now only
# the internet: private, shared, link-local, multicast and reserved IPv4 dropped, except pasta's DNS forwarder
# (MM_DNS_ADDR, linux/sandbox.sh: the account's gateway address, 10.0.2.3 for an identity from before 2026-12-05) and anything
# on its own loopback interface: the redirect's 127.0.0.1, and its own address (the account's own LAN address; 10.0.2.15
# before), where the game's programs talk to each other (2026-11-16: dropped, PLAY showed "The game world is down for
# maintenance"); IPv6 only on loopback. No fence, no sandbox.
#
# QUIC (UDP 443) refused in the fence itself, on every PC: web pages go over HTTPS on TCP at once. (linux-B :7, 2026-12-05:
# www.nexon.com's HTTP/3 through its Toronto exit set up and then never answered, every time, while Google's and YouTube's
# QUIC worked; Chrome and the launcher sat on Nexon's pages, the launcher's page ~2 min a start, the sign-in's hand-back
# page never came back; with QUIC off the login page loaded in 6 s. Owner: "i feel like this wyalnd sandbox is way laggier
# than the other ones": the others' PCs have client-server, whose recording below already refused QUIC; linux-B hasn't.)
#
# The redirect is added only once the proxy listens, and taken away when the proxy ends: a connection never meets a
# proxy that isn't there. Its own connections carry mark 0x4d4d and aren't redirected. No sudo: the rules live in
# this namespace only.
MM=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
DNS=${MM_DNS_ADDR:-10.0.2.3}   # (pasta's DNS forwarder, the one private address let through; owner, 2026-12-05: one per account)
case "$DNS" in *[!0-9.]*|"") echo "$(date '+%F %T') packet_redirect: MM_DNS_ADDR '$DNS' isn't an address: sandbox not started" >>"${MM:-.}/logs/packet_proxy.log"; exit 1 ;; esac
PORT=18400
LOG=$MM/logs/packet_proxy.log
nft -f - <<EOF || { echo "$(date '+%F %T') packet_redirect: the LAN fence couldn't be set: sandbox not started" >>"$LOG"; exit 1; }
table ip mm_fence {
    set dropped { type ipv4_addr . inet_proto . inet_service; flags dynamic, timeout; timeout 1d; }
    chain out {
        type filter hook output priority 0; policy accept;
        ip daddr $DNS accept
        oifname "lo" accept
        oifname "eth0" udp dport 443 reject
        ip daddr { 0.0.0.0/8, 10.0.0.0/8, 100.64.0.0/10, 169.254.0.0/16, 172.16.0.0/12, 192.0.0.0/24, 192.168.0.0/16, 198.18.0.0/15, 224.0.0.0/3 } meta l4proto { tcp, udp } add @dropped { ip daddr . meta l4proto . th dport } drop
        ip daddr { 0.0.0.0/8, 10.0.0.0/8, 100.64.0.0/10, 169.254.0.0/16, 172.16.0.0/12, 192.0.0.0/24, 192.168.0.0/16, 198.18.0.0/15, 224.0.0.0/3 } drop
    }
}
table ip6 mm_fence6 {
    set dropped { type ipv6_addr . inet_proto; flags dynamic, timeout; timeout 1d; }
    chain out {
        type filter hook output priority 0; policy drop;
        oifname "lo" accept
        add @dropped { ip6 daddr . meta l4proto }
    }
}
EOF
# What the fence drops, where the owner can read it (logs/fence_dropped.txt, every 10 s while the sandbox runs)
( while kill -0 $$ 2>/dev/null; do
      { date '+%F %T'; nft list set ip mm_fence dropped; nft list set ip6 mm_fence6 dropped; } >"$MM/logs/fence_dropped.txt" 2>&1
      sleep 10
  done ) &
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
# The full recording, when client-server is on this PC (owner, 2026-11-16: "Capture inside sandbox"; its own capture,
# analysis/game-proxy.sh, can't see into this namespace): every TCP connection out of the sandbox goes first through
# client-server's proxy, which records every byte (CS/captures/sandbox-<display>-<time>.jsonl, mode 600, the format its
# decoders and key readers read); its own connections (mark 0x4353) then meet the redirect above as the game's did.
# QUIC (UDP 443) is refused, so web pages fall back to HTTPS over TCP, as game-proxy.sh does. Everything else (UDP: the
# name lookups pasta's forwarder answers, the refused QUIC; ICMP) goes to <recording>-other.pcap, read off the sandbox's
# interface (dumpcap, filter "not tcp and not arp"; the nflog route game-proxy.sh uses delivers nothing in this
# namespace). MM_NO_CS_CAPTURE=1: off. (Not recorded: connections between the sandbox's own programs.)
CS=${MM_CS_DIR:-$HOME/client-server}; CS_PORT=18402
if [ -z "${MM_NO_CS_CAPTURE:-}" ] && [ -x "$CS/.venv/bin/python" ]; then
    REC=$CS/captures/sandbox-${DISPLAY#:}-$(date +%Y%m%d-%H%M%S).jsonl
    ( cd "$CS" || exit
      .venv/bin/python -m traffic proxy --listen "127.0.0.1:$CS_PORT" --file "$REC" --mark 0x4353 \
          >>"$MM/logs/cs_proxy.log" 2>&1 & P=$!
      D=""; command -v dumpcap >/dev/null &&
          { dumpcap -q -P -i eth0 -f "not tcp and not arp" -w "${REC%.jsonl}-other.pcap" >>"$MM/logs/cs_proxy.log" 2>&1 & D=$!; }
      while kill -0 $SANDBOX 2>/dev/null && kill -0 $P 2>/dev/null; do sleep 5; done
      nft delete table ip mm_cs 2>/dev/null; kill $P $D 2>/dev/null ) &
    for _ in $(seq 50); do ss -Hltn "sport = :$CS_PORT" | grep -q . && break; sleep 0.1; done
    if ss -Hltn "sport = :$CS_PORT" | grep -q . && nft -f - <<EOF
table ip mm_cs {
    chain nat_out {
        type nat hook output priority -110; policy accept;
        oifname "eth0" ip daddr != $DNS meta mark != 0x4353 meta mark != 0x4d4d meta l4proto tcp redirect to :$CS_PORT
    }
    chain out {
        type filter hook output priority 0; policy accept;
        oifname "eth0" udp dport 443 reject
    }
}
EOF
    then echo "$(date '+%F %T') packet_redirect: every TCP connection out goes through client-server's proxy: $REC" >>"$LOG"
    else echo "$(date '+%F %T') packet_redirect: client-server's proxy didn't start: no full recording" >>"$LOG"
    fi
fi
# The rest in a time namespace of its own: uptime and the tick count (CLOCK_BOOTTIME, CLOCK_MONOTONIC: /proc/uptime,
# sysinfo, GetTickCount) shifted by MM_BOOT_OFFSET seconds (linux/sandbox.sh: what makes them read 1 hour at the start);
# the wall clock is untouched (owner, 2026-11-16: monitor-filter's audit saw ~1,500 uptime reads; "set uptime to 1
# hour"). The offset is mostly negative, which util-linux's unshare refuses ("out of range"), so written to
# /proc/self/timens_offsets directly. Not possible: no sandbox.
exec python3 -c '
import os, sys
off = int(sys.argv[1])
os.unshare(os.CLONE_NEWTIME)
with open("/proc/self/timens_offsets", "w") as f:
    f.write(f"monotonic {off} 0\nboottime {off} 0\n")
pid = os.fork()
if pid == 0:
    os.execvp(sys.argv[2], sys.argv[2:])
sys.exit(os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]))
' "${MM_BOOT_OFFSET:-0}" "$@"
