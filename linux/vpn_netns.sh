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
#   sudo linux/vpn_netns.sh logout N            disconnect it and remove its sign-in (then `auth N`: another account)
#   sudo linux/vpn_netns.sh connect N [CC [city]] connect it (residential; no CC: where its newest exit IP was); prefers an exit IP this tunnel's sandbox ran under before
#                                               (newest first: mystvpn cannot pick an IP, so it connects again until one comes up);
#                                               only in VPN_COUNTRIES (below: Canada and the US since 2026-12-22)
#   sudo linux/vpn_netns.sh status N            its mystvpn status and the public IP seen from inside
#   sudo linux/vpn_netns.sh check N             exit 0 only when its tunnel is up in one of VPN_COUNTRIES (linux/sandbox.sh); notes its exit IP in the history
#   sudo linux/vpn_netns.sh allowed N CC [IP]   exit 0 only when country CC is one of VPN_COUNTRIES and IP isn't in BLOCKED_EXITS (linux/sandbox.sh, on the live exit)
#   sudo linux/vpn_netns.sh signed_in N         prints yes when that namespace's mystvpn is signed in, no when not (linux/new_display.sh: a test
#                                               of /root needs sudo, and some PCs' sudo allows only this script)
#   sudo linux/vpn_netns.sh history N           the exit IPs its sandbox has run under, newest first (the IP mystvpn SAYS: not the address the
#                                               internet sees, `status`'s "seen from inside"; the sandbox's zone follows linux/sandbox_exit.py)
#   sudo linux/vpn_netns.sh down N              disconnect and remove the namespace and its DNS file ("new" after it: accepted)
#   sudo linux/vpn_netns.sh down N keep         the same, but Mysterium's connection kept: the next start resumes it, same exit IP
#   sudo linux/vpn_netns.sh forget N            its tunnel down and its exit-history emptied: a new display's build exits (installer and
#                                               launcher downloads, no account) aren't its account's, so its first start doesn't
#                                               go back to one of them (linux/new_display.sh at its end)
#   sudo linux/vpn_netns.sh fetch N URL FILE    download URL through the tunnel, as the user (not root), into FILE: a display's own
#                                               copy of Nexon's installer (linux/new_display.sh); exit 1 when the tunnel isn't up
#   sudo linux/vpn_netns.sh plans               every tunnel's Mysterium plan (vpn_plans.py; the PCs tab): mm<N>, its sign-in's
#                                               fingerprint (- signed out), 1 when connected
#   sudo linux/vpn_netns.sh countries N CC [CC ...]  this display's own exit countries in place of VPN_COUNTRIES (- : back to
#                                               VPN_COUNTRIES); only on the owner's word for that display. Prints them
#   sudo linux/vpn_netns.sh take N OLD          move mm<OLD>'s Mysterium sign-in to mm<N> (OLD's tunnel taken down first), its
#                                               exit-history left behind: a deleted display's sign-in for a new one. Refused when
#                                               mm<N> is signed in already (one sign-in in two tunnels at once breaks both)
set -eu
cmd=${1:-}; N=${2:-}
# plans: every tunnel's Mysterium plan, "mm<N> <fingerprint|-|?> <connected 1|0>" (vpn_plans.py: the PCs tab counts each plan's
# lines; the fingerprint is the sign-in's account id hashed, never the token; owner, 2026-12-10: "build something that our server
# or website knows this and its in the pc tab")
# places: this PC's own preferred exit cities, tried after a display's own last cities and before FAST_PLACES (owner,
# 2026-12-21, Mini-2: "make that a default on this mini-pc so prefer calgary Vancouver or Toronto vs Quebec"). In
# PC_PLACES, one "CC city" a line; a PC without the file keeps FAST_PLACES' order. Not in git: each PC its own.
#   sudo linux/vpn_netns.sh places "CA calgary" "CA vancouver" ...   set them, in that order
#   sudo linux/vpn_netns.sh places -                                  remove them (FAST_PLACES' order again)
#   sudo linux/vpn_netns.sh places                                    print them
PC_PLACES=/root/mystvpn-pc-places
if [ "$cmd" = places ]; then
    shift
    if [ "${1:-}" = - ]; then rm -f "$PC_PLACES"
    elif [ $# -gt 0 ]; then
        for pl in "$@"; do [[ "$pl" =~ ^[A-Za-z]{2}\ [A-Za-z-]+$ ]] || { echo "'$pl' isn't \"CC city\" (e.g. \"CA toronto\")" >&2; exit 2; }; done
        printf '%s\n' "$@" | awk '{print toupper($1), tolower($2)}' > "$PC_PLACES.new" && mv "$PC_PLACES.new" "$PC_PLACES"
    fi
    if [ -s "$PC_PLACES" ]; then echo "this PC's places first: $(paste -sd, "$PC_PLACES" | sed 's/,/, /g')"
    else echo "this PC has no places of its own: FAST_PLACES' order"; fi
    exit 0
fi
if [ "$cmd" = plans ]; then
    for d in /root/mystvpn-mm*; do
        ns=${d#/root/mystvpn-}
        case "$ns" in mm[0-9]|mm[0-9][0-9]) ;; *) continue ;; esac
        plan=-
        [ -s "$d/mystvpn/credentials/access_token" ] &&
            plan=$(python3 "$(dirname "$(readlink -f "$0")")/../vpn_plans.py" fingerprint "$d/mystvpn/credentials/access_token" 2>/dev/null || echo "?")
        up=0
        [ -e "/run/netns/$ns" ] && ip netns exec "$ns" wg show all fwmark 2>/dev/null | grep -q 0x4d56 && up=1
        echo "$ns ${plan:-?} $up"
    done
    exit 0
