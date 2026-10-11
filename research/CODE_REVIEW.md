# Maple Market code review: research stack, website routes and deploy

Scope: everything written this session (research/deepdive reusable parts, research/fairprice, research/backtest,
research/optimize, the new review_server routes, review/backtest.html, review/scalp.html, deploy/push_backtest.py,
deploy/push_server.py). Every finding below was reproduced by a second, independent check; the numbers are from the
verifier's own runs where they differ from the first report. "In flux" means another agent is editing that file right
now (export_scalp.py, refresh_scalp.py, setup_scalp_server.py, the path-independence work on data.py / quote_book.py),
so re-read the file before applying the fix.

## The three things to know first

1. **The Scalp tab's profit is mostly an artefact of the fill model.** The 0.35 "fill share" is the probability that a
   listing sold *something* during an interval, but the engine applies it to *every* qualifying sale. Measured per-sale
   capture is 0.19 for the cheapest listing and 0.03-0.08 where our ask actually sits (above the cheapest offer in
   97-99% of epochs). To a first order, fill P&L drops from 4.18M to about 1.0M (b=0.5) and from 4.01M to about 0.77M
   (b=0.75). This applies directly to the new Scalp config being switched in now (A_any x 0.35, ask_cap=False).
2. **The "store top 18/25/40" numbers and the per-window J are not out of sample.** The item list is ranked and scored on
   the same 24 h (20-52% optimistic), and the two 12 h windows share one continuous run, so J_recent is -728k in the
   export vs +588k when the window is run on its own (88 items change sign).
3. **Data hygiene.** A hardcoded double-count id list now deletes two real sales and keeps the real duplicate; no cache
   records which snapshot it came from; research/ is not gitignored (1.46 GB, a 126 MB file, seller names in two files),
   so one `git add research/` would push seller names to GitHub.

---

## 1. Bugs that change results

### 1.1 [critical] The 0.35 fill share is a per-interval probability applied per sale (Scalp numbers 2x-13x too optimistic) - in flux
IDs: MET-1, MET-2, OPT-2, MET-11. Files: research/optimize/export_scalp.py:64 (FILL_MAIN), DEFS['selling'] 73-78,
research/backtest/engine.py:771-774, research/optimize/fill_check.py, fill_models.py:4-5, half_b.py:13.

- The quoted "48% for the cheapest listings, 19-38% otherwise" equals P(listing sold anything in the interval) from
  fill_check_intervals.pkl (0.487 for k_cheaper==0, n=2,289). Those intervals average 5.4-7.1 qualifying sales each.
- The engine credits `u = min(lot.remaining, fill_scale * sale_units)` for every qualifying sale, so a 1-unit lot is
  fully sold after 3 qualifying sales at 0.35.
- Per-qualifying-sale capture fitted by MLE on single-unit listings (P(sold) = 1-(1-p)^n): by cheaper live offers
  0: 0.188; 1-2: 0.138; 3-4: 0.114; 5-9: 0.082; 10-19: 0.058; 20+: 0.026.
- Applying the engine's own rule to the same real intervals at s=0.35 over-predicts sold units 1.8x (cheapest) to
  4.3x (10+ cheaper), 3.8x overall; even s=0.25 over-predicts 1.5-3.9x.
- Without the ask cap the ask sits above the lowest other offer in 97.2% (b=0.5) / 98.7% (b=0.75) of epochs, median
  ask/lowest 1.23 / 1.39. Only 7.3% / 4.4% of fill P&L comes from epochs where we are cheapest; 40.5% / 58.6% from
  epochs with 10+ cheaper offers.
- Effect: rescaling each credited fill to p(k) gives fill P&L 4.18M -> ~1.0M (b=0.5), 4.01M -> ~0.77M (b=0.75). Every
  J, pass decision and store figure on the Scalp tab rests on 0.35.
- The calibration cannot be reproduced from the repo: the pickle has a `k_cheaper` column that no committed script
  computes (fill_check.py:23 is an orphan comment), and fill_check.py prints only sold/u_ge.

Fix: at each listing epoch count k = cheaper live offers (the book is already built at engine.py:713-730, exclude our
own lifted lineages), store it on the epoch, and use `fill_scale = p(k)` from a table fitted as above (per kind if the
data allow) instead of a constant. Commit the k_cheaper computation and the per-sale MLE table to fill_check.py, write
the snapshot T_END into its pickle and assert it on load. Reword the page: "probability the listing sold within an
interval", not "share of buyers". Alternative short-term: keep ask_cap on (lowest offer - 1), where 0.19 was measured.
Effort: M.

