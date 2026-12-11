# Rules for Claude sessions in this repo

Every Claude session on every PC (HOME-1, HOME-2, WORK, the Minis) reads this file. Keep it short; the detail lives in
README.md and the docs it links.

## Tests: only what the change touches

Owner, 2026-12-10: "can you stop running full test suite per every update. only run what is relevant. add that to the
rules so other sessions and claude will do that too".

- After a change, run only the offline tests relevant to it: the test you wrote or changed for it, the tests named
  after the changed module (`tests/test_<module>*.py`), and the tests that import or call what changed
  (`grep -l "<module>\b\|<function>" tests/test_*.py`). Run them one by one with `.venv/bin/python tests/test_<name>.py`
  (`DISPLAY` and `WAYLAND_DISPLAY` unset); each ends with `FAILURES: 0` or `OK`.
- Don't run the whole suite (`tests/run_offline.sh`) for an update. Run it only when the owner asks for it.
- Never run `tests/*_live.py` while that display's runner is up (one killed the live game on 2026-11-23), and never run
  tests from a runner's own checkout (`~/MapleMarket-<N>`).

## Analysis: the data libraries are in .venv

Owner, 2026-12-10: "i want the project to buy default have matplotlib python pandas, numpy and the key 2 3 statistics
data science libraries".

- For statistics, backtests and charts use the project's own `.venv/bin/python`: numpy, pandas, scipy, statsmodels,
  scikit-learn and matplotlib (`matplotlib.use("Agg")`: no display) are pinned in `requirements-linux.txt`. Don't make
  a separate venv for them.
- A Linux PC without them: install those five pinned lines with what's already there held fixed (the runners share the
  `.venv`): `.venv/bin/pip freeze > /tmp/held.txt && .venv/bin/pip install -c /tmp/held.txt pandas==3.1.2 scipy==1.18.1
  matplotlib==3.11.2 statsmodels==0.15.0 scikit-learn==1.10.0`.

## Displays: one account each, for good

Owner, 2026-12-10: "its for a new account so by the guideline for wayland sanboxes they should all be unique for all
accounts. or did you forget. if you did put it in the code so you can't forget".

- A new account always gets a new display built from nothing (`linux/new_display.sh N --machine NAME --account EMAIL`),
  never an idle display another account used. The sandbox refuses it anyway (`linux/sandbox_identity.py`
  other_accounts).