fi
case "$N" in [1-9]|[1-9][0-9]) ;; *) echo "usage: sudo $0 up|auth|logout|connect|status|check|down <N: display 5-9, or 1-99 for others> ..." >&2; exit 2 ;; esac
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
# (signed in: its token there, not just its folder: mm9's stood empty after a logout and read as signed in, so a new
#  display's build didn't offer a stopped display's sign-in; 2026-12-05)
TOKEN=credentials/access_token
tunnel_up() { [ -e "/run/netns/$NS" ] && ip netns exec "$NS" wg show all fwmark 2>/dev/null | grep -q 0x4d56; }
# (a wg-quick that failed half-way leaves its interface and catch-all routes: every request in the namespace, mystvpn's
#  own too, then times out until it is removed; :6, 2026-11-26 07:43)
# Mysterium's "HTTP status 429 (Too Many Requests)": a back-to-back run of connects (each place, the final tries, the
# sandbox's starts a few seconds apart) got only that for every place, "exit IP 'none'" (:6 2026-11-30 00:04-00:08,
# no sandbox for 5 min; owner: "fix this no vpn thing"). The same connect again every RATE_WAIT_S (owner: "not too fast
# but not too slow ... maybe 15 seconds"), RATE_TRIES in all; still 429: exit 9, the whole connect stopped (no more
# places: each would get 429 too), for the next start to try.
RATE_WAIT_S=15; RATE_TRIES=4
myst_connect() {
    local out
    for _ in $(seq "$RATE_TRIES"); do
        out=$(myst connect "$@" 2>&1) && { printf '%s\n' "$out"; return 0; }
        grep -qiE "429|too many requests" <<< "$out" || { printf '%s\n' "$out"; return 1; }
        echo "$NS: Mysterium: too many requests (429): the same connect again in $RATE_WAIT_S s" >&2
        sleep "$RATE_WAIT_S"
    done
    echo "$NS: Mysterium still answers 429 (too many requests): connecting stopped, the next start tries again" >&2
    return 9
}
clear_wg() { for w in $(ip -n "$NS" -br link show type wireguard 2>/dev/null | awk '{print $1}'); do ip -n "$NS" link del "$w"; done; }
# (the tunnel's own UDP still carries the inner socket's uid: marked, it passes the kill switch)
mark_wg() { for w in $(ip -n "$NS" -br link show type wireguard | awk '{print $1}'); do ip netns exec "$NS" wg set "$w" fwmark 0x4d56; done; }
# The tunnel carries the sandbox's traffic out, asked the way pasta sends it (as the user, through the kill switch):
# mystvpn says "Connected: yes" over an exit that reaches nothing (:6's Calgary exit went dead, 2026-11-26 07:33)
# (4 s, once more on a failure: a dead exit is known in ~8 s, not 30; owner, 2026-11-29: "minimum time per try")
reaches() { ip netns exec "$NS" setpriv --reuid "$USERID" --regid "$USERID" --clear-groups \
                curl -s -o /dev/null --max-time 4 --retry 1 --retry-all-errors https://1.1.1.1/cdn-cgi/trace && dns_true; }
# ...and its DNS tells the truth: some exits answer every name lookup themselves (port 53, whatever server is asked) and
# block names with 0.0.0.0. mini-4 :10's Toronto exit, 2026-12-05 11:46: geolocation.onetrust.com -> 0.0.0.0, so
# sandbox_exit.py couldn't read the exit's region and the sandbox refused to start (owner: "speed up the wayland launcher
# process ... there must be a faster way to get it to the signin page"). Such an exit counts as reaching nothing: connect
# takes the next one before any start. (The region lookup's own name, the one a start needs; up to 6 s: resolv.conf's
# 1 s a try, both servers.)
dns_true() {
    local a
    a=$(ip netns exec "$NS" setpriv --reuid "$USERID" --regid "$USERID" --clear-groups \
            timeout 6 getent ahostsv4 geolocation.onetrust.com 2>/dev/null | awk 'NR == 1 {print $1}')
    case "$a" in
        ""|0.*|127.*) echo "$NS: its DNS answers ${a:-nothing} for geolocation.onetrust.com (it blocks names: no sandbox could start)" >&2
                      return 1 ;;
    esac
}
# How fast the exit is to the game (owner, 2026-11-29: "be more selective in the vpn before we choose it ... so that we get
# less of these slow ones"): the median TCP connect time, ms, to the game's servers on AWS in Oregon (the launcher's
# 35.164.63.25:443; the channel servers are beside it), asked as the sandbox's user through the tunnel; 9999: no answer.
# A new exit over GAME_MS_MAX is passed over in `connect` (2026-11-29: mm5's Vancouver exit 137-175 ms cut :5 to 456 rooms an
# hour; its Montreal one, 73-78 ms, 580; this PC without a VPN 38 ms; Toronto 86-90, Calgary 112-124)
GAME_MS_MAX=200      # a new exit IP: at most this, the first one kept (owner, 2026-11-30: "200ms is good enough"; at 100 none
# of ~75 exits measured that night on HOME-1 passed (129-1047 ms; 4 in 10 at 200 or under), so every connect measured all
# TRIES and connected again to the fastest, 4-6 connects an attempt: Mysterium's 429 on each, 15 s apiece (myst_connect),
# and :5 out of the game for 40 min. The game's ms counts lost packets too: the median + 100 per delayed ask past the first)
GAME_MS_KNOWN=9998   # an IP this display had before (a new one asks the owner to sign in): kept at any speed the game
# answers (9999: no answer). Owner, 2026-11-30: "so why did we even remove this. i thought that was a key piece of our vpn
# work previously. to save the ip used", then "Any speed". Before 2026-11-29 06:17 a known exit was kept whatever its speed
# (a931193); 77b49e6 then held it to 130 ms (most on this Wi-Fi: 130-230), so a reconnect dropped the saved exit for the
# fastest of 3 new ones. Every new IP is a Google sign-in (33 on 10 PCs 21:00-00:40 that night, 0 the night before), often
# "Verify it's you", and the new exits moved address within 10-90 min (15 drifts; none the night before, when each tunnel
# had kept one IP for days). Each test connect can also end another tunnel's session on the same node (a931193, mm5 06:05)
PLACES_OWN=3         # the display's own last cities tried first (the account stays in 2-3 places)
TRIES=3              # exits measured at most in one connect, then the fastest of them is kept (owner, 2026-11-29: "just pick
                     # the best of 3 tries. if you can't find one that meets the 100ms")