### 1.2 [major] Store top 18/25/40 is chosen with hindsight - in flux
IDs: OPT-1, MET-3, MET-6. Files: research/optimize/export_scalp.py:267-286, review/scalp.html:147, half_b.py:44-45,
half_b_low.py:44-45, fill_models.py:42-43, store18_peritem.py:213/228.

The pass rule and the ranking use J over [T-1, T], then store_fcfs runs on the same candidates. Separate per-window
runs, recent window store J: list ranked on recent itself (hindsight) 685k / 726k / 659k vs list ranked on prev only
546k / 423k / 314k, i.e. 20% / 42% / 52% optimistic (larger in the continuous run: 561k vs 306k at top 18, and top 40
turns negative). The half_b row labelled "chosen on prev ... no peeking" still uses a top-25 ranked on the window it
scores (726k vs 423k at top 25). store18_peritem picks best_k by max over the full window.

Fix: rank and pass on [T-1, T-0.5) only, run store_fcfs on candidates bought in [T-0.5, T] (from a separate run, see
1.3) and publish that as the store result; if the 24 h figure stays, label it "hindsight: list chosen on the same data".
In half_b / half_b_low / fill_models pass `rank_items(<other window's candidates>)` to store_fcfs. In store18_peritem
pick best_k inside the h1/h2 loop. Effort: S.

### 1.3 [major] The previous and recent windows share one continuous FIFO run, so J_recent and "J > 0 in both" are distorted - in flux
IDs: MET-4. File: research/optimize/export_scalp.py:159, 196, 103-110, 267.

One run buys over [T-1, T] and J is split by buy time; unsold prev lots take queued sales first (FIFO). Continuous split:
J_prev 1,974,598 / J_recent -728,404. Separate runs: 1,977,254 / 587,988. 137 items differ by more than 1k, 88 change
sign, and the pass set goes from 55 to 92 items. Up to 294 units of one key held at once (no cap).

Fix: run each window as its own engine run (buy_start/buy_end per window, fills to T), as half_b.py already does, and
compute J_prev / J_recent / pass from those; keep the continuous run only for the chart. Effort: S.

### 1.4 [major] "Market edge" is a greedy lower bound, not "the most a perfect trader could have made"
IDs: WEB-1. Files: research/backtest/export_web.py:64-89 (round_trips), EDGE_DEF line 54, export_scalp.py DEFS['market']
line 91 (reused via item_series).

The greedy never re-assigns a cheap unit to a later, bigger premium. Toy case: greedy 1.85 vs optimum 94. On the
exported Backtest data: greedy 34.69M vs optimal 39.56M (+14%, confirmed against scipy linprog on 40 items, 0
mismatches); 257 items more than 1% low; worst cases 543k vs 865k (Earring LUK Scroll: Intermediate), 92.5k vs 238k
(White Choco Bunny, capture 2.6x too high). Capture = realized / edge is overstated by the same factor on both tabs.

Fix: heap matching with takeover entries (optimal). Entries `[cost, units, buy_idx, sell_idx, buy_price]`; push a real
below-fair unit as `[p, n, i, -1, p]`. For a sale above fair with `net = p*(1-fee)`: while units are left and
`net - top.cost > 0`, take `m = min(left, top.units)`, add `m*(net - top.cost)` to the edge; if `top.sell_idx < 0`
credit the buy, otherwise move m units of the earlier sale j to this sale (adjust matched/earned of j and i); then push
`[net, m, buy_idx, i, buy_price]`. Or, cheaply, keep the greedy and change both definitions to "greedy lower bound".
Effort: M (S for the relabel).

### 1.5 [major] Fills go to our lots in buy order, not cheapest ask first
IDs: ENG-4. File: research/backtest/engine.py:754-784.

A buyer takes the cheapest offer, but `qual` is filled in FIFO order at each lot's own ask. 876 of 6,449 filled sales
span different asks. Scalp b=0.5 x0.35: realized 4,175,539 vs 4,058,152 with price priority (J -360k vs -597k); b=0.75:
J 2,564,880 vs 2,432,230; store18 BASE J 1,577,201 vs 1,550,087. About 1.5-3% realized, 130k-240k J.

