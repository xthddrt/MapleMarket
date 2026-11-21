#!/bin/bash
# One game display's own Mysterium residential VPN (owner, 2026-11-21: "two wayland scraper runner going and each gets a
# different residential vpn"): a network namespace mm<N> joined to this PC by a veth pair, its own mystvpn (own sign-in
# and state in /root/mystvpn-mm<N>, own WireGuard tunnel inside the namespace), the tunnel's UDP out through the Wi-Fi
# (policy table 199, so it never rides this PC's own VPN). linux/sandbox.sh starts that display's pasta inside it when
# config.local.json has "vpn_netns": true. Kill switch: inside the namespace the user's programs (pasta: uid 1000) may
# send only through the tunnel or loopback; mystvpn (root) still reaches its servers to connect.
#
#   sudo linux/vpn_netns.sh up N                the namespace (again after a reboot or a Wi-Fi change; idempotent)
#   sudo linux/vpn_netns.sh auth N              sign that namespace's mystvpn in (browser approval)
#   sudo linux/vpn_netns.sh connect N CC [city] connect it (residential)
#   sudo linux/vpn_netns.sh status N            its mystvpn status and the public IP seen from inside
#   sudo linux/vpn_netns.sh check N             exit 0 only when its tunnel is up (linux/sandbox.sh)
#   sudo linux/vpn_netns.sh down N              disconnect and remove the namespace
set -eu
cmd=${1:-}; N=${2:-}
case "$N" in [5-9]) ;; *) echo "usage: sudo $0 up|auth|connect|status|check|down <display 5-9> ..." >&2; exit 2 ;; esac
NS=mm$N; H=mmv${N}h; I=mmv${N}n; NET=10.199.$N; CONF=/root/mystvpn-$NS
USERID=${SUDO_UID:-1000}
myst() { ip netns exec "$NS" env XDG_CONFIG_HOME="$CONF" mystvpn "$@"; }
tunnel_up() { [ -e "/run/netns/$NS" ] && ip netns exec "$NS" wg show all fwmark 2>/dev/null | grep -q 0x4d56; }

case "$cmd" in
up)
    read -r GW DEV < <(ip -4 route show default table main | grep -v mvpn | awk '{print $3, $5; exit}')
    [ -e "/run/netns/$NS" ] || ip netns add "$NS"
    ip link show "$H" >/dev/null 2>&1 || ip link add "$H" type veth peer name "$I" netns "$NS"
    ip addr replace "$NET.1/30" dev "$H"; ip link set "$H" up
    ip -n "$NS" addr replace "$NET.2/30" dev "$I"; ip -n "$NS" link set "$I" up; ip -n "$NS" link set lo up
    ip -n "$NS" route replace default via "$NET.1"
    sysctl -qw net.ipv4.ip_forward=1
    iptables -t nat -C POSTROUTING -s "$NET.0/30" -o "$DEV" -j MASQUERADE 2>/dev/null ||
        iptables -t nat -A POSTROUTING -s "$NET.0/30" -o "$DEV" -j MASQUERADE
    ip rule show | grep -q "from $NET.0/30 lookup 199" || ip rule add from "$NET.0/30" lookup 199 priority 100
    ip route replace default via "$GW" dev "$DEV" table 199
    mkdir -p "/etc/netns/$NS"; echo "nameserver 1.1.1.1" > "/etc/netns/$NS/resolv.conf"   # (mystvpn's own lookups)
    ip netns exec "$NS" nft -f - <<EOF
table inet mm_vpn_only
delete table inet mm_vpn_only
table inet mm_vpn_only {
    chain out {
        type filter hook output priority 0; policy accept;
        meta mark 0x4d56 accept
        meta skuid $USERID oifname "lo" accept
        meta skuid $USERID oifname "mvpn*" accept
        meta skuid $USERID drop
    }
}
EOF
    echo "$NS up: $NET.2 via $DEV ($GW); uid $USERID only through its tunnel" ;;
auth) myst auth ;;
connect) myst connect --ip-type residential --country "${3:?country code}" ${4:+--city "$4"}
         # (the tunnel's own UDP still carries the inner socket's uid: marked, it passes the kill switch)
         for w in $(ip -n "$NS" -br link show type wireguard | awk '{print $1}'); do ip netns exec "$NS" wg set "$w" fwmark 0x4d56; done ;;
status) myst status || true
        echo "seen from inside (as uid $USERID): $(ip netns exec "$NS" setpriv --reuid "$USERID" --regid "$USERID" --clear-groups \
            curl -s --max-time 10 https://1.1.1.1/cdn-cgi/trace | grep -E '^(ip|loc)=' | tr '\n' ' ')" ;;
check) tunnel_up ;;
down) myst disconnect 2>/dev/null || true
      ip link del "$H" 2>/dev/null || true; ip netns del "$NS" 2>/dev/null || true
      iptables -t nat -D POSTROUTING -s "$NET.0/30" -o "$(ip -4 route show default table 199 | awk '{print $5}')" -j MASQUERADE 2>/dev/null || true
      ip rule del from "$NET.0/30" lookup 199 2>/dev/null || true ;;
*) echo "usage: sudo $0 up|auth|connect|status|check|down <display 5-9> ..." >&2; exit 2 ;;
esac
