"""Put the central server's code on the Lightsail instance and (re)start it, over SSH.

    python deploy/push_server.py --setup --host 1.2.3.4    first time: also installs Python + Caddy (HTTPS),
                                                          the service, and makes the upload token and the
                                                          review page password
    python deploy/push_server.py --host 1.2.3.4            later: new code, restart
    python deploy/push_server.py --setup --host 1.2.3.4 --domain market.example.com    a real domain name
                                                          (keeps the token and password already made)

The token and password are kept in ~/.maple-market-secrets.json (not in git); the token also goes into
this PC's config.local.json so sync_client.py can upload.
"""
import argparse
import json
import os
import secrets
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY = os.path.expanduser(os.path.join("~", ".ssh", "maple-lightsail.pem"))
SECRETS = os.path.expanduser(os.path.join("~", ".maple-market-secrets.json"))
FILES = ["central_server.py", "own_sales.py", "channel_age.py", "review_server.py", "sales.py", "schema.py", "fair_item.py",
         "trade_items.py",   # (central_server.item_group: the kinds a buyer/seller account holds back, 2026-12-01)
         "buyers.py", "equip_feed.py", "fair_formula.py", "equip_excluded.json", "review/buyers.html",   # (the Buyers tab)
         "pricing.py",   # (THE PRICES: the buy rule and the list price, asked by central_server._judge_order; 2026-12-14)
         "buy_level.py", "level_store.py",   # (our buy level on the Fair and Variants tabs, and the feed's step 2: 2026-12-15)
         "low_offers.py", "low_history.py",   # (the lowest other offers: imported by central_server.py, 2026-12-09)
         "market_rows.py",   # (/api/rows: any window's rows, streamed; imported by central_server.py, 2026-12-09)
         "review/review.html", "review/market.html",
         "review/backtest.html", "review/scalp.html", "review/chart.js", "review/fair.html", "review/colfilter.js",
         "review/spots.html", "review/deviation.html", "review/equip_deviation.html", "review/pcs.html", "review/variants.html", "variants.py",
        "whispers.py", "review/whispers.html",   # (the Whispers tab, 2026-12-22)
         "gear.py", "review/gear.html",   # (the Gear tab, 2026-12-25)
         "never_sold.py",   # (what was offered but never sold, on the Fair and Variants tabs: 2026-12-23)
         "review/tabsrefresh.js"]   # (the Deviation and Equipment tabs' Refresh button)
# The Backtest and Scalp tabs' data isn't code: research/optimize/refresh_scalp.py runs research/optimize/export_scalp.py
# and research/backtest/export_web.py, which write central/scalp_web and central/backtest_web, and
# deploy/push_backtest.py copies them to DATA/scalp_web and DATA/backtest_web (no restart needed).
APP, DATA = "/srv/market/app", "/srv/market/data"

SETUP = r"""
set -e
sudo apt-get update -q
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q python3 caddy sqlite3
id market >/dev/null 2>&1 || sudo useradd --system --home /srv/market --shell /usr/sbin/nologin market
sudo mkdir -p {app}/review {data}
sudo chown -R market:market /srv/market
sudo tee /srv/market/env >/dev/null <<EOF
MARKET_ROOT={data}
INGEST_TOKEN={token}
REVIEW_PASSWORD={password}
EOF
sudo chmod 600 /srv/market/env && sudo chown market:market /srv/market/env
sudo tee /etc/systemd/system/market.service >/dev/null <<EOF
[Unit]
Description=Maple market central server
After=network.target
[Service]
User=market
EnvironmentFile=/srv/market/env
WorkingDirectory={app}
ExecStart=/usr/bin/python3 {app}/central_server.py --port 8765
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target
EOF
sudo tee /etc/caddy/Caddyfile >/dev/null <<EOF
{host} {{
    request_body {{
        max_size 200MB
    }}
    encode zstd gzip
    reverse_proxy 127.0.0.1:8765
}}
{www}
EOF
sudo systemctl daemon-reload
sudo systemctl enable market
sudo systemctl restart caddy
"""


def ssh(host, cmd):
    subprocess.run(["ssh", "-i", KEY, "-o", "StrictHostKeyChecking=accept-new", f"ubuntu@{host}", cmd], check=True)


def scp(host, local, remote):
    subprocess.run(["scp", "-i", KEY, "-o", "StrictHostKeyChecking=accept-new", local, f"ubuntu@{host}:{remote}"], check=True)


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", required=True, help="the server's static IP")
    ap.add_argument("--setup", action="store_true")
    ap.add_argument("--domain", help="the server's name, e.g. market.example.com (an A record pointing to --host); "
                                     "default: <ip>.sslip.io")
    args = ap.parse_args(argv)
    domain = args.domain or args.host.replace(".", "-") + ".sslip.io"
    if args.setup:
        sec = json.load(open(SECRETS)) if os.path.exists(SECRETS) else {}
        sec.setdefault("token", secrets.token_urlsafe(32))
        sec.setdefault("password", secrets.token_urlsafe(12))
        sec["server"] = f"https://{domain}"
        with open(SECRETS, "w") as f:
            json.dump(sec, f, indent=1)
        os.chmod(SECRETS, 0o600)   # (Linux, macOS: the upload token and password readable by this user only)
        # A bare domain (example.com) also answers on www.example.com, redirected to the bare name.
        www = f"www.{domain} {{\n    redir https://{domain}{{uri}} permanent\n}}" if domain.count(".") == 1 else ""
        script = SETUP.format(app=APP, data=DATA, token=sec["token"], password=sec["password"], host=domain, www=www)
        with tempfile.NamedTemporaryFile("w", suffix=".sh", delete=False, newline="\n") as f:
            f.write(script)
        scp(args.host, f.name, "/tmp/market_setup.sh")
        os.remove(f.name)
        ssh(args.host, "bash /tmp/market_setup.sh && rm /tmp/market_setup.sh")
    for rel in FILES:
        scp(args.host, os.path.join(ROOT, rel), f"/tmp/{os.path.basename(rel)}")
        ssh(args.host, f"sudo install -o market -g market -m 644 /tmp/{os.path.basename(rel)} {APP}/{rel} && rm /tmp/{os.path.basename(rel)}")
    ssh(args.host, "sudo systemctl restart market && sleep 2 && systemctl is-active market")
    shown = args.domain or (json.load(open(SECRETS)).get("server") if os.path.exists(SECRETS) else None) or f"https://{domain}"
    print(f"deployed: {shown if shown.startswith('https://') else 'https://' + shown}")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
