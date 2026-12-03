#!/usr/bin/env bash
# The website's Fair price, Deviation and Equipment deviation tabs and the PCs' pricing feed (a fresh one lets their buy
# checks run) refreshed from this PC with the lean refresh
# (research/lean/refresh.py: only the rows since the last run are worked out) and put on the website:
#   1. the server's new rows fetched (deploy/fetch_central.py --delta)
#   2. the refresh, from what central/lean keeps, into central/lean_out
#   3. published (deploy/setup_refresh_server.py --publish: only what changed is sent, and the kept state, so the
#      server's own 6-hourly runs go on from it)
# Each step's time is printed. Needs .venv-research (numpy) and the server's SSH key, as refresh_tabs.sh.
# Arguments go to refresh.py: ./refresh_lean.sh --whole is the build from the start the owner approved (minutes here,
# hours on the server; nothing builds from the start on its own), --drop-late leaves the late rows out for good.
cd "$(dirname "$0")" || exit 1
PY=.venv-research/bin/python
step() { local t=$SECONDS; echo "== $1"; shift; "$@" || { echo "FAILED: $*"; exit 1; }; echo "   ($((SECONDS - t)) s)"; }
t0=$SECONDS
step "fetch the server's new rows" $PY deploy/fetch_central.py --delta
step "refresh" systemd-run --user --scope --quiet -p MemoryMax=1500M $PY research/lean/refresh.py --db central/central.db --state central/lean --out central/lean_out --feed "$@"
step "publish" python3 deploy/setup_refresh_server.py --publish central/lean central/lean_out
echo "Done in $((SECONDS - t0)) s: the three tabs on maplestory-market.com show the newest data."