ATTEMPTS_MAX=4       # connects at most, those that gave no exit or a dead one included (was 6: with FINAL_TRIES up to 10
                     # connects per attempt, on every PC at once: Mysterium's 429, 2026-11-30)
# A new exit that reaches out and is fast is kept, never dropped for one this display had before (owner, 2026-12-16: "i prefer an
# older connection but you shouldn't be dropping good connected vpn if you are already on one"; :12 that morning had a good one
# twice, dropped both, then Mysterium's 429 to every connect after). The older one is still tried first: the saved connection,
# then the display's own cities. (2026-12-14 to 16: up to 3 connects more for one it had)
FINAL_TRIES=3        # none fast enough: connects at most to get one of the measured places' exits back (final_connect; was 4)
FAST_PLACES=("US oregon" "US washington" "US california" "US nevada" "US idaho" "US utah" "CA quebec" "CA montreal" "CA toronto"
             "CA ottawa" "CA calgary" "CA vancouver")
# (the places after the display's own: the game's servers are in Oregon; measured 2026-11-29 from Regina: Quebec 82 ms,
#  Montreal 73-78, Toronto 86-90, Ottawa 114, Calgary 112-124, Vancouver 131-175; US ones not measured yet. Only those
#  in VPN_COUNTRIES are tried)
# Exits only in these countries, Mysterium's codes, space-separated. Canada and the US since 2026-12-22 (owner: "right now
# its Canada only but I want it to be all Canada or USA VPNs are allowed"); Canada only 2026-12-02 to 12-22 (after three
# new scraper accounts were banned 11-30 to 12-02: "lets only use vpn from Canada, nothing from USA going forward until i
# change it"); Canada or the US before (owner, 2026-11-29). Every connect leaves other countries out: the display's own
# last cities, FAST_PLACES, and a country given by hand (refused). A tunnel up in another country fails `check` and is
# connected again (linux/sandbox.sh), and linux/sandbox.sh starts no sandbox whose live exit is elsewhere (`allowed`).
# A display's own list (`countries N`) still overrides this.
VPN_COUNTRIES="CA US"
# One display's own countries in place of VPN_COUNTRIES: $CONF/countries, set by `countries N CC [CC ...]`, cleared by
# `countries N -` (owner, 2026-12-20, Mini-2 :11 before its Nexon sign-up: "can you choose another ip address this time a usa
# one and restart the wayland. i want to try to sign up again"). It stays with the display, not its sign-in (take).
VPN_DEFAULT=$VPN_COUNTRIES
[ -s "$CONF/countries" ] && VPN_COUNTRIES=$(tr -cs 'A-Za-z' ' ' < "$CONF/countries" | tr 'a-z' 'A-Z')
allowed_cc() { [ -n "${1:-}" ] && grep -qiwF -- "$1" <<< "$VPN_COUNTRIES"; }
# Exit IPs never used, space-separated (owner, 2026-12-17: "VPN exit 174.95.3.110 the quebec one, please put this in blocked
# ip addresses as in ones we will nto use"). For good, on every PC; not vpn_quality's list of unreliable ones, which is off
# (BAD_SKIP). A connect that comes out on one goes on to the next place, a saved connection or a tunnel already up on one
# is connected again, and linux/sandbox.sh starts no sandbox whose live exit is one (`check`, `allowed`). 2026-12-18, the
# three other Quebec exits the blocked accounts shared (owner: "put those 4 vpn ip addresses into our list of never
# connect"; OWNER_DECISIONS 289).
BLOCKED_EXITS="174.95.3.110 184.144.208.228 24.202.142.123 76.65.184.97"
blocked() { [ -n "${1:-}" ] && tr ' ' '\n' <<< "$BLOCKED_EXITS" | grep -qxF -- "$1"; }
exit_ip() { myst status 2>/dev/null | awk '/^Connected:/{c=$2} c == "yes" && /^IP address:/{print $3; exit}'; }   # (empty: not known)
allowed_places() {   # stdin: lines "CC city"; stdout: those in VPN_COUNTRIES
    local cc rest
    while read -r cc rest; do allowed_cc "$cc" && printf '%s %s\n' "$cc" "$rest"; done
    return 0
}
# The places a connect with no country tries, in order: this display's own last PLACES_OWN cities (newest first: the
# account stays where it was), then this PC's own (PC_PLACES, `places`), then FAST_PLACES; only those in VPN_COUNTRIES, each once
connect_places() {
    { tac "$HIST" 2>/dev/null | awk '!seen[$3" "$4]++ {print $3, $4}' | allowed_places | head -n "$PLACES_OWN"
      [ -n "${PC_PLACES:-}" ] && [ -s "$PC_PLACES" ] && awk 'NF {print $1, $2}' "$PC_PLACES" | allowed_places
      printf '%s\n' "${FAST_PLACES[@]}" | allowed_places; } | awk '!seen[tolower($0)]++'
}
exit_cc() { myst status 2>/dev/null | awk '/^Connected:/{c=$2} c == "yes" && /^Country:/{print $2; exit}'; }   # (empty: not known)
# None fast enough: an exit in the fastest place measured, again. Mysterium can't hand back a chosen IP, so each connect
# there gives another exit in that place. Up to FINAL_TRIES connects, the measured places fastest first, two each; the
# first unique exit that reaches out is kept. Was: one connect in the fastest place, and when that came back with no IP
# (or another tunnel's, or a dead one) the tunnel was disconnected and the sandbox not started, though working exits had
# just been measured (mm5 on Mini-5, 2026-11-29 21:16 and 23:16: "the fastest place (US washington, 183 ms) again: exit
# IP none ... disconnected"; the next start a minute later got one; owner: "Yes, fix and merge").
# $1: lines "ms country city" (city "-": none). Prints the exit IP kept, nothing when none came up. Reads $taken.
final_connect() {
    local tried=0 ms cc city ip rc
    while read -r ms cc city <&4; do   # (fd 4: mystvpn in the loop doesn't eat the list)
        [ -n "$cc" ] || continue
        [ "$city" = - ] && city=""
        for _ in 1 2; do
            [ "$tried" -ge "$FINAL_TRIES" ] && return 0
            tried=$((tried + 1))
            myst disconnect >/dev/null 2>&1 || true
            clear_wg
            ip=""
            rc=0; myst_connect --ip-type residential --country "$cc" ${city:+--city "$city"} >/dev/null || rc=$?
            [ "$rc" = 9 ] && return 9
            [ "$rc" = 0 ] && ip=$(myst status 2>/dev/null | awk '/^Connected:/{c=$2} /^IP address:/{if (c == "yes") print $3}')
            if [ -n "$ip" ] && ! grep -qxF "$ip" <<< "$taken"; then
                mark_wg
                if reaches; then
                    echo "$NS: none at the game's 100 ms: $cc $city ($ms ms when measured) again, try $tried: exit IP $ip" >&2
                    printf '%s\n' "$ip"
                    return 0
                fi
                echo "$NS: none at the game's 100 ms: $cc $city again, try $tried: exit IP $ip reaches nothing" >&2
            else
                echo "$NS: none at the game's 100 ms: $cc $city again, try $tried: exit IP '${ip:-none}' was passed over in this connect (dead or unreliable), or missing" >&2
            fi
        done
    done 4< <(sort -n -k1,1 <<< "$1")
}
fast_enough() {   # $1: the exit IP now up; LAST_MS: its game_ms (LAST_HOW: the median and the asks delayed)
    read -r LAST_MS LAST_HOW <<< "$(game_ms)"
    if grep -qxF "$1" <<< "$mine"; then [ "$LAST_MS" -le "$GAME_MS_KNOWN" ]; else [ "$LAST_MS" -le "$GAME_MS_MAX" ]; fi
}
game_ms() { ip netns exec "$NS" setpriv --reuid "$USERID" --regid "$USERID" --clear-groups python3 -I -c '
import socket, statistics, time
ts, slow, n = [], 0, 10
for _ in range(n):   # (10 quick asks, ~1.5 s on a clean exit; was 3, which a lossy one passed)
    s = socket.socket(); s.settimeout(2.0); t = time.time()
    try:
        s.connect(("35.164.63.25", 443)); ts.append((time.time() - t) * 1000)
        slow += ts[-1] > 800   # (a lost packet: the connect waits ~1 s for its resend)
    except OSError:
        slow += 1
    finally:
        s.close()
    time.sleep(0.05)
med = round(statistics.median(ts)) if len(ts) >= n // 2 else 9999
# (lossy exits pass a median: every PC loses 3-20% in the tunnel, own lines 0%, 2026-11-29 linux/tunnel_check.sh on
#  linux-B, Mini-4, Linux-A; one delayed ask of 10 is noise, each one more counts 100 ms against the exit)
print(min(9999, med + 100 * max(0, slow - 1)), f"(median {med} ms, {slow} of {n} delayed)")'; }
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
import json, os, sys, urllib.error, urllib.request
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
try:
    r = json.load(urllib.request.urlopen(req, timeout=60))
except urllib.error.HTTPError as e:   # (a refusal's own words: which limit a 429 is, and how long to wait; 2026-12-16)
    told = [f"{k}: {v}" for k, v in e.headers.items() if "ratelimit" in k.lower().replace("-", "") or k.lower() == "retry-after"]
    sys.exit(f"saved connection: Mysterium's HTTP {e.code} {e.reason}; {', '.join(told) or 'no limit headers'}; "
             + " ".join(e.read(400).decode(errors="replace").split())[:300])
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
# A saved connection that another live tunnel on this PC is on is never resumed here: one connection in two tunnels breaks
# both (linux-B, 2026-12-15 12:00: the 04:00 take left mm8's connection held, `down keep`; at 12:00 mm8 got mm6's sign-in,
# resumed it, and mm7 and mm8 were both on 174.95.3.110, neither reading a room. Owner: "only reuse a saved connection
# that's free"). other_live: "public_key exit_ip" of every other mm namespace that is up (its session.json, and its newest
# exit-history IP with key "-": the IP a fresh connect gave it, which session.json doesn't hold).
other_live() {
    local d o
    for d in /root/mystvpn-mm*; do
        o=${d##*/mystvpn-}; [ "$o" = "$NS" ] && continue
        ip netns list 2>/dev/null | awk '{print $1}' | grep -qxF "$o" || continue
        [ -s "$d/mystvpn/session.json" ] && python3 -I -c 'import json,sys; s=json.load(open(sys.argv[1])); print(s.get("public_key") or "-", s.get("exit_ip") or "-")' "$d/mystvpn/session.json" 2>/dev/null
        [ -s "$d/exit-history" ] && echo "- $(tail -n1 "$d/exit-history" | awk '{print $2}')"
    done
}
saved_in_use() {   # 0: this display's saved connection (its key or its exit IP) is another live tunnel's
    local s=$CONF/mystvpn/session.json k ip
    [ -s "$s" ] || return 1
    read -r k ip < <(python3 -I -c 'import json,sys; s=json.load(open(sys.argv[1])); print(s.get("public_key") or "-", s.get("exit_ip") or "-")' "$s" 2>/dev/null)
    other_live | awk -v k="${k:--}" -v ip="${ip:--}" '(k != "-" && $1 == k) || (ip != "-" && $2 == ip) {f=1} END {exit !f}'
}
ip_in_use() { other_live | awk -v ip="$1" '$2 == ip {f=1} END {exit !f}'; }   # 0: another live tunnel's exit IP is $1
# The exit IPs this display's sandbox has run under (owner, 2026-11-21: "save what the last residential vpn was for an account
# and try that first"; a display is one account): lines "epoch ip country city", newest last, written by `check`.
HIST=$CONF/exit-history
# Unreliable exits (vpn_quality.py, owner 2026-12-04: "log quality of vpn by ip address and record the ones that are
# unreliable so we skip them"): one IP a line, those that dropped (moved by themselves, or reached nothing) within 30 min
# of a start in the last 7 days, on this PC or any PC (the server's list). connect passes them over: up to BAD_SKIPS_MAX
# such connects, not counted in ATTEMPTS_MAX; past that, kept as any other.
BAD_FILE=$(getent passwd "${SUDO_USER:-root}" | cut -d: -f6)/.local/state/maplemarket/vpn_bad_exits.txt
BAD_SKIPS_MAX=4
# Off (owner, 2026-12-07: "lets remove the unreliable exit list. i think thats stale. just toggle it off"): no exit is
# passed over for being on the list. The record itself is still kept (vpn_quality.py). 1 turns the skipping back on.
BAD_SKIP=0
is_bad() { [ "$BAD_SKIP" = 1 ] && [ -n "${1:-}" ] && [ -s "$BAD_FILE" ] && grep -qxF "$1" "$BAD_FILE"; }
# No exit is passed over for having been another account's (owner, 2026-12-07: "im ok with overlap mysterium vpn ip
# addresses. please do not have a rule against that in the future"). The rule of 2026-12-05 (a new display never on an exit
# any display of any PC had; an old one past up to 4 of them) cost a connect for each one passed over: on 12-07 :11 found
# no exit in six Canadian cities and Mysterium answered 429 to every tunnel of the PC, :6's reconnect too.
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
    # (mystvpn's own lookups, and pasta's --dns-forward of the sandbox's: two resolvers, 1 s each before the next, not
    #  one at 5 s; queries get lost in the tunnel: 6 of 20 to 1.1.1.1 through mm6 on linux-B, 2026-11-29)
    mkdir -p "/etc/netns/$NS"; printf 'nameserver 1.1.1.1\nnameserver 8.8.8.8\noptions timeout:1 attempts:3 rotate\n' > "/etc/netns/$NS/resolv.conf"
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
logout) myst logout ;;   # (disconnected and its sign-in removed: `auth N` signs it into another account; owner, 2026-12-04,
                         #  a second plan: "so we dont hit the 10 limit")
connect) # Each tunnel its own exit IP (owner, 2026-11-21: "add a check so each runner gets a unique IP"; two of 11
         # tunnels had come out on the same Calgary address): one another mm* tunnel has, connect again.
         # Fast first (owner, 2026-11-29: "the vpn doesn't have to be just canada, anything canada or usa is fine ... all i
         # care about is just fast. and you try to keep [each account] in the same city or same two three cities if
         # possible"; since 2026-12-02 only VPN_COUNTRIES, Canada): no country given (a reconnect from linux/sandbox.sh, or `connect N`), the places tried in order are
         # this display's own last PLACES_OWN cities (newest first: the account stays where it was), then FAST_PLACES; a
         # country given: that place only. A place's exit is kept when unique, reaching out and fast enough: a new IP at
         # GAME_MS_MAX or under, an IP this display had before at any speed the game answers (GAME_MS_KNOWN: a new sign-in costs more).
         # Nothing fast anywhere: the last unique one stays. The saved connection (same IP) first, in its own place.
         # One connect at a time: the runner's sandbox start and another connect at once broke each other's wg-quick
         # (2026-11-26 07:40); the one that waited is done when the first left a tunnel that reaches out
         exec 9>"$CONF/connect.lock"
         flock -w 900 9 || { echo "$NS: another connect has run for 15 min" >&2; exit 1; }
         # (a saved connection whose WireGuard config file isn't here: mystvpn refuses every connect, "invalid local
         #  WireGuard config ... no such file". take moves the sign-in's folder, configs and all, and leaves each display its
         #  own session.json, so a display can get back a session.json whose config went away with its old sign-in.
         #  linux-B :6, 2026-12-15 20:00-20:50: not one connect in 50 min. Moved aside, a fresh connect works)
         sj=$CONF/mystvpn/session.json
         if [ -s "$sj" ] && ! [ -e "$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1])).get("config_path") or "/nonexistent")' "$sj" 2>/dev/null || echo /nonexistent)" ]; then
             mv "$sj" "$CONF/session.json.no-config-$(date +%F-%H%M%S)"
             echo "$NS: its saved connection's WireGuard config is gone (it left with an earlier sign-in): a new connection" >&2
         fi
         if [ -z "${3:-}" ] && tunnel_up && reaches; then
             cc_now=$(exit_cc)
             if blocked "$(exit_ip)"; then echo "$NS: connected on an exit IP in BLOCKED_EXITS: connecting again on another" >&2
             elif [ -z "$cc_now" ] || allowed_cc "$cc_now"; then echo "$NS: connected, and it reaches out"; exit 0
             else echo "$NS: connected in $cc_now, not one of VPN_COUNTRIES ($VPN_COUNTRIES): connecting again there" >&2; fi
         fi
         if [ -n "${3:-}" ]; then
              allowed_cc "$3" || { echo "$NS: $3 isn't one of VPN_COUNTRIES ($VPN_COUNTRIES, linux/vpn_netns.sh): not connected" >&2; exit 2; }
              places="$3 ${4:--}"
         else places=$(connect_places)
              [ -n "$places" ] || { echo "$NS: no country given and no place to try in VPN_COUNTRIES ($VPN_COUNTRIES)" >&2; exit 2; }
         fi
         # At most TRIES exits measured (ATTEMPTS_MAX connects), one try per place in order, the list from the top again
         # when places run out; the first one fast enough is kept; none: the fastest of them (owner, 2026-11-29: "make it
         # faster per try. minimum time per try. and second just pick the best of 3 tries. if you can't find one that
         # meets the 100ms"; :5 that afternoon tried 3 times in each of 6 places, ~15 min, all 199-300 ms on Wi-Fi). A place
         # Mysterium says isn't available is passed over at once. Mysterium can't hand out a chosen IP: the fastest is
         # had again exactly when it was the saved connection (resume), else by another connect in its place (final_connect:
         # up to FINAL_TRIES, the next fastest place's after two that gave none).
         n_places=$(wc -l <<< "$places"); ip=""; cur=""; measured=0; attempts=0
         # (no exit IP is left out any more, neither another tunnel's nor one dropped after Google asked: owner, 2026-11-30,
         #  "i don't care if the scraper runners share ip address. you don't have to do avoid vpn". The avoid list had
         #  left :5 with no exit at 01:45: US washington's one IP refused 3 times while Mysterium answered 429 to the rest.
         #  Only an exit that reached nothing in this connect is passed over, below, and the owner's BLOCKED_EXITS)
         taken=$(tr ' ' '\n' <<< "$BLOCKED_EXITS")
         bad_skips=0
         best_ms=99999; best_place=""; best_saved=0; best_ip=""; unavailable=""; k=0; ranked=""
         while read -r pcc pcity <&3; do   # (fd 3: mystvpn and sudo in the loop don't eat the list)
             [ "$measured" -ge "$TRIES" ] || [ "$attempts" -ge "$ATTEMPTS_MAX" ] && break
             k=$((k + 1)); [ "$pcity" = - ] && pcity=""
             grep -qxiF "$pcc $pcity" <<< "$unavailable" && continue
             mine=$(hist_ips "$pcc" "$pcity")
             if [ "$k" -eq 1 ] &&
                ! { saved_in_use && echo "$NS: its saved connection is another live tunnel's on this PC: a new one" >&2; } &&
                ip=$(resume "$pcc" "$pcity") && ! grep -qxF "$ip" <<< "$taken" &&
                ! { ip_in_use "$ip" && echo "$NS: its saved connection came back on exit IP $ip, another live tunnel's on this PC: a new one" >&2; } &&
                ! { is_bad "$ip" && echo "$NS: its saved connection's exit IP $ip is unreliable (vpn_quality): a new one" >&2; }; then
                 attempts=$((attempts + 1))
                 if reaches; then
                     measured=$((measured + 1))
                     if fast_enough "$ip"; then echo "$NS: resumed its saved connection: exit IP $ip ($LAST_MS ms $LAST_HOW)"; cur=$ip; break; fi
                     echo "$NS: its saved connection's exit IP $ip is slow to the game ($LAST_MS ms $LAST_HOW) ($measured/$TRIES)" >&2
                     best_ms=$LAST_MS; best_place="$pcc $pcity"; best_saved=1
                     ranked=$(printf '%s\n%s %s %s' "$ranked" "$LAST_MS" "$pcc" "${pcity:--}")
                 else
                     echo "$NS: its saved connection's exit IP $ip reaches nothing" >&2
                 fi
             fi
             [ "$measured" -ge "$TRIES" ] && break
             # (down first: a dead tunnel's routes also carry mystvpn's own requests, "request timed out")
             myst disconnect >/dev/null 2>&1 || true
             clear_wg
             ip=""; cur=""; attempts=$((attempts + 1))
             rc=0; out=$(myst_connect --ip-type residential --country "$pcc" ${pcity:+--city "$pcity"}) || rc=$?
             [ "$rc" = 9 ] && { myst disconnect >/dev/null 2>&1; exit 9; }
             [ "$rc" = 0 ] && ip=$(myst status 2>/dev/null | awk '/^Connected:/{c=$2} /^IP address:/{if (c == "yes") print $3}')
             if grep -qi "not currently available" <<< "$out"; then
                 echo "$NS: $pcc $pcity: not available now: the next place" >&2
                 unavailable=$(printf '%s\n%s' "$unavailable" "$pcc $pcity"); attempts=$((attempts - 1)); continue
             fi
             if [ -z "$ip" ] || grep -qxF "$ip" <<< "$taken"; then
                 echo "$NS: $pcc $pcity: exit IP '${ip:-none}' was passed over in this connect (blocked, dead or unreliable), or missing${out:+ (mystvpn: $(tail -n1 <<< "$out" | cut -c1-160))}" >&2; ip=""; continue
             fi
             mark_wg
             if ! reaches; then
                 echo "$NS: $pcc $pcity: exit IP $ip reaches nothing" >&2
                 taken=$(printf '%s\n%s' "$taken" "$ip"); ip=""; continue
             fi
             if is_bad "$ip" && [ "$bad_skips" -lt "$BAD_SKIPS_MAX" ]; then
                 echo "$NS: $pcc $pcity: exit IP $ip is unreliable (vpn_quality: it dropped soon after a start lately): the next" >&2
                 bad_skips=$((bad_skips + 1)); attempts=$((attempts - 1))
                 taken=$(printf '%s\n%s' "$taken" "$ip"); ip=""; continue
             fi
             measured=$((measured + 1)); cur=$ip
             fast_enough "$ip" && break
             echo "$NS: $pcc $pcity: exit IP $ip is slow to the game ($LAST_MS ms $LAST_HOW) ($measured/$TRIES)" >&2
             ranked=$(printf '%s\n%s %s %s' "$ranked" "$LAST_MS" "$pcc" "${pcity:--}")
             if [ "$LAST_MS" -lt "$best_ms" ]; then best_ms=$LAST_MS; best_place="$pcc $pcity"; best_saved=0; best_ip=$ip; fi
         done 3< <(for _ in $(seq "$ATTEMPTS_MAX"); do printf '%s\n' "$places"; done)
         ip=$cur
         if [ -n "$best_place" ] && ! { [ -n "$ip" ] && [ "${LAST_MS:-99999}" -le "$best_ms" ]; }; then
             # (none fast enough: the fastest of them again, unless the one up now is it)
             if [ "${best_ip:-}" != "" ] && [ "$ip" = "${best_ip:-}" ]; then :
             elif [ "$best_saved" = 1 ] && ip=$(resume ${best_place}) && reaches; then
                 echo "$NS: none at the game's 100 ms: the fastest, its saved connection, again: exit IP $ip" >&2
             else   # (the measured places, fastest first, up to FINAL_TRIES connects: final_connect)
                 ip=$(final_connect "$ranked" | tail -n1)
             fi
         fi
         [ -n "$ip" ] || { myst disconnect >/dev/null 2>&1; echo "$NS: no unique exit IP in $n_places place(s): disconnected" >&2; exit 1; }
         echo "$NS: exit IP $ip, $(game_ms | sed 's/ / ms /') to the game ($(myst status 2>/dev/null | awk '/^Country:/{c=$2} /^City:/{print c, $2}'))"
         mark_wg ;;
