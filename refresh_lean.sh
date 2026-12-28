#!/usr/bin/env bash
# Don't run it now (README.md, "The website's tabs"): the server refreshes its tabs itself, and step 3 stops halfway without a
# deviation_web (only refresh.py --tabs makes it): the website's fair_web and equip_deviation_web replaced, the server's
# refresh timer left off.
# The Fair price tab, the buyers' equipment table and the PCs' pricing feed refreshed from this PC with the lean refresh
# (research/lean/refresh.py: only the rows since the last run are worked out) and put on the website:
#   1. the server's new rows fetched (deploy/fetch_central.py --delta)
#   2. the refresh, from what central/lean keeps, into central/lean_out
#   3. published (deploy/setup_refresh_server.py --publish: only what changed is sent, then state.db, the kept
#      state of the model before 2026-12-06)
# Each step's time is printed. Needs .venv-research and the server's SSH key, as refresh_tabs.sh.
# Arguments go to refresh.py: ./refresh_lean.sh --whole builds from the first sale again, on the owner's word only (minutes
# here, hours on the server); with no sales_fair.db in central/lean it does so without it.
cd "$(dirname "$0")" || exit 1
PY=.venv-research/bin/python
step() { local t=$SECONDS; echo "== $1"; shift; "$@" || { echo "FAILED: $*"; exit 1; }; echo "   ($((SECONDS - t)) s)"; }
t0=$SECONDS
step "fetch the server's new rows" $PY deploy/fetch_central.py --delta
step "refresh" systemd-run --user --scope --quiet -p MemoryMax=1500M $PY research/lean/refresh.py --db central/central.db --state central/lean --out central/lean_out --feed "$@"
step "publish" python3 deploy/setup_refresh_server.py --publish central/lean central/lean_out
echo "Done in $((SECONDS - t0)) s: the three tabs on maplestory-market.com show the newest data."
