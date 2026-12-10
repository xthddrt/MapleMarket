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