status) myst status || true
        echo "seen from inside (as uid $USERID): $(ip netns exec "$NS" setpriv --reuid "$USERID" --regid "$USERID" --clear-groups \
            curl -s --max-time 10 https://1.1.1.1/cdn-cgi/trace | grep -E '^(ip|loc)=' | tr '\n' ' ')" ;;
check) tunnel_up || exit 1
       cc_now=$(exit_cc)   # (not known: passes; linux/sandbox.sh's `allowed` on the live exit still holds the start)
       [ -z "$cc_now" ] || allowed_cc "$cc_now" || { echo "$NS: its exit is in $cc_now, not one of VPN_COUNTRIES ($VPN_COUNTRIES)" >&2; exit 1; }
       ! blocked "$(exit_ip)" || { echo "$NS: its exit IP is in BLOCKED_EXITS" >&2; exit 1; }
       note_ip ;;
allowed) if ! allowed_cc "${3:-}" || blocked "${4:-}"; then exit 1; fi ;;
signed_in) [ -s "$CONF/mystvpn/$TOKEN" ] && echo yes || echo no ;;
countries) shift 2
    mkdir -p "$CONF"
    if [ "${1:-}" = - ]; then rm -f "$CONF/countries"
    elif [ $# -gt 0 ]; then
        for c in "$@"; do [[ "$c" =~ ^[A-Za-z]{2}$ ]] || { echo "$NS: '$c' isn't a two-letter country code" >&2; exit 2; }; done
        echo "$*" | tr 'a-z' 'A-Z' > "$CONF/countries"
    fi
    echo "$NS: exit countries $( [ -s "$CONF/countries" ] && echo "$(cat "$CONF/countries") (its own)" || echo "$VPN_DEFAULT (VPN_COUNTRIES)")" ;;
history) [ -s "$HIST" ] && tac "$HIST" | awk '{printf "%s  %s  %s %s\n", strftime("%F %T", $1), $2, $3, $4}' || echo "no history for $NS" ;;
down) # (keep: a shift's end. Mysterium still holds the connection, so the next start's resume gets the same exit IP back
      #  and Google sees no new one; owner, 2026-12-14: "retain the same ip address as before")
      [ "${3:-}" = keep ] || myst disconnect 2>/dev/null || true
      ip link del "$H" 2>/dev/null || true; ip netns del "$NS" 2>/dev/null || true
      iptables -t nat -D POSTROUTING -s "$NET.0/30" -o "$(ip -4 route show default table 199 | awk '{print $5}')" -j MASQUERADE 2>/dev/null || true
      ip rule del from "$NET.0/30" lookup 199 2>/dev/null || true
      rm -rf "/etc/netns/$NS" ;;   # (its DNS file: `up` writes it again)
