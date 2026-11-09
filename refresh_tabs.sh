#!/usr/bin/env bash
# Linux/macOS version of refresh_tabs.cmd: refresh the Fair price tab on the newest data and publish it to the website
# (about 2-3 minutes). Needs the research packages in .venv-research (one time, Python 3.12 or older:
#   python3.12 -m venv .venv-research
#   .venv-research/bin/python -m pip install --only-binary=:all: -r research/requirements.txt )
# and the server's SSH key (~/.ssh/maple-lightsail.pem, chmod 600). The full log: research/optimize/refresh_scalp.log
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv-research/bin/python ]; then
  echo ".venv-research is missing: see the top of this file."
  exit 1
fi
if .venv-research/bin/python research/optimize/refresh_scalp.py --fair --push; then
  echo "Done: the Fair price tab on maplestory-market.com shows the newest data."
else
  echo "The refresh FAILED: see research/optimize/refresh_scalp.log"
  exit 1
fi