Fix: `qual.sort(key=lambda z: z[1]['ask'])` before the give loop (stable, keeps FIFO among equal asks); add an
invariant that no fill has a higher ask than another qualifying lot with units left. Effort: S.

### 1.6 [major] fair_v3's constants are fitted on data up to T-0.5 but drive decisions from T-1.0 (look-ahead) - in flux
IDs: ENG-1, FP-4, PIPE-6, MET-7. Files: research/backtest/engine.py:350 (fair_model calls from_db() with no t_fit),
research/fairprice/fair_v3.py:115 (default T_CUTOFF = T_END-0.5), export_scalp.py:159/174, half_b.py:14,
half_b_low.py:14, fill_models.py:16.

k is calibrated on [T-1.5, T-0.5) and s0/p0 on all sales before T-0.5, which covers the whole "previous 12 h" window.
Causal fit at T-1.0: k 0.983 vs 0.958; s0 sd Cash/NX 0.097 vs 0.133, Use 0.125 vs 0.167; median sigma changes 9.8%
(max 27.6%), fair up to 0.109 log10. Prev-window J: 1,334,352 leaky vs 1,303,763 causal (b=0.5), 1,981,121 vs 1,943,306
(b=0.75), about 2%; 103-118 lineages are bought under only one of the two fits. Does not flip the pass rule today, but
breaks the "only data known strictly before t" rule. run.py check_fair cannot catch it (copy.copy keeps the fitted
constants).

Fix: `engine.fair_model(name, t_fit=None)` -> `FairModel.from_db(t_fit=t_fit or T_CUTOFF)`, cached per (name, t_fit);
export_scalp / half_b / fill_models fit with `t_fit = window start`; store `t_cutoff` in fit_info and assert
`fit_info['t_cutoff'] <= cfg['buy_start'] + EPS` in engine.run; make check_fair refit the truncated copy. Effort: S.

### 1.7 [major] Hardcoded double-count sale ids are stale: the real duplicate stays, two genuine sales are deleted
IDs: ENG-2, PIPE-1. Files: research/backtest/engine.py:59 (DROP_SALES), research/fairprice/harness/data.py:67
(DOUBLE_COUNT), research/deepdive/sales_evidence/build_evidence.py:76, cleanroom.py:35.

Sale ids are renumbered between snapshots (scan and listing ids are not). In research_s1.db, 46676/46677 were the
duplicated Bronze Ore x10 @309 / Topaz Ore x2 @349 (scan 12621, listings 150787/150790). In the current research.db they
are a Battle Shield @15,999 and a Brown Doroness Robe @7,999 (first-sight sales at 16:19), and the real duplicates are
26087/26088 (same prev_listing_id 66533/66536 as 23438/23439). The phantom sale feeds fair_v3, the fill tape (3 fills /
4.2 units in Scalp b=0.5) and the market numbers. Small P&L, but a direct data-accuracy breach that changes with every
snapshot.

Fix: drop by content: among sold/partial sales sort by (seen_at, id) and drop each one whose non-null prev_listing_id
already appeared (today exactly 26087/26088); assert the dropped row matches its original on item_id, quantity and
unit_price, and assert the expected drop count so a change fails loudly. Apply in engine._prepare, data._build and
build_evidence.py. Effort: S.

### 1.8 [major] The stored fair_v3-vs-baseline comparison pairs runs from different windows and has the wrong sign - in flux
IDs: FP-3. Files: research/fairprice/harness/evaluate.py:55 (OUT ignores MM_TAG/MM_WORK), 239-240, 304-308, 426-451.

outputs/fair_v3_s2/summary.csv says vs B1 n=10,507, mean diff +0.0030, CI [-0.0077, +0.0139] ("no better"). The
baseline pickles were rewritten 82 s later for another window. On matched sales: n=16,971, mean diff -0.0011, CI
[-0.0019, -0.0003]: fair_v3 is significantly (if slightly, ~0.25%) better. comparison.md still mixes s1-era rows.

Fix: key OUT by snapshot (`mm_paths.work_dir(HERE,'harness')/outputs_<TAG>`), write T_START/T_END into the meta rows,
skip (and log) a baseline unless its sale_id set equals the query set, and have compare() refuse rows with different
T_END. Re-run the comparison. Effort: S.