fetch) # (a display's own download through its own exit, never this PC's address: Nexon's installer, one per display; owner,
       #  2026-12-03: "a full wall between the two that nothing is sharing any folders or data or access". Two downloads of
       #  NexonLauncherSetup.exe that morning were the same size and differed in their bytes: one kept for every display
       #  could carry one download's own bytes into each)
       url=${3:-}; out=${4:-}
       case "$url" in https://*) ;; *) echo "usage: sudo $0 fetch N https://... FILE" >&2; exit 2 ;; esac
       [ -n "$out" ] || { echo "usage: sudo $0 fetch N https://... FILE" >&2; exit 2; }
       tunnel_up || { echo "$NS: the tunnel isn't up: sudo $0 connect $N first" >&2; exit 1; }
       # (as the user, not root: the file is theirs, and the kill switch lets only their programs out, through the tunnel)
       ip netns exec "$NS" setpriv --reuid "$USERID" --regid "$USERID" --init-groups \
           env -i HOME=/tmp PATH=/usr/bin:/bin curl -sS --fail -L --max-time 900 --retry 2 -A 'Mozilla/5.0' -o "$out" "$url" ;;
forget) "$0" down "$N"
        rm -f "$HIST"
        echo "$NS: down, its exit-history emptied: its next connect takes an exit no display had" ;;
