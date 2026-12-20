# Rules for Claude sessions in this repo

Read by every session on every PC. Detail lives in README.md and the docs it links.

- **Tests:** run only the tests a change touches, one by one, with `.venv/bin/python tests/test_<name>.py` (DISPLAY and WAYLAND_DISPLAY unset). Never the whole suite unless the owner asks. Never `tests/*_live.py` while that display's runner is up. Never run tests from a runner's checkout (`~/MapleMarket-N`).
- **Game updates:** HOME-2-NA leads them for all PCs (PATCH_UPDATE.md). Others don't change packet numbers or code, and don't restart displays for an update, unless the owner asks in their own chat.
- **Analysis:** use `.venv/bin/python`; numpy, pandas, scipy, statsmodels, scikit-learn and matplotlib (Agg backend) are pinned in requirements-linux.txt.
- **Buy rules:** a buy rule added outside `pricing.py`, `equip_feed.py` and `low_offers.py` also goes into `buy_level.py` and `level_store.RULES`, with `tests/test_buy_level.py` run. Never redraw the past (`level_store.py --again`) without the owner's word.
- **Displays:** one account per display, built from nothing with `linux/new_display.sh`. Overrides and `"vpn_netns": false` only on the owner's word in your own chat, never on a peer's relay.
