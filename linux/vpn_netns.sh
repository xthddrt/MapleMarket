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
#   sudo linux/vpn_netns.sh history N           the exit IPs its sandbox has run under, newest first (the IP mystvpn SAYS: not the address the
#                                               internet sees, `status`'s "seen from inside"; the sandbox's zone follows linux/sandbox_exit.py)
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
in_ns() {   # a command in the namespace with the no-op resolvconf
    [ -x "$NOOP/resolvconf" ] || { mkdir -p "$NOOP" && printf '#!/bin/sh\nexit 0\n' > "$NOOP/resolvconf" && chmod 755 "$NOOP/resolvconf"; }
    # (mystvpn and wg-quick run with their own PATH: the no-op is bind-mounted over resolvconf's target in a private
    #  mount namespace that only this command sees)
    unshare -m --propagation private sh -c 'mount --bind "$1" "$(readlink -f /usr/sbin/resolvconf)" && shift &&
        exec ip netns exec "$@"' _ "$NOOP/resolvconf" "$NS" "$@" 9>&-   # (not connect's lock: nothing it starts keeps it)
}
myst() { in_ns env XDG_CONFIG_HOME="$CONF" mystvpn "$@"; }
others_ips() {   # (the exit IPs of this PC's other connected mm* tunnels)
    for o in $(ip netns list | awk '{print $1}' | grep -x 'mm[0-9]*'); do
        [ "$o" = "$NS" ] && continue
        ip netns exec "$o" env XDG_CONFIG_HOME="/root/mystvpn-$o" mystvpn status 2>/dev/null |
            awk '/^Connected:/{c=$2} /^IP address:/{if (c == "yes") print $3}'
    done
}
tunnel_up() { [ -e "/run/netns/$NS" ] && ip netns exec "$NS" wg show all fwmark 2>/dev/null | grep -q 0x4d56; }
# (a wg-quick that failed half-way leaves its interface and catch-all routes: every request in the namespace, mystvpn's
#  own too, then times out until it is removed; :6, 2026-11-26 07:43)
clear_wg() { for w in $(ip -n "$NS" -br link show type wireguard 2>/dev/null | awk '{print $1}'); do ip -n "$NS" link del "$w"; done; }
# (the tunnel's own UDP still carries the inner socket's uid: marked, it passes the kill switch)
mark_wg() { for w in $(ip -n "$NS" -br link show type wireguard | awk '{print $1}'); do ip netns exec "$NS" wg set "$w" fwmark 0x4d56; done; }
# The tunnel carries the sandbox's traffic out, asked the way pasta sends it (as the user, through the kill switch):
# mystvpn says "Connected: yes" over an exit that reaches nothing (:6's Calgary exit went dead, 2026-11-26 07:33)
reaches() { ip netns exec "$NS" setpriv --reuid "$USERID" --regid "$USERID" --clear-groups \
                curl -s -o /dev/null --max-time 10 --retry 2 --retry-all-errors https://1.1.1.1/cdn-cgi/trace; }
# How fast the exit is to the game (owner, 2026-11-29: "be more selective in the vpn before we choose it ... so that we get
# less of these slow ones"): the median TCP connect time, ms, to the game's servers on AWS in Oregon (the launcher's
# 35.164.63.25:443; the channel servers are beside it), asked as the sandbox's user through the tunnel; 9999: no answer.
# A new exit over GAME_MS_MAX is passed over in `connect` (2026-11-29: mm5's Vancouver exit 137-175 ms cut :5 to 456 rooms an
# hour; its Montreal one, 73-78 ms, 580; this PC without a VPN 38 ms; Toronto 86-90, Calgary 112-124)
GAME_MS_MAX=100
game_ms() { ip netns exec "$NS" setpriv --reuid "$USERID" --regid "$USERID" --clear-groups python3 -I -c '
import socket, statistics, time
ts = []
for _ in range(5):
    s = socket.socket(); s.settimeout(2); t = time.time()
    try:
        s.connect(("35.164.63.25", 443)); ts.append((time.time() - t) * 1000)
    except OSError:
        pass
    finally:
        s.close()
    time.sleep(0.2)
print(round(statistics.median(ts)) if len(ts) >= 3 else 9999)'; }
# The saved Mysterium connection again, same exit IP (owner, 2026-11-22: "Yes, build it"): mystvpn always asks with
# reset_connection true, which hands out a new IP every time (4 of 4, mm5 2026-11-22); false gives back the
# connection Mysterium still holds for this key: the same IP, also after the tunnel was gone 3 min. `disconnect` ends
# it. Only for the same country (and city, when one is asked for). Prints the exit IP; fails with nothing changed but
# the tunnel taken down.
resume() {
    local d=$CONF/mystvpn ip
    [ -s "$d/session.json" ] || return 1
    clear_wg
    myst cities --country "$1" >/dev/null 2>&1   # (an API call of its own: renews an expired access token)
    ip=$(ip netns exec "$NS" python3 -I - "$d" "$1" "${2:-}" <<'PY'
import json, os, sys, urllib.request
d, cc, city = sys.argv[1:4]
s = json.load(open(f"{d}/session.json"))
if s["country"].upper() != cc.upper() or (city and s["city"].lower() != city.lower()):
    sys.exit(f"saved connection is {s['country']} {s['city']}, not {cc} {city}")
body = {"public_key": s["public_key"], "country": s["country"].upper(), "city": s["city"], "ip_type": s["ip_type"],
        "os_type": "linux-cli", "cli_version": "0.3.2", "os_version": "", "reset_connection": False}
req = urllib.request.Request("https://api.mysteriumvpn.com/api/v1/connection/connect", json.dumps(body).encode(),
                             {"Content-Type": "application/json", "Accept": "application/json",
                              "User-Agent": "Go-http-client/1.1",   # (mystvpn's own; Python's gets 403)
                              "Authorization": "Bearer " + open(f"{d}/credentials/access_token").read().strip()})
r = json.load(urllib.request.urlopen(req, timeout=60))
if not r.get("exit_ip") or "%private_key%" not in r.get("wg_config", ""):
    sys.exit("no connection in the answer")
tmp = s["config_path"] + ".new"
with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
    f.write(r["wg_config"].replace("%private_key%", s["private_key"]))
os.replace(tmp, s["config_path"])
s.update(session_id=r.get("id") or s["session_id"], exit_ip=r["exit_ip"])
with open(f"{d}/session.json.new", "w") as f:
    json.dump(s, f)
os.chmod(f"{d}/session.json.new", 0o600); os.replace(f"{d}/session.json.new", f"{d}/session.json")
print(r["exit_ip"])
PY
) || return 1
    in_ns wg-quick up "$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["config_path"])' "$d/session.json")" >/dev/null 2>&1 || return 1
    mark_wg
    echo "$ip"
}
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
         # One connect at a time: the runner's sandbox start and another connect at once broke each other's wg-quick
         # (2026-11-26 07:40); the one that waited is done when the first left a tunnel that reaches out
         exec 9>"$CONF/connect.lock"
         flock -w 900 9 || { echo "$NS: another connect has run for 15 min" >&2; exit 1; }
         if [ -z "${3:-}" ] && tunnel_up && reaches; then echo "$NS: connected, and it reaches out"; exit 0; fi
         if [ -z "${3:-}" ]; then
             read -r _ _ cc city < <(tail -n1 "$HIST" 2>/dev/null)
             [ -n "${cc:-}" ] || { echo "$NS: no country given and no earlier exit IP on record" >&2; exit 2; }
             set -- "$1" "$2" "$cc" "$( [ "$city" = - ] || echo "$city")"
         fi
         taken=$(others_ips); ip=""; mine=$(hist_ips "$3" "${4:-}"); tries=8   # (was 5 without a history: room for GAME_MS_MAX)
         # First the saved connection again (same IP); only if that fails, another tunnel has its IP or it reaches
         # nothing (a dead exit: then not looked for again below, and a fresh connection), the tries
         if ip=$(resume "$3" "${4:-}") && ! grep -qxF "$ip" <<< "$taken"; then
             # (the saved connection can come back on another exit, its node gone: a new IP, held to GAME_MS_MAX as any new
             #  one; 2026-11-29 06:05, mm5's came back at 137 ms)
             if reaches && { grep -qxF "$ip" <<< "$mine" || [ "$(game_ms)" -le "$GAME_MS_MAX" ]; }; then
                 echo "$NS: resumed its saved connection: exit IP $ip ($(game_ms) ms to the game)"; tries=0
             elif reaches; then echo "$NS: its saved connection came back on a new exit IP $ip, slow to the game: a new one" >&2
                  taken=$(printf '%s\n%s' "$taken" "$ip"); ip=""; tries=8
             else echo "$NS: its saved connection's exit IP $ip reaches nothing: a new one" >&2
                  taken=$(printf '%s\n%s' "$taken" "$ip"); mine=$(grep -vxF "$ip" <<< "$mine" || true); ip=""; tries=8; fi
         else ip=""; fi
         for try in $(seq 1 $tries); do
             # (down first: a dead tunnel's routes also carry mystvpn's own requests, "request timed out")
             myst disconnect >/dev/null 2>&1 || true
             clear_wg
             ip=""
             myst connect --ip-type residential --country "$3" ${4:+--city "$4"} &&
                 ip=$(myst status 2>/dev/null | awk '/^Connected:/{c=$2} /^IP address:/{if (c == "yes") print $3}')
             if [ -n "$ip" ] && ! grep -qxF "$ip" <<< "$taken"; then
                 mark_wg
                 if ! reaches; then
                     echo "$NS: exit IP $ip reaches nothing: connecting again ($try/$tries)" >&2
                     taken=$(printf '%s\n%s' "$taken" "$ip"); mine=$(grep -vxF "$ip" <<< "$mine" || true); ip=""; continue
                 fi
                 # (a new exit too slow to the game: another, while tries are left; one this account had before is kept
                 #  whatever its speed: its address is the account's, and a new one asks the owner to sign in again)
                 ms=$(game_ms)
                 if [ "$ms" -gt "$GAME_MS_MAX" ] && ! grep -qxF "$ip" <<< "$mine" && [ "$try" -lt "$tries" ]; then
                     echo "$NS: exit IP $ip is slow to the game ($ms ms, over $GAME_MS_MAX): connecting again ($try/$tries)" >&2
                     taken=$(printf '%s\n%s' "$taken" "$ip"); ip=""; continue
                 fi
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
         echo "$NS: $(game_ms) ms to the game (a new exit is kept at $GAME_MS_MAX or under, or when tries ran out)"
         if [ -z "$mine" ]; then echo "$NS: unique exit IP $ip (no earlier IP on record)"
         elif grep -qxF "$ip" <<< "$mine"; then echo "$NS: unique exit IP $ip (its #$(grep -nxF "$ip" <<< "$mine" | cut -d: -f1) most recent)"
         else echo "$NS: unique exit IP $ip (a new one; earlier: $(tr '\n' ' ' <<< "$mine" | cut -c1-80))"; fi
         mark_wg ;;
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
