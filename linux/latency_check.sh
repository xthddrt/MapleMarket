#!/bin/bash
# Network latency of this PC, read-only (owner, 2026-11-29: "see if they have optimized their settings for minimum
# latency ... update the setup-guide-linux to make sure we are doing this for all new setups"; linux/NEW_PC_SETUP.md
# step 1, "Network"). Prints: wired or Wi-Fi, the Wi-Fi card's driver and power saving, the power profile, the router
# at one ping a second (the pace where a dozing Wi-Fi card shows), a neutral AWS server in Oregon (the game's region)
# without a VPN, and the same through each display's VPN tunnel (mm<N>). Changes nothing.
#
# Not the game's own servers from this PC's real address: that would pair it with the accounts' VPN exits at the game
# (Mini-4 and Mini-5, 2026-11-29). linux/vpn_netns.sh times the game itself, from inside each tunnel only.
#
#   linux/latency_check.sh
NEUTRAL=dynamodb.us-west-2.amazonaws.com   # (AWS us-west-2, Oregon, beside the game's servers: the same 35-45 ms here)
W=$(nmcli -t -f DEVICE,TYPE dev 2>/dev/null | awk -F: '$2=="wifi"{print $1; exit}')
E=$(nmcli -t -f DEVICE,TYPE,STATE dev 2>/dev/null | awk -F: '$2=="ethernet"{print $1": "$3; exit}')
DEF=$(ip -4 route show default table main | awk '{print $5; exit}')
echo "wired: ${E:-none}   wifi: ${W:-none}   default route: ${DEF:-?}"
if [ -n "$W" ]; then
    echo "wifi driver: $(nmcli -t -f GENERAL.DRIVER dev show "$W" | cut -d: -f2)"
    if command -v iw >/dev/null; then
        echo "wifi power saving (live): $(iw dev "$W" get power_save 2>&1 | sed 's/Power save: //')   (want: off)"
        iw dev "$W" link 2>/dev/null | awk '/signal/{s=$2" "$3} /freq/{f=$2" MHz"} END{if (s) print "wifi signal: " s ", " f "   (-67 dBm or better is good)"}'
    else
        echo "wifi power saving (live): unknown, iw not installed (sudo apt install iw)"
    fi
    echo "NetworkManager wifi.powersave: $(grep -rh 'wifi.powersave' /etc/NetworkManager/conf.d/ 2>/dev/null | tr '\n' ' ')  (the file read last wins; want 2 = off)"
    for m in rtw89_core rtw89_pci iwlwifi iwlmvm mt7921e mt7921_common; do
        [ -d "/sys/module/$m/parameters" ] || continue
        for f in /sys/module/$m/parameters/*; do echo "$m.${f##*/}=$(cat "$f")"; done
    done 2>/dev/null | grep -i -E "ps_mode|power|aspm|uapsd" | sed 's/^/driver: /'
fi
echo "power profile: $(powerprofilesctl get 2>/dev/null)   (want: performance)"
GW=$(ip -4 route show default table main | awk '{print $3; exit}')
ping -c 30 -i 1 "$GW" 2>/dev/null | awk -F'time=' '/time=/{split($2,a," "); t=a[1]+0; n++; s+=t; if (t>15) h++; if (t>m) m=t}
    END{if (n) printf "router, 1 ping/s x30: avg %.1f ms, max %.1f ms, over 15 ms: %d of %d   (want: avg under 5, none over 15)\n", s/n, m, h, n; else print "router: no answer"}'
TIME='import socket, statistics, sys, time
host = sys.argv[1]; ts = []
for _ in range(15):
    s = socket.socket(); s.settimeout(3); t = time.time()
    try:
        s.connect((host, 443)); ts.append((time.time() - t) * 1000)
    except OSError:
        pass
    finally:
        s.close()
    time.sleep(1)
print("min %.0f, median %.0f, max %.0f ms (%d of 15)" % (min(ts), statistics.median(ts), max(ts), len(ts)) if ts else "no answer")'
echo "AWS Oregon, no VPN: $(python3 -I -c "$TIME" "$NEUTRAL")"
for ns in $(ip netns list 2>/dev/null | awk '{print $1}' | grep -x 'mm[0-9]*'); do
    echo "AWS Oregon via $ns: $(sudo -n ip netns exec "$ns" setpriv --reuid "$(id -u)" --regid "$(id -g)" --clear-groups \
        python3 -I -c "$TIME" "$NEUTRAL" 2>/dev/null || echo "not measured (sudo -n)")"
done
