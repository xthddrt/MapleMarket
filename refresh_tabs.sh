#!/usr/bin/env bash
# Linux/macOS version of refresh_tabs.cmd: refresh the Fair price tab on the newest data and publish it to the website
# (about 5 minutes; 6 when the equipment step runs too, every 3 hours). Needs the research packages in .venv-research (one time, Python 3.12 or older:
#   python3.12 -m venv .venv-research
#   .venv-research/bin/python -m pip install --only-binary=:all: -r research/requirements.txt )
# and the server's SSH key (~/.ssh/maple-lightsail.pem, chmod 600). The full log: research/optimize/refresh_scalp.log
cd "$(dirname "$0")" || exit 1
# Linux: in its own memory-capped scope, so it can't take the scrapers down with it, nor they it. It runs beside a scraper
# (owner, 2026-11-24: "make it so the scraper continues to run. and you still get the refresh done"): since the frozen stores of
# 2026-11-24 a refresh is about 1 GB a step (quotes 1.07, Fair export 1.07, equipment 0.9), so its RAM is capped at what is free
# now less 600 MB (7 GB at most) and it may swap ITS OWN pages past that: a cgroup's limit reclaims from that cgroup only, never
# the game's. That is for a PC's first lean refresh, which builds the stores whole (the quotes took 3.1 GB). At low CPU and I/O
# priority. History: a 7 GB cap with 5 GB free ran the whole PC out and the kernel killed the desktop app (2026-11-22 22:45),
# because the cap was over what was free; this cap never is. Not started under 1 GB of RAM or 1.5 GB of free swap to spare.
if [ -z "${MM_REFRESH_SCOPE:-}" ] && command -v systemd-run >/dev/null; then
  avail=$(awk '/MemAvailable/ {print int($2 / 1024)}' /proc/meminfo)
  swapfree=$(awk '/SwapFree/ {print int($2 / 1024)}' /proc/meminfo)
  cap=$(( avail - 600 )); [ "$cap" -gt 7000 ] && cap=7000
  swap=$(( swapfree - 1500 )); [ "$swap" -gt 6000 ] && swap=6000
  if [ "$cap" -lt 1000 ] || [ "$swap" -lt 0 ]; then
    echo "Not started: ${avail} MB of memory and ${swapfree} MB of swap are free; the refresh needs 1.6 GB and 1.5 GB. Nothing was changed."
    exit 1
  fi
  exec systemd-run --user --scope --quiet --unit="mm-refresh-$(date +%s)" -p MemoryMax="${cap}M" -p MemorySwapMax="${swap}M" \
    nice -n 15 ionice -c 2 -n 7 env MM_REFRESH_SCOPE=1 "$PWD/refresh_tabs.sh" "$@"
fi
if [ ! -x .venv-research/bin/python ]; then
  echo ".venv-research is missing: see the top of this file."
  exit 1
fi
# (--equip-every 180: the equipment step, about 1 of the refresh's minutes, runs when its last run is over 3 h old; between
#  runs the equipment copies read since wait for it and the Equipment deviation tab stays as it was. 0: every time)
if .venv-research/bin/python research/optimize/refresh_scalp.py --fair --push --equip-every "${MM_EQUIP_EVERY:-180}"; then
  echo "Done: the Fair price tab on maplestory-market.com shows the newest data."
else
  echo "The refresh FAILED: see research/optimize/refresh_scalp.log"
  exit 1
fi
