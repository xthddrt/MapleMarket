"""This PC's own internet line only for a buyer/seller display (owner, 2026-12-03: "now i do want to make sure only buyer
seller accounts use local ip address. and im ok with them sharing that as well"; "vpn shared is fine i dont care about that").

A display's game, launcher and sign-in Chrome (linux/sandbox.sh) and its installer download (linux/new_display.sh) use this PC's
own line only when its config.local.json says "vpn_netns": false AND it is a buyer/seller: money_account set, not scrape_only
(the test orders.py and traders.py use). Every other display goes through its own VPN (mmN), a scraper whose config says
"vpn_netns": false included: never this PC's address. Buyer/seller displays may share this PC's address with each other.

    python3 home_line.py CONFIG    prints "home" or "vpn"; a "vpn_netns": false that isn't followed is said on stderr
"""
import json
import sys


def is_trader(cfg):
    """A buyer/seller display: money_account set, not scrape_only."""
    return bool(cfg.get("money_account")) and not cfg.get("scrape_only")


def uses_home_line(cfg):
    """True only for a buyer/seller display whose config says "vpn_netns": false; everything else is its VPN."""
    return cfg.get("vpn_netns", True) is False and is_trader(cfg)


def refused(cfg):
    """Why a config's "vpn_netns": false isn't followed (the display isn't a buyer/seller), or ""."""
    if cfg.get("vpn_netns", True) is False and not is_trader(cfg):
        return ('"vpn_netns": false is only for a buyer/seller display (money_account set, not scrape_only): '
                "this one goes through its own VPN")
    return ""


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        c = json.load(f)
    if refused(c):
        print(f"home_line.py: {refused(c)}", file=sys.stderr)
    print("home" if uses_home_line(c) else "vpn")