### 1.9 [major] fair_v3 returns NaN for every regular-equipment key on the standard harness path (23% of test sales dropped)
IDs: FP-1. File: research/fairprice/fair_v3.py:163-167 (prepare / _key), 84 (item_events drops t_known_max).

`_key()` strips "|0" but `_kinfo` is indexed by bucketed keys when events come from harness load_events(), so
`predict('1472005|0', ...)` gives NaN (4.0135 on item events). 4,986 of 22,014 eligible test sales; fair_v3_s2 shows
"missing predictions: 4977" and no Equip row, and the fit itself changes (k 0.946 vs 0.958). work_v3/common.py (the path
FAIR_V3.md uses) is correct; `evaluate.py --module fair_v3.py` is not.

Fix: at the top of fit() and prepare(): `if events.keys.key.str.contains('|', regex=False).any(): events =
item_events(events)` (or raise). Make item_events pass `t_known_max=ev.t_known_max`. Effort: S.

### 1.10 [major] sales_evidence.csv is joined by sale id onto renumbered sales (sofs_tape variant uses other sales' bounds)
IDs: ENG-3, PIPE-3. File: research/backtest/engine.py:221 (merge on 'id'), 461-463; run.py:63, 493-494.

The CSV was built on the s1 snapshot; against the current DB 28,509 ids match but 19,670 are a different item, and 7,167
first-sight sales get a t_lo from an unrelated sale. The "tape_plus_sofs_le3h" variant is identical to the default
(276 buys, realized 519,555), so that row of the variants table is meaningless. refresh_scalp does not rebuild the file.

Fix: join on (listing_id, scan_id) (gives 37,589 matches, 0 mismatches) and assert item_id / price agree after the merge,
or rebuild the file per snapshot. Drop its seller column while there. Effort: S.

### 1.11 [major] Training windows are scored with the test window's sales (choose-on-prev is not out of sample)
IDs: OPT-3, MET-9. Files: research/optimize/half_b.py:56-66, store18_peritem.py:33/166-213, four_configs.py:34.

Prev-window runs stop buying at T-0.5 but fill and mark to T_END: of 2,686,584 realized on prev lots, 1,898,319 (71%)
comes from sales after T-0.5. The h1/h2 cross-check has the same overlap, and h1 lots get 12 h to sell vs 6 h for h2.
Side bug: half_b.py:56 says the choice uses store J, but line 65 sums unlimited J (b_of on line 61 is unused).

Fix: add an engine option (fill_end / mark_at) or post-filter `res['fills']` to `t_credit < split` and mark leftovers at
the split with fair known before it; use forward-only splits; make the half_b comment and code agree. Effort: M.

### 1.12 [minor] Smaller result-changing bugs
- **ENG-7** engine.py:710: with delay_min=0 the listing epoch runs at the scan instant, so the scanned shop's other
  offers are missing from the book (old ones expired at t, new ones bt == t). store18 BASE J 1,577,201 vs 1,575,067
  (0.14%); Scalp config unaffected. Fix: list at `t_buy + max(delay, 1 s)` or include bt == t readings at that epoch. S.
- **OPT-5** sell_curve.py:20-22, 34: sales dated at the midpoint but non-sales censored at the next look; 12 h sell
  probability 8-12 points too low (e.g. 39.0% vs 47.3%); relisted_then_sold counted as censored; kind mapping ignores
  max_stack. Diagnostic only. Fix: censor at the midpoint (or t_last), count relisted_then_sold as an event, use
  store18_peritem.stackable(), fit fair with t_fit = T_END-1.0. S.
- **ENG-10** engine.py:843: a lineage whose seller name was misread can be live in the as-of book and in the current scan
  (16 of 137,494 instants), double counting its units in depth/queue. Fix: drop from bidx any reading whose lineage is
  in the current scan's obs. S.
- **OPT-7** store18_peritem.py:125: store_fcfs breaks ties at equal t0 by realized end time and J (hindsight). Published
  K=18/25/40 unaffected (identical under 20 random tie orders); matters for large K (K=1000 range 161k-198k). Fix: sort by
  (t0, buy_seq). S.

---

## 2. Robustness and ops risks

### 2.1 [major] research/ caches are not gitignored: 1.46 GB, a 126 MB file, seller names
IDs: PIPE-7. File: .gitignore.