take) OLD=${3:-}
      case "$OLD" in [1-9]|[1-9][0-9]) ;; *) echo "usage: sudo $0 take N OLD" >&2; exit 2 ;; esac
      [ "$OLD" != "$N" ] || { echo "usage: sudo $0 take N OLD (two different displays)" >&2; exit 2; }
      FROM=/root/mystvpn-mm$OLD
      [ -s "$FROM/mystvpn/$TOKEN" ] || { echo "mm$OLD has no Mysterium sign-in to move" >&2; exit 1; }
      [ ! -s "$CONF/mystvpn/$TOKEN" ] || { echo "$NS is signed in already: nothing moved" >&2; exit 1; }
      "$0" down "$OLD" keep   # (its tunnel off first: one sign-in in two tunnels at once breaks both)
      mkdir -p "$CONF" && chmod 700 "$CONF"
      [ ! -d "$CONF/mystvpn" ] || mv "$CONF/mystvpn" "$CONF/mystvpn.old-$(date +%F-%H%M%S)"   # (a signed-out one's leftovers)
      # (each display keeps its own saved connection, session.json: its account's exit IP, for resume. Only the sign-in
      #  moves; before 2026-12-14 the old display's connection came along and the new one resumed onto it)
      [ ! -s "$FROM/mystvpn/session.json" ] || mv "$FROM/mystvpn/session.json" "$FROM/session.json"
      mv "$FROM/mystvpn" "$CONF/"
      [ ! -s "$CONF/session.json" ] || mv "$CONF/session.json" "$CONF/mystvpn/session.json"
      echo "mm$OLD's Mysterium sign-in moved to $NS (mm$OLD's exit-history left behind: the new account keeps none of its IPs)" ;;
*) echo "usage: sudo $0 up|auth|connect|status|check|allowed|signed_in|history|down|forget|fetch|take <display 5-9> ..." >&2; exit 2 ;;
esac
