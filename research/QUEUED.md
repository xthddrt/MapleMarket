# Queued work (owner requests not yet done)

## 1. DONE 2026-10-10 22:30 — ROI list for every item (research/optimize/roi_list.py -> roi_items.csv)
Requested 2026-10-10 evening. Waited for the fix workflow (selling model with per-sale share by cheaper-offer
count, cheapest ask fills first, fair fitted before each window, separate window runs, horizon_end).

Steps, in order:
1. **Unsold stock valuation:** value stock held at the end of a window at **0.97 x fair** (fair less the 3% fee)
   instead of 0.97 x fair x 10^(-sigma).
2. **ROI only — no cash-flow measure** (owner, 2026-10-10: cash flow is handled by rotation: the account that runs
   out of mesos takes all items from the other two, opens the shop and earns mesos that way; the old shop
   account, now holding mesos, goes scraping and buying). Per item, with our Scalp pricing (buy fair*10^(-b sigma),
   sell fair*10^(+b/2 sigma), b per kind 0.5 / 0.5 / 0.75, cap 20,000 per item):
   realized = sold within the window (0.97 x sale price - cost);
   unrealized = held at the end, valued at 0.97 x fair - cost (gains AND losses count);
   ROI = (realized + unrealized) / mesos spent on the item, and realized ROI on its own.
   No starting-cash constraint: every deal the strategy wants is taken.
3. **One list of all items** ranked by ROI (with realized/unrealized split, mesos spent, units bought/sold),
   for the **last 12 h and the 12 h before it**, each window run on its own.
4. Then: Scalp tab + Backtest tab rerun with the fixes and the new valuation.

## 2. Proposed, awaiting owner: test the sale-surprise clip c in fair_v3 (1.25 / 2 / 3 sigma / none)

## Still pending owner go-ahead (do not do without asking)
- Server setup for the hourly Scalp refresh (deploy/setup_scalp_server.py: venv with numpy/pandas/scipy, 2 GB
  swap, systemd timer), deploying the Backtest/Scalp pages, committing/pushing to the shared repo.