970 untracked files under research/; research/backtest/cache/prepared.pkl is 126 MB (over GitHub's 100 MB limit);
quote_events.csv.gz has `seller` and `who` columns and sales_evidence.csv has `seller`. CLAUDE.md asks for frequent
pushes, so a plain `git add research/` either fails the push or publishes seller names permanently.

Fix: add `research/**/cache/`, `research/**/cache_*/`, `research/**/*.pkl`, `research/**/*.pkl.*`,
`research/**/*.csv.gz`, `research/deepdive/sales_evidence/*.csv`, `research/optimize/refresh_scalp.log`,
`research/optimize/refresh_scalp.lock`, `research/**/outputs*/`; commit only .py/.md; list generated paths in README.
Effort: S.

### 2.2 [major] export_scalp publishes the new folder before its own J check fails - in flux
IDs: WEB-2, PIPE-5. File: research/optimize/export_scalp.py:215 (swap_in) before 220-221 (`if mismatch: raise`).

On a mismatch the new folder is already live (symlink switched on the server, folder renamed on the PC) while
refresh_scalp logs FAILED, contradicting its "left as it was" promise. Latent today (0 mismatches).

Fix: check `mismatch` (and any other validation, e.g. fair_check) inside the try right after _write, so the except
removes tmp and the old --out stays; call swap_in only after. Effort: S.

### 2.3 [major] No cache records which snapshot it came from (silent wrong windows and look-ahead)
IDs: ENG-5, FP-2, PIPE-2, FP-7, OPT-6. Files: research/backtest/engine.py:319 (prepared.pkl),
research/fairprice/harness/data.py:247 (events.pkl), evaluate.py:104 (queries.pkl), work_v3/common.py:30-34,
validate_v3.reference 171-176, research/optimize/fill_check.py:10, sell_curve.py:10.

Every cache loads whenever the file exists, while T_END is read live from the DB. Reproduced: MM_DB=research_prev.db
gives 884 sales and 7,898 quotes after T_END from load_events() and 7,927 readings after T_END from engine.load_data();
work_v3/cache has 13,090 of its 24,571 scored sales before the current T_CUTOFF (they would be in the fit). With MM_TAG=s1
5.2 h of the 12 h window has no data and the default run completes with 113 buys and no warning. refresh_scalp replaces
research.db before rebuilding caches, so any failed refresh leaves this state. A MM_LEAN cache shares the full cache's
path and makes evaluate/B0 raise KeyError. fill_check / sell_curve hardcode the repo quote_events.pkl. Everything
matches today; this is a hazard.

Fix: `mm_paths.fingerprint(db)` = (realpath, MAX(scanned_at), COUNT/MAX(id) of scans, MAX(id) of listings, COUNT of
sales, LEAN, keying); store it with every pickle (`(fp, payload)`, `prep['fingerprint']`, a sidecar for
quote_events.pkl); on load rebuild or raise on mismatch, and re-run the quote_events-vs-DB assertion. In evaluate.run
assert `Q.t.min() >= T_START - 1 s` and `|ev.t_known.max() - T_END| < 1 s`. Point fill_check / sell_curve at the shared
path + check. Effort: M.

### 2.4 [minor] quote_events.pkl path: the writer ignores MM_TAG, readers disagree, and the harness merge is unchecked - in flux
IDs: FP-5, PIPE-4. Files: research/deepdive/quotes/quote_book.py:504 (writes untagged), harness/data.py:61-62 (reads
`.TAG`), engine.py:199 (reads untagged), data._build inner merge (~126-134).

A tagged quote_book run overwrites the current snapshot's file; tagged engine rebuilds can never pass the assert; the
harness can silently drop ~32% of readings when the file and DB disagree. Fix: one `mm_paths.quote_events_path()` used
by quote_book, data.py, engine, fill_check and sell_curve; in data._build assert `len(ev) == len(qk)` and equal listing
sets after the merge, and that quotes end at T_END. Effort: S.

### 2.5 [minor] Change detection compares only MAX(scanned_at) - in flux
IDs: PIPE-8. File: research/optimize/refresh_scalp.py:176, 253.
10,528 of 29,365 scans were inserted with a scanned_at earlier than one already present (two PCs interleave), and
central_server.correct() changes listings/sales without adding a scan, so the other PC's last batch and later
corrections never reach the Scalp page until a new scan. Fix: compare the 2.3 fingerprint plus corrections
COUNT/MAX(at) and excluded-scan count. Effort: S.

### 2.6 [minor] Pushing to the server can replace the server's own hourly result with an older PC copy - in flux
IDs: WEB-4, PIPE-11. Files: deploy/push_backtest.py:27, 40-46; refresh_scalp.py:227, 252-256, 279.
push_backtest replaces the server's scalp_web symlink with the PC's folder, and the server then skips refreshing until a
new scan; `--push` also always tars central/scalp_web even when the export went to --out / MM_WORK. Latent until server
mode is deployed. Fix: in push_backtest refuse 'scalp' when the remote path is a symlink (`[ -L d ] && exit 3`) unless
--force; in refresh_scalp record realpath(out) in STAMP and reject --push with a non-default output. Effort: S.

### 2.7 [minor] Refresh lock and temp-folder leftovers - in flux
IDs: PIPE-9, PIPE-10. Files: refresh_scalp.py:231-241, 293; export_scalp.py:206-213, 145-147.
The O_EXCL pid file survives SIGTERM, a reused pid blocks refreshes indefinitely, and two starters can both take over a
stale lock. Killed exports leave `scalp_web.tmp<pid>` (~21 MB each), `.old*`, `.link*` that nothing removes. Fix:
`fcntl.flock(fh, LOCK_EX | LOCK_NB)` on a kept-open file (never deleted), a SIGTERM handler that calls sys.exit(143),
and remove dead-pid `tmp*/old*/link*` siblings at export start. Effort: S.

### 2.8 [minor] Website pages: mixed versions and no fetch error handling
IDs: WEB-5, PIPE-13, WEB-9. Files: review/backtest.html:219-224, review/scalp.html:129, 224-229, both pages line 73,
review/market.html:102, 386, review_server.py:311-315.
items.json is loaded once and item files lazily, with no version field, so after the hourly swap a row's J sits next to
another export's chart; a failed fetch leaves the previous item's chart under the newly highlighted row, and start() can
stay on "Loading..." forever. Separately, the "Quotes" button on both pages goes to '/', which always opens Sales. Fix:
write `generated_ms` into every item file and reload items.json on mismatch; try/catch around both fetches with a visible
error; review_server returns 404 on OSError at open; link to '/#quotes' and have market.html read location.hash at
startup. Effort: S.

### 2.9 [minor] export_web writes the Backtest folder in place, and the fair-line check is never enforced
IDs: WEB-7, WEB-3. Files: research/backtest/export_web.py:315-385, 379; export_scalp.py:294.
A crash midway leaves new item files next to the old items.json, and push_backtest only checks that items.json exists.
meta.fair_check is computed but no page reads it and no exporter fails on it (1.1e-08 today). Fix: write to
`out.tmp<pid>` and swap in with a shared swap_in (move it from export_scalp to one module); exit non-zero when
fair_check.max_rel_diff > 1e-6 unless --allow-fair-drift, and flag it on the page. Effort: S.

### 2.10 [minor] Silent zero-buy and stale-window runs
IDs: ENG-6, OPT-4, MET-8. Files: engine.py:396-407, 449; research/optimize/segments.py:11-12, best_items.py:14/64,
recheck_new.py:11-12, fill_models.py:21.
A buy window before the data's key_start silently produces 0 buys (121 with the right key_start). segments / best_items
/ recheck_new hardcode OLD_END / NEW_START, which are already stale: segment B loses 43 buys (J 1,291,269 vs 1,352,145),
best_items prints "4.7 h" for a 5.2 h window, and recheck_new's "new12" holdout overlapped the selection window by 7.3 h
of 12 h. Fix: save `prep['key_start']` and assert `buy_start >= key_start - EPS` in run(); derive window times from the
named snapshot DBs (e.g. `last_scan_jd('central/research_s1.db')`) and pass key_start = min(window starts); write T_END
into every output and refuse to rerun against a different one; report only [OLD_END, T] as out of sample. Effort: S.

### 2.11 [minor] Latent bugs in options not used today
- **ENG-8** engine.py:462: `sofs_max_h` is read from DEFAULT, not cfg, so the knob is ignored. Fix: filter on
  cfg['sofs_max_h'] in tape_sel, or assert it equals the default. S.
- **ENG-9** engine.py:599-603: under fair='literal' with ask_cap=False the planned ask is still capped. Fix:
  `if scope_min is not None and cfg['ask_cap']:`. S.
- **OPT-9 / MET-10** store18_peritem.py:76: `min(0.0, nan)` is 0.0, so a key with no mark at T counts leftovers as free
  in candidates(), while the engine gives NaN and export_scalp a full loss. Fix: treat a non-finite mark as 0 (export's
  policy) in candidates(), and `fillna(0.0)` in the scripts. S.
- **FP-9** fair_v3.py:140, 152-154, 309: a refit keeps the old zq with k reset to 1; phi=1 raises ZeroDivisionError; a
  dict parameter missing its group and 'default' gives None. Fix: reset zq in fit(); validate 0 < phi < 1 and dict
  coverage in __init__. S.

### 2.12 [minor] Research dependencies are not pinned
IDs: PIPE-12. Files: requirements.txt, research/deepdive/item_identity/load.py:47-50.
The Mac venv is Python 3.9.6 / numpy 2.0.2 / pandas 2.3.3 / scipy 1.13.1; requirements.txt (the scraper's) pins
numpy==2.5.3 only; load.py imports a private pandas function with a version-dependent fallback. Fix: research/requirements.txt
pinning numpy 2.0.2, pandas 2.3.3, scipy 1.13.1; install the server venv from it; log versions at refresh start.
Effort: S.

---

## 3. Methodology improvements

### 3.1 [minor] The per-kind b (0.5 / 0.5 / 0.75) was carried over from the old strategy and is dominated for two kinds - in flux
IDs: MET-5. Files: export_scalp.py:63 (B_KIND), best_items.py:13, recheck_new.py:32.
Under the current pricing (separate per-window runs, x0.35): stackable 0.5 is beaten by 0.75 in both windows (942k vs
993k prev; -133k vs 903k recent) and equip 0.75 by 1.0 in both (700k vs 816k; 631k vs 914k). Current B_KIND scores
+588k on recent; the walk-forward choice (stack 0.75, NX 0.5, equip 1.0) +1.91M. b=0.5 is very unstable across windows.
These grids are under the miscalibrated fill model, so redo them after 1.1. Fix: re-select b walk-forward after 1.1 and
show the owner both windows' grids; the choice of b is the owner's. Effort: S.

### 3.2 [minor] The sigma2 prior is measured around an all-history median, so it grows with trend and snapshot length
IDs: FP-6. File: research/fairprice/fair_v3.py:407.
Cash/NX prior sd 0.097 / 0.133 / 0.144 at T_END-1.0 / -0.5 / 0 vs 0.087 / 0.108 / 0.103 against a local (previous-20
median) reference. Fix: fit s0 from residuals vs the running forecast (collected in the existing fit pass) or vs the
previous-20 median; re-validate on the pre-test folds since it changes the model. Effort: M.

### 3.3 [minor] stackable() contradicts observed data for Cash items, and rests on a NULL default for most Etc/Use - owner decision
IDs: OPT-8. File: research/optimize/store18_peritem.py:54-61.
Item Megaphone, Safety Charm and Founder's Mystery Fashion Crate (Cash, max_stack NULL) were listed with up to 11-12 per
listing but are counted as never stacking; 184 Etc/Use/Setup items are stackable only because max_stack is NULL, 30 never
seen stacked. No current lot is affected. Fix (ask the owner): treat an item seen with quantity > 1 as stackable, or flag
NULL-max_stack items never seen stacked; assert a piece lot never has units > 1. Effort: S.

---

## 4. Cleanup that prevents divergence

### 4.1 [minor] Strategy constants, kind logic and hindsight code duplicated across optimize scripts - in flux
IDs: OPT-10 (and the half_b/half_b_low part of MET-6). Files: best_items.py:13, recheck_new.py:31-32, half_b.py:35/49,
export_scalp.py:63/203, store18_peritem.py:148, segments.py:23, fill_models.py:32, sell_curve.py:34 (already different),
half_b_low.py, store18.py, store18_peritem.store(), half_b._no_cap, d_neighbors.py.
Fix: one module exporting B_KIND, kind_of(), stackable(); give half_b.py a --fills argument and delete half_b_low.py;
delete store18.py + store18_items.csv, store() and _no_cap (or mark them "hindsight upper bound"); fix d_neighbors'
docstring. Effort: S.

### 4.2 [minor] 170 identical lines of chart/table JS in two pages; fair_end computed twice
IDs: WEB-8. Files: review/backtest.html:283-460, review/scalp.html:290-470, research/backtest/export_web.py:267, 361.
Fix: move the shared code to review/chart.js served by an authorised review_server route (text/javascript) and add it to
push_server FILES; use x['fair_end'] in export_web main and delete its local chart_fair. Effort: S.

### 4.3 [minor] validate.py duplicates validate_v3's fold/probe/paired code and has already diverged
IDs: FP-10. Files: research/fairprice/validate.py:109, work_v3/validate_v3.py:111.
No wrong output today (fair_v2 only), but fixes such as t_known_max and 2.3 must be made twice. Fix: move the shared
helpers into harness/folds.py imported by both (keep validate.py, it reproduces FAIR_V2.md). Effort: S.

---

## Checked and sound

- **Engine regression:** on the s1 snapshot the default run reproduces run_log.txt exactly (214 buys, realized
  367,556.79, net 449,468.83, net_mark_le_cost 352,034.57); run.py's invariant, displaced, market-book and fair checks
  all pass.
- **Causality inside a run:** book_at / fair_at / model_fair_at / volume_at use only data strictly before t (look-ahead
  assert at engine.py:497); the K rule and fat-finger flags are causal; fair_v3 item-keyed predictions are identical on
  full vs truncated events in 150 random checks (book ticks, NX pool, glide).
- **Tape accounting:** each sale processed once; our fills plus queue use stay within quantity minus displaced;
  fractional fill tails drain correctly; displaced-sale handling (PROC_LAG) never violated; every fill has
  (1-fee)*ask > cost; ask never below floor with ask_cap=False.
- **J consistency:** export_scalp per-lot J and candidates() J both equal the engine's net_mark_le_cost exactly; each lot
  falls in exactly one store interval; no piece lot has units > 1; store_fcfs admission is causal.
- **Data checks:** unit_price_key == price_each on all 48,913 universe sales; all sales name/price/item_id verified;
  no lineage with two readings at one time; one segment per item_id; fat-finger fills negligible (19 of 7,764).
- **fair_v3 behaviour:** sigma at T_END 0.031-0.245 log10 (no collapse), no cold-start deficit vs the median-20
  baseline, fit+prepare 2.0 s, predicting 876 keys 0.7 s; hyperparameters chosen on pre-test folds on accuracy, not P&L
  (late additions disclosed in FAIR_V3.md). vol_frac = 0.10 is the owner's value, not tuned.
- **Website security and privacy:** every new route requires REVIEW_PASSWORD; keys are regex-validated (no path
  traversal); no seller names or shop places in any of the 1,694 item files or either items.json; every inserted string
  goes through esc(); review_server stays standard library only; no secrets in either deploy script.
- **Website numbers:** Backtest export matches the run (214 buys, 96 fills, 334 epochs, totals equal items_default.csv);
  fills credited at seen_at; market-edge fair is predicted strictly before each sale; fee shown as 3%; response sizes
  fine (largest item file 432 kB, compressed by Caddy, no-store).
- **Refresh pipeline:** SQLite backup gives a consistent snapshot of the live WAL DB, quick_check after trim/VACUUM,
  atomic replace; each step runs as a child and a failure stops later steps; STAMP written atomically; swap_in link mode is
  atomic and keeps the previous version for in-flight requests; within one successful refresh all caches agree with the
  DB today (all end at 2461324.480729167); no hardcoded user paths on the refresh import path; no Python 3.10+ syntax.
- **Not reviewable yet:** deploy/setup_scalp_server.py and research/optimize/SERVER_REFRESH.md (cited by refresh_scalp)
  do not exist, so the systemd unit could not be checked.

## Suggested order of work

1. 2.1 (gitignore) and 2.2 (check before publish): minutes each, prevent irreversible mistakes.
2. 1.1 (fill model), then 1.3 (separate window runs), 1.2 (walk-forward store), 1.6 (causal fit), 1.5 (price
   priority), then re-run the b grid (3.1) and show the owner the corrected Scalp numbers before publishing them.
3. 1.7 and 1.10 (data identity by content, not sale id), 2.3/2.4 (cache fingerprints and one quote_events path).
4. 1.4 (optimal market edge or relabel), 1.8/1.9 (harness), then the rest.
