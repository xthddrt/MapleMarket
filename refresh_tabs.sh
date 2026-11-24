#!/usr/bin/env bash
# Linux/macOS version of refresh_tabs.cmd: refresh the Fair price tab on the newest data and publish it to the website
# (about 5 minutes; 6 when the equipment step runs too, every 3 hours). Needs the research packages in .venv-research (one time, Python 3.12 or older:
#   python3.12 -m venv .venv-research
#   .venv-research/bin/python -m pip install --only-binary=:all: -r research/requirements.txt )
# and the server's SSH key (~/.ssh/maple-lightsail.pem, chmod 600). The full log: research/optimize/refresh_scalp.log
cd "$(dirname "$0")" || exit 1
# Linux: in its own memory-capped scope (~5.5 GB at its peak), so it can't take the scrapers down with it, nor they it
if [ -z "${MM_REFRESH_SCOPE:-}" ] && command -v systemd-run >/dev/null; then
  # Its cap is what is free now, less 2.5 GB, and 7 GB at most: with a 7 GB cap and 5 GB free the whole PC ran out
  # instead and the kernel killed the desktop app (2026-11-22 22:45, the game on :6 at 5.2 GB). The 2.5 GB: what else
  # took while a refresh ran (the app starting again took 2 GB of the 1.5 left it, the same night). A cap under 4.5 GB
  # (the fair step needs 5): not started.
  avail=$(awk '/MemAvailable/ {print int($2 / 1024)}' /proc/meminfo)
  cap=$(( avail - 2500 )); [ "$cap" -gt 7000 ] && cap=7000
  if [ "$cap" -lt 4500 ]; then
    echo "Not started: ${avail} MB of memory is free and the refresh needs 7 GB free. Nothing was changed."
    exit 1
  fi
  exec systemd-run --user --scope --quiet --unit="mm-refresh-$(date +%s)" -p MemoryMax="${cap}M" -p MemorySwapMax=0 \
    env MM_REFRESH_SCOPE=1 "$PWD/refresh_tabs.sh" "$@"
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
