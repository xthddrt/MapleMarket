#!/bin/bash
# How lossy this PC's VPN tunnels are, read-only (owner, 2026-11-29: "does other pc's tunnels lose packets? ... make a
# decision if its unique to you or to all. and if there is a code fix we can do to minimze that"). For every mm<N>
# namespace (linux/vpn_netns.sh), and this PC's own line for comparison:
#   own line      ping 1.1.1.1 x30; DNS 1.1.1.1 and 8.8.8.8 x20 each (UDP, one try, 2 s)
#   gateway       ping the tunnel's WireGuard endpoint x30 from this PC, outside the tunnel (the path before the exit)
#   through it    ping 1.1.1.1 x30; DNS x20 to each resolver; 6 HTTPS requests to accounts.google.com (the first
#                 connect includes the name lookup); its resolv.conf
# Nothing is changed or reconnected. IPs are shown as their first two octets.
#   sudo linux/tunnel_check.sh            (or: git show origin/main:linux/tunnel_check.sh > /tmp/tc.sh && sudo bash /tmp/tc.sh)
USERID=${SUDO_UID:-1000}
mask() { sed -E 's/([0-9]+\.[0-9]+)\.[0-9]+\.[0-9]+/\1.x.x/g'; }
loss() { "$@" 2>&1 | awk '/packet loss/{for(i=1;i<=NF;i++) if($i ~ /%$/) l=$i} /rtt|round-trip/{split($4,a,"/"); r=a[2]} END{printf "%s loss, avg %s ms", l ? l : "?", r ? r : "-"}'; }
dns() {   # dns <resolver> [netns]: unanswered of 20 UDP queries (2 s, one try each)
    local cmd=(python3 -c '
import os, random, socket, struct, sys
lost = 0
for i in range(20):
    q = struct.pack(">HHHHHH", random.randint(0, 65535), 0x100, 1, 0, 0, 0)
    name = "r%d%d.example.com" % (i, random.randint(0, 10**9))
    q += b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\0" + struct.pack(">HH", 1, 1)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.settimeout(2)
    try:
        s.sendto(q, (sys.argv[1], 53)); s.recvfrom(512)
    except OSError:
        lost += 1
    s.close()
print(f"{lost}/20 unanswered")' "$1")
    if [ -n "${2:-}" ]; then ip netns exec "$2" setpriv --reuid "$USERID" --regid "$USERID" --clear-groups "${cmd[@]}"; else "${cmd[@]}"; fi
}
echo "== $(hostname) $(date '+%F %T %Z')"
echo "own line: $(ip route show default | awk '{print $5; exit}'); ping 1.1.1.1: $(loss ping -c 30 -i 0.2 -W 2 1.1.1.1); DNS 1.1.1.1 $(dns 1.1.1.1), 8.8.8.8 $(dns 8.8.8.8)"
for ns in $(ip netns list 2>/dev/null | awk '{print $1}' | grep -x 'mm[0-9]*' | sort -V); do
    ep=$(ip netns exec "$ns" wg show all endpoints 2>/dev/null | awk '{print $3}' | cut -d: -f1 | head -1)
    exit_ip=$(ip netns exec "$ns" setpriv --reuid "$USERID" --regid "$USERID" --clear-groups curl -s --max-time 10 https://1.1.1.1/cdn-cgi/trace | awk -F= '/^(ip|loc)=/{printf "%s ", $2}')
    echo "-- $ns: exit ${exit_ip:-unreachable}| gateway ${ep:-none}" | mask
    [ -n "$ep" ] && echo "   gateway ping (outside the tunnel): $(loss ping -c 30 -i 0.2 -W 2 "$ep")"
    echo "   through it: ping 1.1.1.1 $(loss ip netns exec "$ns" ping -c 30 -i 0.2 -W 2 1.1.1.1); DNS 1.1.1.1 $(dns 1.1.1.1 "$ns"), 8.8.8.8 $(dns 8.8.8.8 "$ns")"
    t=""; for i in 1 2 3 4 5 6; do
        t="$t $(ip netns exec "$ns" setpriv --reuid "$USERID" --regid "$USERID" --clear-groups curl -s -o /dev/null --max-time 20 -w '%{time_total}' "https://accounts.google.com/?c=$i$RANDOM" | awk '{printf "%.1f", $1}')"
    done
    echo "   accounts.google.com x6 (s):$t; resolv.conf: $(grep -v '^#' "/etc/netns/$ns/resolv.conf" 2>/dev/null | tr '\n' ' ')"
done
