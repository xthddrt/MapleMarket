#!/bin/bash
# One game display's own Mysterium residential VPN (owner, 2026-11-21: "two wayland scraper runner going and each gets a
# different residential vpn"): a network namespace mm<N> joined to this PC by a veth pair, its own mystvpn (own sign-in
# and state in /root/mystvpn-mm<N>, own WireGuard tunnel inside the namespace), the tunnel's UDP out through the Wi-Fi
# (policy table 199, so it never rides this PC's own VPN). linux/sandbox.sh always starts that display's pasta inside it
# (no tunnel, no sandbox). Kill switch: inside the namespace the user's programs (pasta: uid 1000) may
# send only through the tunnel or loopback; mystvpn (root) still reaches its servers to connect.
#
#   sudo linux/vpn_netns.sh up N                the namespace (again after a reboot or a Wi-Fi change; idempotent)
#   sudo linux/vpn_netns.sh auth N              sign that namespace's mystvpn in (browser approval)
#   sudo linux/vpn_netns.sh connect N [CC [city]] connect it (residential; no CC: where its newest exit IP was); prefers an exit IP this tunnel's sandbox ran under before
#                                               (newest first: mystvpn cannot pick an IP, so it connects again until one comes up)
#   sudo linux/vpn_netns.sh status N            its mystvpn status and the public IP seen from inside
#   sudo linux/vpn_netns.sh check N             exit 0 only when its tunnel is up (linux/sandbox.sh); notes its exit IP in the history
#   sudo linux/vpn_netns.sh history N           the exit IPs its sandbox has run under, newest first
#   sudo linux/vpn_netns.sh down N              disconnect and remove the namespace
set -eu
cmd=${1:-}; N=${2:-}
case "$N" in [1-9]|[1-9][0-9]) ;; *) echo "usage: sudo $0 up|auth|connect|status|check|down <N: display 5-9, or 1-99 for others> ..." >&2; exit 2 ;; esac
NS=mm$N; H=mmv${N}h; I=mmv${N}n; NET=10.199.$N; CONF=/root/mystvpn-$NS
USERID=${SUDO_UID:-1000}
# (resolvconf, from wg-quick inside the namespace, reached this PC's systemd-resolved and set the tunnel's DNS on the
#  PC's link of the same number: the Wi-Fi's too, 2026-11-21; or failed, "Link 14 not known". A no-op one instead: the
#  namespace's DNS is /etc/netns/mm<N>/resolv.conf)
NOOP=/var/lib/mm-vpn-noop   # (not /run: mounted noexec)
myst() {
    [ -x "$NOOP/resolvconf" ] || { mkdir -p "$NOOP" && printf '#!/bin/sh\nexit 0\n' > "$NOOP/resolvconf" && chmod 755 "$NOOP/resolvconf"; }
    # (mystvpn runs wg-quick with its own PATH: the no-op is bind-mounted over resolvconf's target in a private mount
    #  namespace that only this mystvpn sees)
    unshare -m --propagation private sh -c 'mount --bind "$1" "$(readlink -f /usr/sbin/resolvconf)" && shift &&
        exec ip netns exec "$@"' _ "$NOOP/resolvconf" "$NS" env XDG_CONFIG_HOME="$CONF" mystvpn "$@"
}
others_ips() {   # (the exit IPs of this PC's other connected mm* tunnels)
    for o in $(ip netns list | awk '{print $1}' | grep -x 'mm[0-9]*'); do
        [ "$o" = "$NS" ] && continue
        ip netns exec "$o" env XDG_CONFIG_HOME="/root/mystvpn-$o" mystvpn status 2>/dev/null |
            awk '/^Connected:/{c=$2} /^IP address:/{if (c == "yes") print $3}'
    done
}
tunnel_up() { [ -e "/run/netns/$NS" ] && ip netns exec "$NS" wg show all fwmark 2>/dev/null | grep -q 0x4d56; }
# The exit IPs this display's sandbox has run under (owner, 2026-11-21: "save what the last residential vpn was for an account
# and try that first"; a display is one account): lines "epoch ip country city", newest last, written by `check`.
HIST=$CONF/exit-history
hist_ips() {   # newest first, each once, for country $1 and city $2 (city empty: any)
    [ -s "$HIST" ] || return 0
    tac "$HIST" | awk -v c="$1" -v city="$2" 'tolower($3) == tolower(c) && (city == "" || tolower($4) == tolower(city)) && !seen[$2]++ {print $2}'
}
note_ip() {    # the tunnel's current exit IP into the history, unless it is already the newest entry
    local ip cc city
    read -r ip cc city < <(myst status 2>/dev/null | awk '/^Connected:/{c=$2} c == "yes" && /^IP address:/{ip=$3} c == "yes" && /^Country:/{cc=$2} c == "yes" && /^City:/{city=$2} END{print ip, cc, city}')
    [ -n "$ip" ] || return 0
    mkdir -p "$CONF"
    [ "$(tail -n1 "$HIST" 2>/dev/null | awk '{print $2}')" = "$ip" ] || echo "$(date +%s) $ip $cc ${city:--}" >> "$HIST"
}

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
connect) # Each tunnel its own exit IP (owner, 2026-11-21: "add a check so each runner gets a unique IP"; two of 11
         # tunnels had come out on the same Calgary address): one another mm* tunnel has, connect again; still not
         # unique after 5 tries: disconnected (no sandbox starts without it).
         # An IP this display's sandbox ran under before is preferred, newest first (the account keeps its address): the
         # newest is taken at any try, an older one from the 3rd try on; with a history there are 8 tries.
         # No country given: the place of this display's newest exit IP (owner, 2026-11-22: stay in the same city and
         # IP; a reconnect from linux/sandbox.sh passes none).
         if [ -z "${3:-}" ]; then
             read -r _ _ cc city < <(tail -n1 "$HIST" 2>/dev/null)
             [ -n "${cc:-}" ] || { echo "$NS: no country given and no earlier exit IP on record" >&2; exit 2; }
             set -- "$1" "$2" "$cc" "$( [ "$city" = - ] || echo "$city")"
         fi
         taken=$(others_ips); ip=""; mine=$(hist_ips "$3" "${4:-}"); tries=5; [ -n "$mine" ] && tries=8
         for try in $(seq 1 $tries); do
             # (down first: a dead tunnel's routes also carry mystvpn's own requests, "request timed out")
             myst disconnect >/dev/null 2>&1 || true
             ip=""
             myst connect --ip-type residential --country "$3" ${4:+--city "$4"} &&
                 ip=$(myst status 2>/dev/null | awk '/^Connected:/{c=$2} /^IP address:/{if (c == "yes") print $3}')
             if [ -n "$ip" ] && ! grep -qxF "$ip" <<< "$taken"; then
                 [ -z "$mine" ] && break
                 rank=$(grep -nxF "$ip" <<< "$mine" | cut -d: -f1)
                 [ "$rank" = 1 ] && break
                 [ -n "$rank" ] && [ "$try" -ge 3 ] && break
                 echo "$NS: exit IP $ip is not one of this account's recent ones (${rank:+#$rank, }looking for #1): connecting again ($try/$tries)" >&2
                 [ "$try" -lt "$tries" ] && continue
                 break   # (nothing known came up: this unique one stays)
             fi
             echo "$NS: exit IP '${ip:-none}' is another tunnel's or missing: connecting again ($try/$tries)" >&2; ip=""
         done
         [ -n "$ip" ] || { myst disconnect >/dev/null 2>&1; echo "$NS: no unique exit IP after $tries tries: disconnected" >&2; exit 1; }
         if [ -z "$mine" ]; then echo "$NS: unique exit IP $ip (no earlier IP on record)"
         elif grep -qxF "$ip" <<< "$mine"; then echo "$NS: unique exit IP $ip (its #$(grep -nxF "$ip" <<< "$mine" | cut -d: -f1) most recent)"
         else echo "$NS: unique exit IP $ip (a new one; earlier: $(tr '\n' ' ' <<< "$mine" | cut -c1-80))"; fi
         # (the tunnel's own UDP still carries the inner socket's uid: marked, it passes the kill switch)
         for w in $(ip -n "$NS" -br link show type wireguard | awk '{print $1}'); do ip netns exec "$NS" wg set "$w" fwmark 0x4d56; done ;;
status) myst status || true
        echo "seen from inside (as uid $USERID): $(ip netns exec "$NS" setpriv --reuid "$USERID" --regid "$USERID" --clear-groups \
            curl -s --max-time 10 https://1.1.1.1/cdn-cgi/trace | grep -E '^(ip|loc)=' | tr '\n' ' ')" ;;
check) tunnel_up && { note_ip; true; } ;;
history) [ -s "$HIST" ] && tac "$HIST" | awk '{printf "%s  %s  %s %s\n", strftime("%F %T", $1), $2, $3, $4}' || echo "no history for $NS" ;;
down) myst disconnect 2>/dev/null || true
      ip link del "$H" 2>/dev/null || true; ip netns del "$NS" 2>/dev/null || true
      iptables -t nat -D POSTROUTING -s "$NET.0/30" -o "$(ip -4 route show default table 199 | awk '{print $5}')" -j MASQUERADE 2>/dev/null || true
      ip rule del from "$NET.0/30" lookup 199 2>/dev/null || true ;;
*) echo "usage: sudo $0 up|auth|connect|status|check|history|down <display 5-9> ..." >&2; exit 2 ;;
esac
