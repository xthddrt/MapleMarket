# Owner decisions for the 3-account trader (2026-10-10, final for this round)

1. **Fully automated**: the accounts buy, open and price the shop, and hand items over on their own. The owner
   runs the game server (a private server they own); this is an automation research project, so no third-party
   terms-of-service constraint applies.
2. **Movement**: only the shop-hosting account may walk inside a Free Market room (to reach its store spot).
   Scraping/buying keeps the "never move the character inside a Free Market room" rule.
3. **Hardware**: one account (one game client) per machine: two Windows desktops (desk1, desk2) and one Mac. All
   game-control code must run on macOS as well as Windows (screen capture, window lookup, input, scaling), so the
   scraper's Windows-only parts need a platform layer.
4. **Cash flow**: not a constraint. When a scraper runs out of mesos it collects all items from the other two
   accounts (including the shop host) and becomes the shop host; the old host (holding sale mesos) goes scraping.
   Mesos are never traded between accounts (each meso trade loses 3%). Only ROI matters.
5. **Pricing (the owner is happy with it; do not change without asking)**:
   - stat scrolls bought: **all 208 again** (2026-10-14: "remove the restrictions on the stat scrolls ... the new logic already penalize heavily those stat scrolls we excluded"; the buy trigger, decision 9, filters them); from 10-12 to 10-14 only attack / magic attack, main stats, pet equipment and accuracy / speed / jump where the slot had none of those; `trade_items.buy_ids`
   - fair price and sigma of the traded items, **stat scrolls and NX** (2026-10-11 evening, owner's review):
     `research/fairprice/fair_simple.py`: **raw = S^0.6 x A^0.4** (2026-10-12: 60% on sales, was S^0.4 x A^0.6; fit on stat scrolls and NX, the bias against every sale scrolls -7.4% -> -4.0%, NX -3.0% -> -0.8%), S = the median of the item's last 20 sales, each
     weighted by its units (fat fingers included), A = the **20th** percentile of the live asks (each listing's latest
     reading, under 6 h old, not seen gone); fewer than 3 asks live: raw = S x 1.05; no sales: no fair; **fair** = raw
     smoothed with a trend on 15-minute ticks (level 0.10, trend 0.05; sigma smoothed 0.10 too). **sigma =
     (n x item + 100 x group) / (n + 100)**: the 84th-percentile miss (log fair - log sale) over the item's last 50
     sales (n), and over the group's (stat scrolls / NX) sales of the last 3 days, mesos-weighted. The offer being
     judged stays in A; no time decay. Other items: fair_v3 as before (`strategy.FAIR = "simple"`);
     the backtest (Scalp / Backtest tabs, item stats) buys only the traded items (`strategy.TRADED_ONLY`);
   - fair price and sigma before that (still for the other items): `research/fairprice/fair_v3.py` (sale-surprise
     clip c = 1.25 sigma, chosen by
     next-sale accuracy over 0.75 / 1 / 1.25 / 1.5 / 2 / 3 / none);
   - **buy** any offer at or below **fair x 10^(-1.0 x sigma)** (b = 1.0 for stackables, NX pieces and equipment)
     **and at least 25% below fair** (2026-10-11; briefly 20%: the buy limit is the lower of the two; `strategy.MIN_EDGE`);
   - **sell** at **fair x the location factor of where our store stands** (2026-10-13: "save this table and use it
     for store pricing. when we sell": NX and stat scrolls' sales vs fair by channel and room, the channel effect
     smoothed, `research/location/store_location_factors.json`, `store.location_factor`; e.g. channel 1 room 1 x1.23,
     channels 6-18 rooms 4-11 x0.93-0.97); where it stands not known: fair - 6%. The buy rule still counts fair - 6%.
     Before: **fair - 6%** (2026-10-12, later: from the traded items' location premium; was fair - 10% earlier that
     day), rounded down to as many trailing 9s as the price has digits less 2, even below cost
     (2026-10-12: "you sell at what will sell. if it is loss you take it, take the capital and keep going";
     `store.sell_price`; was: at fair, never below cost / 0.97), repriced to the current fair about **every hour** as fair moves
     (2026-10-11: "i would realistically have a 1 hour period or so of adjusting it"; was every 2 h);
   - **no stock limit** and no mesos cap (2026-10-11, later: "i don't think there should be a stock limit as long as it
     meets my filters which means it makes good meso per slot"; `strategy.CAP_FRAC` None; was max(1, 50%, before that
     10%, of the item's average units sold per 12 h; 1 of a piece): the store's slots and the buy filter limit a
     position;
   - **store slots** (2026-10-11): each of the 18 slots holds one stack or one piece; a stackable item takes one slot per
     full or partial stack it holds, ceil(units / its stack limit) (`game_items.stack_limit`: 100 ores, gems,
     potions, scrolls; 200 monster drops and Pet Food); several stacks of one item allowed; a buy that needs more
     slots than are free is skipped (`strategy.store_fcfs`); NET per slot-hour divides by the slot-hours used;
   - **buy filter** (2026-10-11, second version; gains as sold at fair, before the 3% fee): the item's NET over the
     last 24 h >= **10,000**; a full slot at this offer's edge, (fair - price) x its stack limit (1 for a piece),
     makes >= **5,000**; ROI = fair / price - 1 >= **25%** (equipment **50%**) (`strategy.BUY_FILTER_*`);
   - items: the Scalp list (ranked by NET per store slot-hour);
   - no item is bought before **10 of its sales** are known (2026-10-11; the backtest's K, now in the live buyer too;
     2026-10-11 night: **every sale counts, fat fingers included**: "we should never disregard or remove trades");
   - 2026-10-11 night: the item NET (24 h) filter and the ROI filter are **removed**; the slot filter (5,000) stays;
   - **2026-10-12: the buy rule by trading mesos replaces the buy limit and the filters** for the traded items
     (`buy_rule.py`; derivation and evidence `research/optimize/mesos_filter.py`; `strategy.BUY_RULE = "mesos"`): margin
     m = 0.97 x 0.94 x fair - price (our store sells at 0.94 x fair; 0.9 until the later 2026-10-12 change); a piece is
     bought iff m >= (MU + NU x price) x (D + h_piece); a stat scroll stack held at s0 buys the u units maximizing u m - MU (extra slot hours) - NU u price (hours
     held), at most 9 held; never above 0.75 x fair; MU(M) = 2114 M / (M + 964,622), NU(M) = 0.0295 (1e6 / M)^0.609
     (refitted for fair - 6%, 2026-10-12; for fair - 10% they were 2118 / 970,592 / 0.01578 / 0.88),
     M = trading mesos (`strategy.TRADING_MESOS`, or a PC's config `trading_mesos`), capped at 3M; sale speeds measured
     hourly (1.2x slower than measured). The 10-sale minimum stays;
   - **2026-10-12, later: every stat scroll is decided as if 3 of it were held** (`buy_rule.STACK_HELD`,
     `buy_rule.units_trigger`), on every PC: no stock count in the decision ("use the scroll 3 held as initial trigger
     ... just a simple scroll 3 held"; at 0 held a lone scroll paid for a whole store slot, ~3,900 mesos, and good single
     scrolls were left; the PCs sending orders and the money account now give the same answer); and **no unit limit**:
     when one unit qualifies, the whole offer is bought (scrolls stack to 100; only our mesos limit it);
   - equipment pieces (2026-10-11): also **>= 50% ROI before fees** (price <= copy fair / 1.5), on top of the rest;
     stackables and NX pieces as before (`strategy.MIN_ROI_KIND`);
   - live buy filter, first version (2026-10-11, replaced by the second above): item NET over the last 24 h (the
     backtest, hourly, `research/optimize/export_item_stats.py`, in the feed) + this trade's expected gain >= 30,000
     and this trade's ROI >= 25%;
   - score (2026-10-11): **NET** = what sold (after the fee) minus its cost + (conservative mark - cost) for units
     still held, gains included ("net is the most important metric ... it will sell more often than not at fair");
     the pass rule, the ranking and the store use it, and the Scalp and Backtest tabs sort by it. Was J (unsold
     stock counted only against an item).
   The constants live in one place: `research/optimize/strategy.py`.
6. **Missing UI steps**: the owner will provide screenshots of how each missing function works in the game
   (buy dialog, store opening, trade window, ...); build those steps from the screenshots.
7. **The runner never stops for want of a store spot** (2026-10-13: "you never turn a runner off. if you can't find
   a shop spot from the first iteration then literarily do channel 1 to 18, rooms 1, 7 to 11, 6 to 2. you keep looking
   for shop location"): the first search in the usual order (channels 10-20 then 1-9, rooms 1 then 7-11), then search
   after search over channels 1-20 (20 channels since 2026-10-14; was 18), rooms 1, 7-11, 6-2, until a spot is found (`money_swap.open_store`,
   `store.LATER_*`); the heartbeat goes on between searches, and a swap naming us is done at once.
7. **Store**: 18 slots (Pink / Fall Store Permit; Regular is 12); a stack takes one slot. **Which items fill the slots
   (2026-10-13): the most mesos back if all sell** (count x price less the fee), profit only breaking a tie (`store.plan`;
   "what maximizes liquidity at sale first. so if all sold then we get most mesos back. thats the priority because that
   way we can use meso to buy more items. profit is good but not the best"; was: the most profit).
8. **Two money accounts, one shop (2026-10-12)**: Thrifty (desk1) and AMWF (desk2); at most one store open at a time,
   the shop holding all stock; the buyer asks for a swap at <= 25,000 mesos or on a buy order it can't afford; the
   shop closes, buys that order if it is <= 3 min old, and trades ALL its items (never mesos) to the buyer, which opens
   the store (`money_swap.py`). No shop: ~~AMWF takes the buy orders~~ **both go for every buy order, a race: the first there gets it** (2026-10-13: "lets actually have the logic to be both go for it. so its a race to see who gets it first. this is assuming neither are in shop mode"). **At least 1 hour between switches** (to stop
   swap ping-pong). A swap should be completed if at all possible: when it fails it is tried again, **up to two
   retries**; if it still fails, alert, and the hour counts from that failure ("we should look to complete the swap if
   possible. if failed and two retry still doesn't work then yes. start the hour then").
   **Two buyers, no shop (2026-10-13)**: an order one buyer can't afford is passed to the other ("that becomes a buy
   trigger for the other buyer account to try to buy"); if both fail, the one with fewer mesos is made the shop ("if
   both fails, one with less meso is now designated as shop"; `room_mover.pass_on`, `money_swap.designate_lower`). Both
   at or under 25,000 mesos: the one with fewer mesos is made the shop, takes all the items, and is listed even with 12
   listings or fewer for at least its first hour ("you pick the one with less meso, that one is shop. gets all the
   items. and then is now listed even with less than 12 items as shop for atleast 1 hour"). Either waits until the hour
   after the last switch is over (the stock has to move). **The shop's hourly check: ~~250,000~~ 400,000 mesos or more (2026-10-14: "update the shop close to scrape and buy
   amount up to 400k") -> the store closed, back to scraping and buying** ("if you have mesos>=250k then you go back to scrape and buy";
   `money_swap.SCRAPE_AT_MESOS`).
   **A deal the buyer can't pay for (2026-10-14)**: "it should make the shop if they have enough mesos to go close the
   store and buy it": a deal the buyer found itself becomes a buy order for the shop only (`buyer.for_shop`,
   buy_orders.for_account); the shop, if its mesos cover it, closes its store (shop none) and buys it, then "we just follow
   logic we currently have so either both scrape or one is now a new shop" (`money_swap._order_for_us`). A buy order from
   the Mac the buyer can't afford: the swap with the order, as before (the shop closes, buys it, then the swap). The
   hourly check counts from the store's opening, so a runner restart doesn't put it off.
   **The shop trigger is 100,000 mesos (2026-10-14; was 25,000)**: "set 100k or less is also a trigger for an account to
   be designated as shop. of course we are still respecting the 1 hour rule so if both accounts both low, you dont flip
   flop" (`money_swap.SWAP_AT_MESOS`: the buyer at or under it asks for the swap; both at or under it: the one with fewer
   is made the shop; at least an hour between switches either way).

9. **The buy trigger for two accounts (2026-10-14)**: a unit is bought when 0.97 x our store price (fair - 6%, rounded
   down) - price >= A + k x price, with A = 9,000 for an NX piece and 2,000 per stat-scroll unit, k = 0.20 at trading
   mesos M = 2,000,000 (owner, 2026-10-14: 2M, was "set mesos = 1M"; k rises with less mesos as 0.20 x (1M / M)^0.6,
   never below 0.20, so at 2M k is still 0.20: the same limits as at 1M; kept on purpose, owner 2026-10-14 after the
   replay at 2M: k 0.132 (no floor) earned 3.6% less than 0.20 over both periods, more in the fast one, less in the
   slow one where the buyer ran out of cash), never
   above 0.80 x fair (2026-10-14: was 0.75, so the trigger's own ~76% limit for dear scrolls isn't cut off); NX 1 unit,
   scrolls the whole offer; 10 known sales and NX tradable as before (`buy_rule.py`). No
   sale-speed term (owner: "fast and slow days is over parameterization ... theoretically all days are same speed").
   Replaces the MU/NU rule and STACK_HELD = 3. Evidence: `research/two_accounts/` (the best single fixed rule in the
   replay over both periods, with and without the extra scraper).

**"This account has not been verified" at the game's login (2026-10-14, AMWF 15:11 after a disconnect)**: the owner's
fix, done by the runner by itself whenever the box shows (`account_recover.py`, called from `login.ensure_in_game`):
close the MapleStory client (X, then OK), close the Nexon launcher, open it again (with the runner's rights, so the game
starts without Windows' "allow this app" prompt), "Continue with Google", the PC's Google account in "Choose an account"
(config.local.json `google_account`: desk2 richardzhangg@gmail.com; desk1 and the Mac their own), close "What's New",
PLAY, then the usual login. The Mac: `account_recover_mac.py` (chosen by `login.recover_module`), the owner's recorded Mac steps
(the game's red close button then OK, the launcher app quit and opened again, Chrome's chooser: sallyliu168@gmail.com,
What's New closed after PLAY); the launcher gets 30 s to show its page there (it took 12 s); live-tested 2026-10-14. Nothing is ever typed: a password, a code or a Windows prompt stops it with an alert. At most
once per 30 min (logs/client_restart.json, kept across runner restarts). The same restart whenever the runner is stuck
and nothing else fixes it ("run this protocol anytime you just get stuck and nothing is fixing it"): not in the game
after the login's 120 s, 3 channels in a row it couldn't change to, the Entrance or the channel not readable, 3 passes
in a row ending within 2 minutes, 3 errors in a row in the two-account turn. The launcher's window and page within 10 s
or it's closed and opened again, up to 3 tries ("in this stage you should only wait up to 10 seconds. if its not there
restart launcher"); the client closed in up to 3 tries ("try to close the client 2 more times"); short waits between the
steps. Live: 5 full runs back in the game in 47-76 s (the last two 47 and 53 s).

**Two shops (2026-10-14)**: "if total mesos of both accounts together are less than 10% of total net worth then both
accounts are shops. And if one account is already in shop then leave shop account with shop open. But if not then do
the 18 most valuable vs rest swap ... and both accounts then set up shop with their 18 most valuable ... both will hold
shop open for 1 hour no matter what. so it ignore buy orders during that time. And at the 1 hour mark, if both accounts
are shops, then if total mesos >= net worth * 0.2, then you convert the account with higher total mesos to go buy. and
if one account is a shop at the check time and total mesos of that account >= net worth * 0.05 or [400k] then you go
buy." The account with the higher mesos takes the top 18; net worth = both accounts together (all mesos + all stock at
fair: the server's `worth`, desk1); the 12-listing minimum kept; not decided while an account's mesos or the stock
value isn't known. `money_swap`: BOTH_SHOPS_AT 0.10, BOTH_BACK_AT 0.20, LONE_BACK_AT 0.10 (with SCRAPE_AT_MESOS 400k; owner, 2026-10-14: "updated that from 5 to 10%"),
SHOP_HOLD_S 1 h. **Store order (2026-10-14)**: NX first, then the scrolls by price each, the dearest first ("list it in
the order of most expensive per scroll cost").
**Two shops' numbers changed (2026-10-14, later)**: both shops when total mesos < 5% of the net worth (was 10%); both
shops -> the richer back to buying at total mesos >= 10% (was 20%); a lone shop back to buying at 5% of the net worth
(was 10%) or 300,000 (was 400,000).
**Two shops: apart, and the buy orders served (2026-10-14; "apart" lifted 2026-10-16, see 22)**: the two stores never share a channel nor a room ("we can't
overlap in terms of channel or room. so whatever the first shop's channel or room is, we have to have a different one";
both different): each shop's heartbeat note says where its store stands, the other's search skips that channel and that
room (store.AVOID_*). "when both are in shop mode, both accounts can be called for buy order. And the one that closes
shop and gets the buy order is the one with more mesos. And so would close shop, buy the buy order, then open shop again
as long as there is 18 items for sale. So yes this does go against the earlier min 1 h logic. but i also don't want to
miss any buy orders." (money_swap._serve_as_shop, REOPEN_MIN 18; fewer: back to scraping and buying.)

10. **Shops by total mesos (2026-10-15; replaces decision 8's swap triggers and the 2026-10-14 two-shops numbers)**:
   "1. we have 1 shop at all times if total mesos is less than 600k 2. swap lowest meso account to be shop. shop only
   open for 1 hour. after that 1 hour, another account is chosen for shop. 3. shop account gets traded top 18 items.
   4. if we have less than 200k mesos, we do 2 shops. with top 18 and next top 18. unless there is less than 36 in
   total. in which case you only do two shops if total mesos between two account less than 50k. 5. if we have more
   than 600k between both accounts, then we do 3 scrapers and no shop." With the owner's answers: total mesos = both
   accounts' heartbeat mesos (not decided while one isn't known); at the hour mark the next shop is whoever has fewer
   mesos (the shop stays another hour if it still has); two shops: the one with more mesos takes the top 18, the other
   opens with the next; a line crossed opens a shop at once (a swap, or the second store), a shop closes only at its
   hour mark; two shops down to one: the one with more mesos goes back to buying. **The Mac off (2026-10-15): at most
   one shop** ("yes add the mac off cap"): two shops only while the Mac scrapes (the server's money state "scraping":
   a room crawl in the last 10 min; not known = off), so a desk always scrapes when the Mac doesn't. "36 in total" = the listings both
   stocks make together (the server's worth `listings`, from each account's last stock record: low when a buyer bought
   since; then one shop). The store's own 12-listing minimum stays. `money_swap.target_shops / _policy_buyer /
   _hour_decision`, NO_SHOP_AT 600k, TWO_SHOPS_UNDER 300k (200k until the evening of 2026-10-15, see below), TWO_SHOPS_LISTINGS 36, TWO_SHOPS_FEW_UNDER 50k, SHOP_HOLD_S
   1 h; central_server.SWAP_KEEP 18 (was 20 for a few hours on 2026-10-14). Removed: the buyer's 100k swap trigger,
   both-low (from between rooms), the 300k / 5% / 10% of net worth rules.
   **Two-shop line raised to 300k (2026-10-15 evening)**: the owner, with 297,714 together: "you should set up shop for
   AMWF now too and have it where if there is a buy order one of the two accounts go get it. mesos look low" (owner
   swap 44, both_shops), then chose "Raise line to 300k": two shops under 300k (36+ listings, the Mac scraping), one
   from 300k to 600k.

11. **Every buy order has a path (2026-10-15)**: "make sure there is always a path for all accounts who can go get it
   in a prompt time ... we will do everything to try to get it"; "that should also only happen if it has enough meso.
   so if it doesn't don't quit shop". An order a money account can't afford is handed to the other account, shop or
   buyer (`room_mover.pass_on`, server `order_results` `to_account`: open again, for it only; passed back: "neither
   can afford"); was a swap request the shop's first hour always refused. A shop (alone or one of two) serves orders
   handed to it at once, and when the other account isn't running; otherwise after 15 s unclaimed it goes too (76% of
   orders are claimed within 15 s, the rest wait 12 min or more). It claims first, goes only for what its store's
   mesos cover (the rest back, the store untouched), then reopens and stays the shop (`money_swap._serve_as_shop`;
   `_order_for_us`, which gave the shop up, removed).

12. **Partial buys of buy orders (2026-10-15)**, in whole bundles only: an account that can't pay for a whole order
   buys as many whole bundles as its (confirmed) mesos cover, in the trip's order, and the remaining whole bundles are
   handed to the other account on the same order (open again for it with its units cut); not one bundle affordable ->
   handed on whole as before; the other had passed it already -> "neither can afford the rest". A non-bundle stack
   (bundle_size 1): any number of units. A shop stepping in does the same (`room_mover.split_affordable`, `hand_rest`;
   server `order_results` `units`). Example: order 404 (3 x 40k, AMWF ~100k) would have bought 2.

13. **Stores sell scrolls only (2026-10-15)**: "we only sell scrolls in shop now. no more NX items are sold only bought
   with edge." NX items are still bought by the buy rule and held; they're never listed (`store.SELL_NX = False`), and
   a swap's top 18 are scrolls only (`central_server.SWAP_NX = False`: NX stays with the other account).
   **Replaced by 14 the next day.**

14. **Stores sell NX and stat scrolls again, except a hold list (2026-10-16)**: "we buy and sell nx and stat scrolls.
   the only items we don't sell if we had a buy is white label ring, angel halo, Black Cat Beanie , White Choco Bunny,
   Starlight Heart Scepter, Ink-and-Wash Thought Bubble Ring, Soft Chocolate Fondue Scepter and Ink-and-Wash Painting
   Name Tag Ring" (after the long-term value review: limited NX whose supply ends with the Founder's / Aurora crates).
   They're bought by the buy rule as before and held: never listed (`trade_items.HOLD_IDS`, `store.plan`), never among
   a swap's listings (`central_server.HOLD_IDS`, the same ids; the shop gives them away with the rest of its stock).
   Everything else NX is listed again (`store.SELL_NX = True`, `central_server.SWAP_NX = True`).
   **Sky Blue Cat Beanie added (2026-10-16)**: "add sky blue cat beanie to the hold list" (9 items now).
   **11 scrolls added (2026-10-16)**, after the launch supply/demand review ("for priority core and strong. lets put
   them in the hold items. so don't sell those scrolls"): Gloves Attack Intermediate + Greater; Cape STR/DEX/INT/LUK
   Intermediate; Gloves Magic Attack Greater + Intermediate; Gloves Crit. Rate Intermediate + Greater; Shoes Speed
   Intermediate (supply only from Lv 36-48 quests or field bosses, demand from every class).
   **Then 3 taken off (same day)**: "yes remove those 3": Cape STR/DEX/INT/LUK Intermediate and Shoes Speed Intermediate
   (a cheap Lesser gives nearly the same expected stat per slot) and Gloves Crit. Rate Intermediate (one sale ever).
   Held scrolls now: Gloves Attack Int + Greater, Gloves Magic Attack Int + Greater, Gloves Crit. Rate Greater.

15. **The buy trigger's slot charge grows with mesos; trading mesos 3M (2026-10-16)**: "the relationship of discount
   needed decreasing as fair increasing makes sense. BUT the relationship that discounts needed increase as total meso
   goes up should be a result of the formulation. in no way does it make sense for you to be more incentivize to buy
   low fair price scrolls as you have more mesos to allocate", then "lets do the new formulation and have it set at
   3M". A unit is bought when 0.97 x store_price(fair) - price >= A x sqrt(M / 2M) + 0.20 x price (price <= 0.80 x
   fair): A = 2,000 a scroll unit / 9,000 an NX piece (the slot charge, as before at 2M), k = 0.20 at any M (was
   0.20 x (1M / M)^0.6, never below 0.20). `buy_rule.slot_charge / is_buy / limit_price`; `strategy.TRADING_MESOS`
   3,000,000 (was 2M): slot charge 2,449 a scroll unit. **The NX piece's charge stays 9,000 at any M** (same day: a
   Choco Candy Cookie at 242,000, fair ~330,000, cut by ~600 mesos at 3M: "we can't miss that. adjust the formula so
   that one passes").

16. **One of each NX item per store (2026-10-16)**: "if we have multiple of nx items even if they would each
   individually fall into the top 18, we can only list 1 per shop. i think when buyers see multiple for nx items it
   disincentivize them from buying it". `store.plan` lists at most one copy of each NX item (counting one already in
   the store); the next slot goes to the next item by mesos back. A swap's listings (`central_server.swap_plan`) take
   one copy of each NX piece; the other copies stay with the scraper. With two shops, each may list one.

17. **Two fixed tiers in every swap (2026-10-16)**: "I want it updated so AMWF is the one that has top 18 items each
   time it is designated as a shop. And Thrifty is the one with second top 18 items. Now regarding the items that
   aren't in the top 36, just leave them, dont even trade them. The only exception being if there are scrolls that are
   same id/name but split between the two accounts then trade all of it to Thrifty. This should minimize swap time and
   items moved and is more efficient." Answers to my questions: the top 18 wait with AMWF while Thrifty is the shop;
   each swap moves top-18 items Thrifty holds to AMWF and ranks 19-36 AMWF holds to Thrifty; the split-scroll rule is
   for scrolls outside the 36 only; held items never move. `central_server.swap_plan(..., receiver)`:
   `TOP_ACCOUNT = "AMWF"`, tiers by `_store_pick` (fair x units, one of each NX item per tier); a tie prefers the tier
   owner's own copy, so nothing moves needlessly. Was (2026-10-14): the new shop got the top 18 and gave everything
   else to the other account.

18. **Mystery Palette Exchange Coupon traded; no scrolls held (2026-10-16)**: "we should add Mystery Palette Exchange
   Coupon 2430045 as one of the items we trade" (a Use item the game data doesn't mark NX: `trade_items.NX_LIKE`,
   traded as an NX piece: the feed's kind, the buy rule's piece charge, one per store) and "lets remove all scrolls from
   the held items list" (HOLD_IDS: the 9 NX items only).

19. **As few swaps as possible: the new shop's 18 of the top 36, a spot handover (2026-10-16)**, replacing 17's tiers
   for one or no store: "When there are 2 store, no logic changes. When there are no stores, the accounts each check
   their inventory when a swap is triggered, aggregate all stock in both accounts. now if the store account has atleast
   18 of the top 36 items, then they go and sell it directly. if there is a scroll that has split in quantity between
   the two accounts, it doesn't count as of the 18 unless fully traded from one to another ... When there is 1 store.
   Exact same logic, except the store account checks the inventory left while store is open ... Then if there is no
   need for a trade, you should coordinate if you have a spot ... the non shop account will go to that location where
   your shop is, wait right under you, when you close shop, they open asap and then list their 18 within top 36 items.
   if you need to make a trade then do so." Answers: a trade moves just enough to reach 18; the AMWF/Thrifty tiers are
   replaced; the handover on every floor but the top (3rd); no handover after a trade. Server: `central_server.fill_plan`
   (two stores: `swap_plan`'s tiers). PCs: `money_swap._post_stock` (both sides, at once, a shop's store rows too),
   `_give_nothing` / `_take_over` (no trade; the handover: `store.go_to_spot`, `_open_here`), the trade by item id
   (`_ours_by_plan`).

20. **The store's 18: scrolls first, then NX under 100k (2026-10-16)** (via desk2, confirmed with me): "1. scrolls. if
   we can sell scrolls we sell scrolls first. just not split between the accounts. don't even need to be in top 36.
   just not split. 2. nx under 100k. not even [in the top 36]. 3. nx above 100k only if that can save a swap when there
   is an active shop. else we just do the swap and try to get all scrolls listed." `central_server.fill_plan`: the new
   shop's own scrolls (not split) then its NX under `NX_BIG` (100k); 18 of them: no trade; a store open and its NX at
   100k+ make up the rest: no trade; else the other gives scrolls first, then NX under 100k, until 18.
   `store.plan`'s slots in the same order (each group by mesos back).


16. **Shop lines raised (2026-10-16)**: "lets make it instead of 300k and 600k, 400k and 800k", and with the Mac not
   scraping: "Allow two stores while the Mac is off, if the total is under 200k. Then neither money account would
   scrape while the Mac is down. I want this". Total mesos (both accounts' heartbeats): 800k or more no shop
   (`money_swap.NO_SHOP_AT`, was 600k); 400k-800k one shop; under 400k two (`TWO_SHOPS_UNDER`, was 300k) with 36+
   listings or under 100k (`TWO_SHOPS_FEW_UNDER`); the Mac not scraping: two shops under 200k
   (`MAC_OFF_TWO_UNDER`), else one (was: one at most with the Mac off).

17. **Store price rounding cuts at most ~5% (2026-10-16)**: "as if its fair is 6 digits then we would want to round where
   the first two digits aren't forcibly 9s. so if fair is 105390, then it should be listed as 104999 instead of 99999.
   So some sort of sales price rounding can't drop vs fair * discount more than 5% or so. if it does then you can do 3
   digits in front instead of 2 digits", then "set it to the nearest 104999 instead ... like 3 digits but the 3rd must be
   a 4 or a 9". `buy_rule.store_price`: loc x fair rounded down to ...9s as before; where that would cut more than
   `MAX_ROUND_CUT` (5%), down to a price whose 3rd digit is 4 or 9 instead (half the step; always under 5%): Gloves
   Magic Attack Scroll: Greater, fair 115,406 at 0.942 = 108,712 -> 104,999 (was 99,999, -8%); 18,000 at 0.94 = 16,920
   -> 16,499 (was 15,999). The buy trigger's margin uses the same price.

18. **The slot charge grows with mesos only under 100k fair; trading mesos 4M (2026-10-16)**: "if i increase it from 3M
   to 4M that the higher fair price nx items specifically the 100k+ doesn't require higher discount to buy. but the
   100k or less will have more discounts needed vs what it was and more discounts needed the lower fair value it is ...
   keep it consistent with the scrolls one", then "set based on 2M" and "set it to 4M". Slot charge = A x [1 +
   (sqrt(M / 2M) - 1) x max(0, 1 - fair / 100k)], A = 2,000 a scroll unit / 9,000 an NX piece (the charges at 2M);
   k 0.20 and the 0.80 x fair cap as before (`buy_rule.slot_charge(stackable, M, fair)`, `FAIR_TAPER`).
   `strategy.TRADING_MESOS` 4,000,000. At 4M: a 10k scroll 47% off, 50k 28%, 100k+ 26%; NX 20k 77%, 50k 42%, 100k+
   unchanged (32% at 100k, 25% at 1M).

19. **A third money account: Brahma, the Mac's character (2026-10-16)**, through the Mac's Claude (note #386) and the
   owner's answers on desk1. Not live until the Mac says Brahma's game steps work (trade, store, buying); then Brahma
   goes into `money_swap.ACCOUNTS` everywhere at once (THREE_ACCOUNTS_MAP.md, "the single-account trap").
   - Normally exactly 1 shop + 2 scraper-buyers. Shop count by the total mesos of ALL 3 accounts (store tills
     included), the owner's table (2026-10-16, the last of three that day: 1.2M/400k/150k, then 1M/500k/200k): 1.35M
     or more: no shop, all 3 scrape and buy; 450k-1.35M: 1 shop + 2 buyers; under 450k: 2 shops + 1 buyer; under 150k:
     all 3 shops. Going back uses the same lines (3 -> 2 at 150k, 2 -> 1 at 450k, 1 -> 0 at 1.35M). Through desk2
     (owner, 2026-10-16): three shops under 150k stays (nobody scraping then is accepted); a 2nd store only when the
     stocks make ~36 listings together (18 x 2; not known: one shop); the 3rd store no guard.
   - Rotation by mesos and stock only, no hourly forced rotation: with shops already open, a scraper-buyer whose mesos
     are under 100k finds the shop with the most mesos and does a shop swap with it (owner, 2026-10-16: "find the shop
     with the highest mesos and do a shop swap with them", the trigger "lets keep it at 100k"; 150k said for a moment),
     only if that shop's till holds more mesos than it does (no ping-pong). With 2 active buyers,
     first a top-18 trade: the other buyer gives the one becoming the new shop every item that makes up the top 18 of
     the two buyers' stock (item-only; the old shop's unsold stock stays with the old shop). In the same trade the
     new shop gives the other buyer every other item it holds (owner, 2026-10-16: "other than the held nx items, the
     other account will get traded all other items ... so when they either do swaps later or set up shop they have the
     most selection to choose from"): the new shop holds just its 18; held NX, unknown items and ones the feed doesn't
     price stay where they are. Then it goes to the shop's EXACT spot for the spot
     handover: the old shop closes, the new one opens on the same spot, the old shop becomes a scraper-buyer with its
     store's mesos.
   - Which shop a buyer takes over (owner, 2026-10-16, with a room 8 picture): of the running shops with more mesos
     than the buyer, the one on the most valuable spot: the two spots right next to the room's portal (the rock,
     rooms 7-11) first; then the first two levels (bottom, middle); then all the rest (the top floor); within one
     tier the smaller room (7 > 8 > ... > 11), then the lower channel. Each shop's heartbeat note says its floor
     (money_swap.spot_rank). (Replaces "the shop with the most mesos" for this choice; the richest shop still closes
     when fewer shops are wanted.)
   - The handover spot: always the exact previous spot. If the game refuses it, the new shop searches for a spot (and
     alerts). "If done correctly this should never happen": minimise the gap between the old store closing and the new
     one opening, standing exactly where the old shop stood: type the store name faster and don't re-scan the
     inventory for the permit (its slot known beforehand).
   - With 2 or 3 shops, the shop with the most mesos takes the top 18 (ranks 1-18), the next 19-36, the third 37-54.
   - Mesos are never traded between accounts (the 5% fee); only items. At least 1 hour between swaps, as before; a
     top-18 trade and the handover right after it count as one rotation (the hour starts after the handover).
   - The owner's answers on desk1 for the shared code (2026-10-16): more shops wanted than open: the POOREST buyer opens
     the new store (at a new spot), after a top-18 trade from the other buyer if there is one; fewer wanted: the
     RICHEST shop closes at its next hourly check (back to scraping and buying with its stock); "the shop has more
     mesos than the buyer" counts the shop account's total (its mesos + its store's till).
   - The owner's answers to the Mac's review (2026-10-16 ~15:30, "1B, 2B, 3A"): (1B) the top-18 trade before a NEW
     store (no store closes) isn't held by the hour; the hour counts from it (`central_server.money_swap`, "then":
     "store"); a top-18 before a rotation still is. (2B) the spot handover on every floor, the top one too ("always the
     exact previous spot"; replaces 19's "every floor but the top"; the first top-floor one to be watched). (3A) the
     ranks across shops aren't arranged: a new store gets the top 18 of the buyers' stock, open stores are left as they
     are (no trades between shops).
   - First live run (2026-10-16 ~14:00 MDT, the owner: "treat this as actively running"): Thrifty gave Brahma the top
     18 of the two buyers' stock in two trades (5 NX + 13 scrolls), then the handover with AMWF at channel 14 room 7
     ("handover with AMWF anyway": the total, ~318k, would have called for 2 shops); AMWF and Thrifty parked until
     the shared 3-account code is in.

20. **The store's 18, split scrolls allowed (2026-10-16 evening)**: "You just list the top 18 that you have. Of course
   held items are off the list. and if you can list the nx under 100k you do have ... top 18 only means top for remaining
   scrolls. now earlier i had a rule that you can't list anything that is split between accounts. that rules is now
   gone ... these split scrolls should naturally converge" (with the buyers' automatic swaps); NX at 100k+: "Only if
   slots are left". `store.plan`: NX under 100k first (one each), then the scrolls by mesos back (split ones too),
   then NX at 100k+ in slots left; held items never. Replaces the listing order of the same morning (scrolls first,
   split scrolls not listed).

21. **The store's location price grid from sales AND quotes (2026-10-16)**: "the location grid should be just based on
   nx and scrolls data and include both quotes and sales", then "Sales + quotes". research/location/
   location_by_group.py --with-asks (every NX and stat-scroll observation: sales seen, sold on first sight, and each
   listing's first ask; 281,394 to 2026-10-16 20:56 UTC), smoothed by smooth_location_grid.py into
   store_location_factors.json (store.location_factor: the store lists at fair x factor). Same pattern as the
   sales-only grid, about half the spread: channel 1 +8.2% (was +13.0%), channels 5-20 -1.5% (was -2.6%), room 1
   +4.1% (was +7.9%), room 11 -2.1% (was -4.2%); ch14 room 7 0.957 -> 0.973, ch15 room 9 0.949 -> 0.963.
22. **Shops may share a channel and a room (2026-10-16 evening)**: "i also want to update the multiple shop logic. you
   don't have to avoid same channel or same room anymore. just search in the usual way". The store search no longer
   skips the other shops' channels and rooms (store.AVOID_* removed), and tries where it stands and its last spot as any
   search does. (The 2nd of two stores searching at the same time still goes channels 9..1, 20..10: asked.)

23. **Listing discount by kind (2026-10-16)**: "implement nx 6% and scrolls 3% listing discount". Our store lists at fair
   x location factor x (1 - LIST_EXTRA), NX 6%, stat scrolls 3% (store.LIST_EXTRA, store.sell_price), then rounded down
   to ...999 as before (so a small item can land a step lower, e.g. a 20k scroll 18,999 -> 17,999). Why (desk1's
   estimate from the snapshot): NX sell ~2x faster at 6% off, scrolls ~1.2x at 3%; with three accounts, faster selling
   frees account-hours for buying (~53k net per buyer-hour measured from our buy logs) and shops are interrupted less
   (stores sold only ~56% of their shop time: swaps, buy-order trips, reopenings); the cycle model's best, about +10% profit
   per hour, and about +0.8M on a one-time 5M liquidation. The buy rule is unchanged (owner: "i like our buying discount
   filter").

24. **The 12-hour client restart keeps the shop spot (2026-10-16)**: "if an account is to be logged off for the 12
   hours, then they must have a shop swap first if they are in a shop to retain the shop position". A shop whose game
   client is due its 12-hour restart (client_refresh.due) first asks for a swap (money_swap._refresh_handover): one
   running buyer: it takes the spot (handover); two: the poorer buyer takes the top 18 from the other, then the spot
   (top18, then handover). The shop waits up to 30 min (REFRESH_SWAP_WAIT_S) for it; no buyer running, the server
   refusing a swap, or nobody taking it in time: the store closes and the client restarts as before.

25. **65% off fair is always a buy (2026-10-16)**: "we do have a higher discount needed for cheaper items but lets limit
   it to 65%. so any fair, if it is 65% discount to fair we buy it no matter what for the nx and stat scrolls we trade".
   The buy trigger (buy_rule.is_buy / limit_price) buys any traded NX or stat scroll at or under 0.35 x fair
   (buy_rule.ALWAYS_BUY), whatever its fair and our trading mesos; above that the trigger is unchanged. It matters for
   cheap items: NX pieces under ~25k fair (before: never bought at 10k), scrolls under ~5k fair at 3M+.

26. **Fair price: S^0.4 x A^0.6, A at the 10th percentile of asks (2026-10-16)**: "i think fair pricing runs high across
   all nx and scroll items" ... "ok switch to S^0.4 A^0.6 at 10th percentile". fair_simple's raw price for stat scrolls
   and NX is now S^0.4 x A^0.6 (ASK_W 0.6, was 0.4) with A the 10th percentile of the live asks (ASK_Q 0.10, was 0.20).
   Why (research/scrolls/wf_fairvariants.py, all 8.5 days of sales, fair 1 s before each sale against the sale, 35
   combinations of ask weight 0.15-0.80 x percentile 5/10/15/20): median bias scrolls -3.3% -> -0.2%, NX -0.9% -> 0.0%;
   mean error scrolls 27.97% -> 27.24%, NX 14.59% -> 14.42% (item bootstrap: both real); the same in both halves of
   the data. First principles: a sale is a buyer taking one of the cheapest asks, so the low end of the live book is
   a fresh read of where the next sale happens, while the last 20 sales lag; the sales anchor the book's survivor
   bias, stale listings and thin books. The scroll mean bias can't reach 0 with the median (a long low tail): the
   median was the target. On the day: new fair / old median 0.981 for scrolls, 0.992 for NX. To re-check: the scroll
   listing discount (3%, OWNER_DECISIONS 23) was chosen against the old, higher fair; a minimum-asks rule for thin books.

27. **Buy and list by the LP's factors (2026-10-17)**: "implement this buying and selling factor into our production
   runners. for buying and listing." The simple LP's factors (research/optimize/SIMPLE_LP.md, refresh_factors.py; the
   website's Factors tab) ride in the feed (meta "factors": 13 anchors per kind on log fair, and π).
   - **Buying** (buy_rule.is_buy / limit_price, every PC, buy orders included): buy at or under b(fair) × fair. Owner:
     "Model factors only": **no 0.80 cap and no 0.35 always-buy floor** (this replaces decisions 6/25 when the feed has
     factors). An item whose fair is below the kind's first anchor is not bought (not worth a slot with one shop).
   - **Listing** (store.sell_price): r(fair) × fair × **the store room's location factor** (kept: the LP's selling
     speed is market-wide, so a room whose buyers pay more keeps its premium), rounded down to ...999 as before.
     LIST_EXTRA no longer applies.
   - **Held NX** (decision 14) stay never-sold (owner: "Keep them held"): bought by b, never listed.
   - **No room adjustment on buying**: a deal's value is what our store resells it for; fair is market-wide.
   - **Fallback**: a feed without factors, or a PC not yet updated, keeps the old rule.
   - **Refresh**: `refresh_factors.py --push` re-makes the factors (π re-derived: 0.086 on 2026-10-17); the hourly feed
     picks them up. Tests: tests/test_factors_rule.py.

28. **Three runners, one shop: the chain swap (2026-10-17)**: "i want to completely revamp the 3 account runner logic".
   Replaces decision 19's three-account rules (the shop count by mesos, the top-18 trade, the rotation, the spot
   handover) and, for three accounts, decision 20's store order. The two-account rules are unchanged.
   - **One shop at all times** (2 runners, 1 shop). **A store closes only in a swap, nothing else** (owner, 2026-10-17:
     "there should only be shop closing if it is a swap nothing else", after Thrifty's runner closed its ch6 r1 store at
     its first hourly check because a stopped Brahma was still a shop on the server): the hour mark never closes a store
     (more than one shop left from before stays until a swap), and the store opens with any number of listings (no
     MIN_LISTINGS give-up). The hourly relist of sold-out rows (closed and opened again on the same spot) is unchanged.
   - **No shop**: the poorest running account first takes the top 18 from the other running accounts, then opens
     (owner: "This first step should get the 18 top item swap first from all other 2 accounts before starting shop").
     central_server.money_start: one give18 per other running account, each giving its items in the top 18 of all
     three stocks; the last one done makes the receiver the shop. Nobody else running, or that chain failed: it opens
     with what it holds.
   - **The shop lists the top 18 by liquidation value**: units × our list price (r(fair) × fair, decision 27; the room
     factor is the same for every item in one store, so it doesn't change the order), whatever the kind
     (store.LIQUIDATION_TOP; a scroll's stack is one listing, one of each NX item).
   - **The trigger**: a runner with at most half the shop's mesos AND at most 50k (money_swap.SWAP_SHOP_SHARE,
     SWAP_MESOS_MAX). R1 = the poorer such runner; R2 = the other runner. Only R1 asks (POST /api/money/chain).
   - **The swap: two steps** (owner: "make it even simpler ... only 2 swaps. And by next swap shop's top items will be
     reintroduced"). central_server.money_chain; the server opens step 2 as step 1 is done; a failed step ends it:
     1. give18, R2 → R1: R2's items in the top 18 of R1's and R2's stock.
     2. take, shop → R1: the usual spot handover (R1 under the shop's store, it closes, R1 opens there). Nothing moves;
        the old shop is a runner with its stock, which comes back in at the next swap.
   - **Fewer than three running** (desk2's review; owner: "yes fix the two-runner case"): only the active accounts
     count (us, the running ones, the shops: money_swap.active), so a stopped or scrape-only account (AMWF today)
     sits out. One shop + one runner: the same trigger, and the swap is the take alone (the handover, shop → R1).
     No shop and nobody else running: it opens with its own stock.
   - **Buy orders**: never sent to the shop, and the shop never chases. The runners send an order they can't pay only to
     each other (owner: "Yes, R2 chases it").
   - **Client restart** (the 12-hour refresh): not while a shop or during a swap (owner: "It doesn't trigger a restart
     until you are not a shop. And any swap protocol is done.").
   - Tests: tests/test_three_runners.py. Untested live: the start chain's two trades back to back; the time between
     step 1 and step 2 (each account picks up its step between rooms).

29. **Back to the pre-LP buy and list rules, simplified (2026-10-17)**: after the LP factors' first night (decision 27:
   the store sold out at ~0.5 x fair while almost nothing was bought), "lets go back to the pre LP formulation".
   - **The LP factors are off** for buying and listing (buy_rule.USE_FACTORS = False); the Factors tab keeps showing
     them (research). The buy trigger is the one from decision 25: 0.97 x our list price - price >= slot charge +
     0.20 x price, price <= 0.80 x fair.
   - **No 0.35 floor** (owner: "remove the 0.35 floor. We will just not buy some items"): an item whose margin can't pay
     its slot charge is not bought, however cheap.
   - **One 5% list discount** for NX and scrolls (store.LIST_EXTRA; was NX 6%, scrolls 3%): list at fair x the room
     factor x 0.95.
   - **Rounding: 3 leading digits, then 9s, the closest such price** to fair x factor (owner: "3 digits in front and rest
     are 9s ... whatever is closest"): within 0.5% either way (1,880,000 -> 1,879,999; 188,600 -> 188,999). The old
     ...999 rounding cut 0-5% depending on the fair, which made the buy factor zigzag (2M NX stricter than 1M): now smooth.
   - **The buy margin assumes a 0.92 list price** (owner: "use .92 instead of .94"): the room factor ~0.97 x the 5%
     discount, what our store actually lists at.
   - **Slot charges from our stores' own sales** (owner: "set scroll to 10000 and nx to 25000"; were 2,000 / 9,000), the
     same at any mesos and fair (owner: "drop it": no sqrt(M) growth under 100k fair). research/optimize/bt_store_sales.py
     on 852 listings of all three stores, 10-12 to 10-17: a slot-hour earns ~3,350 mesos; near 0.92 x fair an NX piece
     holds its slot ~7.8 h (~26k), a scroll unit ~2.8 h (~9.5k; a scroll listing is a stack of ~3.6). NX and scroll
     listings sell equally fast (26% / 14% of listings sold out); the per-unit difference is the stack.
   - **Only these parameters, no fallback** (owner: "no fall back on any old rules, we only use the parameters
     discussed. but we will save one and update at my manual request"): buy_rule.SAVED (fee 0.03, list price 0.92) with
     buy_rule's CAP 0.80, K_REF 0.20, A_SCROLL_UNIT 10,000, A_PIECE 25,000, MIN_SALES 10, and store.LIST_EXTRA 5%. The
     buyer never takes rule parameters from the feed (its mesos_filter, factors and buy_limit are ignored) and never
     falls back to the old buy_limit + item filters. Change them only at the owner's request.
   - **Kept: at least 10 sales of an item known** before it is bought (owner: "keep the 10-sale minimum").
   - **The 3-account swap's top 18 ranks by units x fair** (central_server.liquidation_top: one list price for all;
     the LP factors no longer count).
   - **The store's sales tracker**: the shop records its store rows at each opening and hourly check (store.
     record_store_rows; server stock records 'store rows', skipped by the latest-stock lookups). The slot analysis runs
     from the server alone: `.venv-research/Scripts/python.exe research/optimize/bt_store_sales.py --fetch` prints the
     slot-hour value and the two charges next to buy_rule's (backfill: tools/store_history.py + the PCs'
     research/optimize/store_history_<machine>.json, from before the tracker).
   - Tests: 7 suites retired (tests/retired/README.md: slow, broken or testing paths production no longer runs).

30. **Three accounts: all scrape below 18 items for sale; a shop opens at 100k (2026-10-17)**: "if there are less than
   18 items for sale across all 3 accounts then all 3 are scraping. and if all 3 are scraping then only pivot to 2
   scrape 1 sell when 1 runs out of mesos which is 100k or less". The owner's answers (the Mac): a shop open closes
   when the items for sale come to 12 or fewer ("if there is already a shop then you close it if theres 12 items or
   less"); the account at or under 100k becomes the shop; 18+ items for sale but nobody at 100k: all keep scraping.
   Replaces decision 28's "one shop at all times" (its swap trigger and chain stay while a shop is open).
   - **Items for sale** (money_swap.items_for_sale): across the active accounts (a stopped one sits out), each one's
     latest stock record on the server, as a store lists them: a scroll kind once (stacks merged), an NX item once;
     held NX and items the feed doesn't price don't count. The shop counts its store's unsold rows read live
     (money_swap._shop_rows) with its record's inventory part.
   - **No shop**: a running account at or under 100k (money_swap.OPEN_AT_MESOS; the poorest such) opens, with 18 or
     more items for sale (OPEN_MIN_ITEMS), after the top 18 from the other running accounts (money_start, as in 28).
     Otherwise all scrape.
   - **A shop open**: every STORE_LOOK_S (10 min) it counts; 12 or fewer (CLOSE_AT_ITEMS) -> its store closed, it scrapes
     (give_up_shop). A store gone without our close (sold out and closed by the game, or a disconnect) is counted the
     same way before it's reopened: 12 or fewer -> not reopened (the 2026-10-17 05:00 case: AMWF sold out, searched with
     nothing to list).
   - Tests: tests/test_three_runners.py ("30: ..." and items_for_sale).

31. **Three accounts: a shop opens at 50k or on an unpaid deal, no item count (2026-10-17)**: "i want to update the 3
   account rule if all 3 are scraping then we have 1 set up shop when it hits <= 50k mesos or sent a buy order as it
   couldn't afford an item. not when you have 18 to list to sell". Replaces decision 30's opening rule (100k and 18+
   items for sale).
   - **No shop**: a running account opens the shop (the top 18 from the others first, money_start) when its mesos are at
     or under 50k (money_swap.OPEN_AT_MESOS) or it sent a buy order in the last 15 min (AFFORD_S) for a deal it couldn't
     pay for (buyer.for_shop). Several at once: the poorest. No item count to open.
   - **Every new shop first gets the top 18 from the other running accounts** (owner: "if you get trigger with low
     mesos to open shop then you get traded all the items up to top 18 from other 2 accounts"): money_start, one give18
     per other account, then the store. A shop with no store standing (its game closed, sold out, a disconnect) gives
     up the shop, so the no-shop rule decides again, the top-18 trade included; only a fresh opening (right after that
     trade, or with nobody to trade with) opens a store directly.
   - **Unchanged**: an open store closes when the items for sale across the accounts are 12 or fewer (CLOSE_AT_ITEMS);
     with a shop open, the decision 28 swap trigger and chain.
   - Tests: tests/test_three_runners.py ("31: ...").

32. **Buy trigger loosened: slot charge 5,000 a scroll unit / 12,000 an NX piece, cushion 10% (2026-10-17)**: "go with
   5k/12k and 10% cushion". Replaces decision 29's 10,000 / 25,000 and 0.20 (buy_rule.A_SCROLL_UNIT, A_PIECE, K_REF).
   Why: with the stores nearly empty ("barely any new stock to list for sale"), the 34,066 distinct offers of traded
   items (10+ sales) seen 2026-10-17 00:00-12:15 (two scrapers 01-06h, three 09-12h) gave 7 buys (0.37M mesos); the new
   values give 36 (3.2M; average 0.54 x fair; expected margin after slot charges ~695k vs ~252k). Expensive items now
   buy up to ~0.79 x fair (the cushion), just under the 0.80 cap. Unchanged: list at 0.92 for the limit, CAP 0.80,
   MIN_SALES 10, the saved parameters only.

33. **Buy trigger: slot charge 6,000 a scroll unit / 15,000 an NX piece, cushion 10% (2026-10-17)**: "ok lets do
   6k/15k/10%". Replaces decision 32's 5,000 / 12,000 (the 10% cushion, buy_rule.K_REF, stays). Compared on the offers
   seen 2026-10-17 00:16-12:16 (NX untradable after a transaction left out): 24 buys (19 scroll, 5 NX), 2.45M spent
   (1.03M scrolls, 1.41M NX), ~572k expected profit after slot charges; 5k/12k: 33 buys, 3.18M, ~689k; 6k/12k at 11-12%:
   22 buys, 1.17M, ~450k (the expensive NX at ~0.79 x fair buy only at a 10% cushion). Unchanged: list at 0.92 for the
   limit, CAP 0.80, MIN_SALES 10, the NX tooltip check, the saved parameters only.

34. **No time-limited items (2026-10-17)**: "ok lets remove this item from our list of items we will buy. i plan on not
   trading time limited items period". After the Mystery Palette Exchange Coupon review: its copies expire 14 days
   after they're bought from the Cash Shop ("Usable Until" in the tooltip), can't go to an NPC or be extended, and the
   buy rule's discount assumes an item that keeps. trade_items.buy_ids leaves out every item the game data marks
   timeLimited or whose Cash Shop version lasts nx_period_days (37 of the 3,220 tradeable items: the Mystery Palette,
   Hair, Face, Hair Color coupons, the Signature coupons, Founder's Mystery Fashion Crate, Safety Charm, some 10-day
   NX clothes). One still held is listed as usual (store.py's list is unchanged). Tests: tests/test_buyer_rules.py.

35. **Fair tab: every item by fair_simple, a causal band, a faster refresh (2026-10-17)**: "move all items to
   fair_simple methodolgy. also see if you can improve band so that it more or less is what it is but as little
   calculation as possible per refresh". research/fairprice/export_fair.py prices every item by fair_simple (the items
   we don't trade were fair_v3): the traded ones in their groups (stat scrolls, NX), the others grouped by kind
   ("other equipment", "other stackable", "other NX") for their sigma_group. fair_simple.sigma_group is causal: at each
   hour, the mesos-weighted 84th percentile miss of the group's sales in the 3 days before that hour (was one value from
   the 3 days before the refresh, which moved every item's whole band at each refresh); nothing is fitted, so a refresh
   never moves the past. Traded items: fair unchanged (348k points identical), sigma +0.1 pt median. The export: one
   quote-to-listing lookup for all items (was rebuilt per item: ~10 of its 22 minutes); 209 s instead of 1,194-1,450 s.
   The Fair refresh builds the quote readings incrementally, as the feed does (refresh_scalp.py).

36. **The shop's looks and relist (2026-10-17)**: "the relist logic, lets do it where you at most relist once. or
   whatever you recommend so that we don't end up in a situation where we try to relist but say have less than 12 items
   or some other logic that kicks you out of the shop ... i want mesos read and store look to be every 15min. and dont
   have two jobs do it all together in one".
   - **One look every 15 min** (money_swap.STORE_LOOK_S = CASH_LOOK_S = 900): the store looked at (still open, its rows)
     and its mesos read in the same trip to the game (were every 10 min and every 5 min, apart).
   - **Relist, three accounts**: at the hour mark with more than 4 rows sold out, at most once per shop turn (a swap or
     a restart starts a new turn), with any number of listings, never given up for too few. A relist closes the store
     and opens it again on the spot; once is enough to reprice and clear the sold rows, and each one risks the spot.
   - Unchanged: the store look's close at 12 or fewer items for sale across the accounts (decision 30), and a store
     found gone gives up the shop (the no-shop rule decides).
   - The Deviation tab: refreshed every 12 h, the last 24 h (refresh_scalp.DEVIATION_EVERY_H).

37. **The only shop keeps its spot (2026-10-17)**: asked "do you want the 12-or-fewer close removed as well?", the owner:
   "Yes when there is only 1 spot". With three accounts and one shop, the store look never closes the store for 12 or
   fewer items for sale across the accounts (decision 30's close stays when there are two shops or more), and doesn't
   read the store's rows for that count (no scrolling). A store found gone still gives up the shop (the no-shop rule
   decides, the top 18 first). With decision 36 (a relist at most once, never given up for too few), the only shop
   ends only in a swap or a lost store.

38. **Always buy at -4 standard deviations or more below fair (2026-10-17)**: "add in the buy triggers that we always buy
   all items if they are -4 standard deviations or less than fair price". buy_rule.SIGMA_BUY = -4.0: an offer whose
   log10(price / fair) / sigma_log10 (the feed's sigma) is at or below -4 is a buy, whatever the margin, the slot charge,
   the cushion or the 0.80 cap (a scroll offer whole, one NX piece). The item checks stay: the buy list (no time-limited
   items), 10+ known sales, an NX item tradable after a transaction, the mesos we hold. Each buy's record carries
   sd_below and sigma_trigger (bought only by this). Over 2026-10-16/17's 24 h of offers it would have added 69 offers,
   395k mesos, mostly cheap scrolls (the Deviation tab's simulator, "also buy at or below sigma").

39. **Cushion 20% (2026-10-17 evening)**: "i want to increase cushion from 10 to 20%". buy_rule.K_REF = 0.20 (was 0.10,
   decisions 32-33); the slot charges (6,000 / 15,000), the 0.80 cap, MIN_SALES 10 and the -4 sd trigger (decision 38)
   unchanged. The margin rule's ceiling is now 0.97 x 0.92 / 1.2 = 0.744 x fair (under the cap); offers at -4 sd or more
   still buy whatever the cushion.

40. **Work Gloves tracked with their stats (2026-10-17 evening)**: "start tracking Work Gloves 1082000. because they are
   being scrolled and traded at prices that are super important to their stats. so we need to scrape them from now
   on". Equipment isn't hovered (2026-10-11), except shop_reader.HOVER_EQUIPMENT_IDS = {1082000: "Work Gloves"}:
   hovered on every scan, so each listing and sale carries its stats and remaining upgrade slots (a cut-off name that
   could be Work Gloves is hovered too). Tracking only: equipment is still never bought.
41. **0.60 x fair or under is always a buy too (2026-10-17 evening)**: "for the buying logic i also want to add that if
   price/fair is 0.6 or less then you automatically buy the item as well. so if -4 std or 0.6 or less price/fair ratio
   then you auto buy". buy_rule.RATIO_BUY = 0.60 (ratio_buy): an offer at or under 0.60 x fair is a buy whatever the
   margin, the slot charge, the cushion or the cap, as the -4 sd trigger (decision 38); the same item checks stay (the
   buy list, 10+ known sales, NX tradable after a transaction, our mesos). Buy records carry price_to_fair and
   ratio_trigger (bought by the ratio while above the margin rule's limit). Tests: tests/test_buy_rule.py.

42. **Buy orders first, then the no-shop swap (2026-10-18)**: "in these situations, i saw that you initiated the swap
   first. thats wrong if there is a buy order, the scraping accounts always go for buy order first". With no shop, the
   account that would set up shop (decision 31) first waits while any fresh buy order (orders.max_age_s) is open or
   claimed and not done, for the other running accounts (money_swap._orders_waiting, asked between rooms); then the
   top-18 chain from the other running accounts (or the opening with its own stock). Orders that can't be checked: it
   waits too. (Swap 66, 05:27: Brahma started the chain a minute after sending order 528 for Thrifty.)
   Tests: tests/test_three_runners.py.

43. **The pre-shop at 100k (2026-10-18)**: "if you have 100k or less in 3 runner situation, you pre-emptively swap the
   top 18 for rest with the 2 other runners and then any shop space you see while you enter a new room, you go for the
   shop spot instead of scraping. This way we don't end up in a situation where we are just constantly looking for spot
   wasting time". Three runners, no shop, nobody at 50k or short on a deal: the poorest running account at or under
   money_swap.PRESHOP_AT_MESOS (100,000) becomes the pre-shop (the server's money_preshop; one at a time; a stopped one
   doesn't hold the others back), after the buy orders (decision 42): the top-18 start chain from the other running
   accounts with "pre" (it gives back what isn't in the top 18; no step makes it the shop). It scrapes and buys on; in
   every room it enters, the crawl's own look is checked for a free store spot (money_swap.space_check, room_crawler.
   SPACE_CHECK) and a spot goes first: the store opened there (store.ROOM_ONLY: that room's spots), the shop from then;
   all refused: back to the entrance and the room crawled. At 50k or an unpayable deal (after the buy orders) it searches
   for a spot as before, with no second swap ("no second swap but the buy order needs to be processed asap"). No other
   runner: the pre-shop with what it holds. Its chain failed: tried again once the hour between swaps is up. Any shop
   set clears the pre-shop. Owner's choices: keep buying, every room, look for spots even without the swap.
   Tests: tests/test_three_runners.py (43), tests/test_preshop_rooms.py.

44. **Two shops only on the owner's word, and how they end (2026-10-18)**: "two accounts can be both shops when i
   manually say do so"; "by default it should be max shops 1. you never turn it to max shops 2. if i say two shops then
   you do it and set it to 2. but once it goes back to 1 it stays there". The server's max shops (money_maxshops; python
   money_swap.py max-shops 2, only on the owner's word) is 1 by default and drops back to 1 by itself when two shops
   become one. Two shops and the runner at most 50k and at most half the richer shop's mesos: "richer shop closes, swaps
   top 18 with only runner, and only runner takes the shop location of poorer shop" (money_chain with r2_shop: give18
   richer shop -> runner, its store closed first and no handover wait, out of the shops when its step is done; then
   take, the poorer shop's spot): one shop after. Both shops must be running. Two shops with max shops 1: the richer shop
   closes at its hour mark ("Richer shop closes at its hour"). The runner's deals it can't pay with two shops and no
   other runner: to the richer shop that can pay ("Richer shop buys them"), which closes its store, buys and opens again.
   Tests: tests/test_three_runners.py (44).

45. **The three-runner chain in four steps (2026-10-18)**: "say you have 3 accounts and 1 is a shop ... r1 is the one that
   is low mesos or trigger finding a shop ... 1. r2 trades top 18 for rest with r1 2. r2 shop swaps with shop acc 3.
   shop trades top 18 for rest with r1 4. r1 shop swaps with r2"; and "the entire purpose is so that the eventual new
   shop account has all the top 18 items from the other 2 accounts" (the first build had step 1 the wrong way: swap 71
   gave Thrifty's top items to Brahma). central_server.money_chain, one shop (was decision 28's two steps, give18 R2 -> R1
   then take shop -> R1): (1) give18 R2 -> R1: R1 takes the top 18 of R1's and R2's stock by liquidation value and gives
   R2 the rest; (2) take shop -> R2: R2 opens on the shop's spot and holds it, the old shop closes and runs with its
   stock; (3) give18 shop -> R1: R1 takes the top 18 of its and the old shop's stock, gives it the rest; (4) take R2 ->
   R1: R1 opens on that spot with the top 18 of all three, R2 runs again. Each step opens the moment the one before is done; a failed
   step ends the chain. Every give18 ranks its two sides only. The two-shop chain (decision 44) and the one-runner take
   are as before. Tests: tests/test_three_runners.py.

46. **Lesser scrolls their own slot charge, 3,000 (2026-10-18)**: "lets set it so we split lesser scrolls out as another
   slot hour price. and give it 3k instead of the 6k everything else has ... update everything including deviations tab
   to factor that in". buy_rule.A_SCROLL_LESSER = 3,000 a unit of a Lesser stat scroll (by its game name, the buyer's by
   item id: a listing's name can be cut short; a name not known: the 6,000); Greater and Intermediate scrolls stay at
   A_SCROLL_UNIT 6,000, NX pieces at A_PIECE 15,000. From our 3 stores' sales, all history (research/optimize/
   slot_charge_by_grade.py): a Lesser unit holds a slot 1.4-1.8 h, Greater 2.8-3.1 h, Intermediate 3.1-3.9 h. The
   Deviation tab marks Lesser offers (column "lesser") and its simulator has a Lesser slot charge of its own.
   Tests: tests/test_buy_rule.py.

47. **The -4 sd buy also needs 0.80 x fair; the ratio buy at 0.70 (2026-11-15)**: "you must buy if -4 std should be -4std
   AND atleast 0.8 or less of fair" and "you must buy if 0.7 or less of fair instead of the 0.6"; asked 0.8 or 0.85, the
   owner: "0.8 of fair". buy_rule.SIGMA_BUY_MAX_RATIO = 0.80: decision 38's trigger now needs -4 sd or more below fair AND
   a price at or under 0.80 x fair (a tight-sigma item at -4 sd but 0.83 x fair is no longer a must-buy). Decision 41's
   RATIO_BUY 0.60 -> 0.70. The Deviation tab shows both and has a "... and at or under x fair" what-if box.
   Tests: tests/test_buy_rule.py.

48. **Sigma by the item only, both sides (2026-11-15)**: asked why Pet Equip Speed Scroll: Greater showed a sigma of 1.2%,
   the owner: "std should be by item only. and it should look at both sides". fair_simple sigma = half the gap between
   the 84th and 16th percentiles of the item's misses (fair just before a sale - the sale) over its last 50 sales, smoothed
   as before; the group's (the same, mesos-weighted, 3 days) only for an item with under 10 sales (MIN_ITEM_SALES =
   buy_rule.MIN_SALES: never a -4 sd buy). Was: (n x the item's 84th percentile miss + 100 x the group's) / (n + 100):
   one-sided (it measured how far sales fall below fair, so a fair lagging a rising price drove it to ~0: that scroll
   sat at the 0.005 floor, its real spread 17-30%), and 2/3 the group's, led by the dear, tightly traded scrolls (~4%).
   On the 405 traded items now: median sigma 4.5% -> 11.9% (stat scrolls 4.4% -> 6.0%, NX 4.5% -> 14.3%); 375 wider,
   30 narrower; that scroll 4.3% -> 26.8%. Tests: tests/test_sigma_item.py.

49. **Fair price: A's weight by group, NX 0.8, stat scrolls 0.5 (2026-11-15)**: after the Pet Equip Speed Scroll:
   Greater dip (one ask at 2,000, 0.22 x fair, was the "cheapest 10%" of 7-9 live asks for ~2 h and set 60% of the raw
   fair), the owner first asked for "0.5 S where S is the middle price of the last 30 sales. and 0.5 A"; tested on the
   last 3 days' sales it left scrolls the same and NX worse (typical miss 7.61% -> 8.41%), so: "for scrolls and nx you
   split the formulation up. see what percent of S or A is best for each with A being bottom 10% of quotes. and lets
   keep 20 sales"; from the sweep (A's weight 0-1 by 0.1), "NX 80% A, scrolls 50%". fair_simple.ASK_W_GROUP; other
   items keep 0.6. NX: typical miss mesos-weighted 7.61% -> 6.76%, each sale equal 6.47% -> 6.37%, the middle sale over
   fair +3.70% -> +1.44%. Scrolls: 2.54% -> 2.50% and 4.89% -> 4.85% (flat across weights). Not changed: S (the
   last 20 sales), A (the 10th percentile ask, which in a book of under 10 asks is the cheapest one), the trend
   smoother. Tests: tests/test_fair_mix.py.

50. **The sigma buy trigger at -3 sd (2026-11-15)**: "lets set buy trigger to be sigma -3 and 0.8 or better. instead of
   -4" and "update everything deviations tab and everything with that". buy_rule.SIGMA_BUY -4.0 -> -3.0; still needs
   the price at or under SIGMA_BUY_MAX_RATIO 0.80 x fair (decision 47); the 0.70 x fair ratio trigger as before. The
   sigma is the item's own, both sides (decision 48). The Deviation tab's rule line and its "Also buy at or below σ"
   box start from -3. Tests: tests/test_buy_rule.py.

51. **The buy triggers: -4 sd with 0.80 x fair, and 0.65 x fair (2026-11-16)**: "lets update the deviations tab to -4 and
   0.8 or less AND 0.65 or less. and that is also buy trigger." buy_rule.SIGMA_BUY -3.0 -> -4.0 (still with
   SIGMA_BUY_MAX_RATIO 0.80); RATIO_BUY 0.70 -> 0.65. Either one is a buy, as before. The Deviation tab's rule line and
   its boxes start from these. Every scraping PC needs `git pull` and a restart. Tests: tests/test_buy_rule.py.

52. **Sell at fair, rounded down, no discount (2026-11-16)**: "also for deviation, lets set it so selling is sold at fair
   rounded down to the 999 ending logic. for profit. we are no longer going to sell at a discount." store.sell_price is
   now fair rounded DOWN to 3 leading digits then 9s (buy_rule.store_price: 47,682 -> 47,599; 188,600 -> 187,999; was
   the closest such price, up as well): no location factor (was the room table's, 0.93-1.23), no 5% list discount, no
   LP factors. The buy rule's margin counts the same price (SAVED loc 0.92 -> 1.0), which raises its limits (the 0.80 x
   fair cap stays); the Deviation tab, the feed (strategy.SELL_LOC 0.94 -> 1.0) and mesos_filter's default loc follow.
   Every scraping and store PC needs `git pull` and a restart. Tests: test_buy_rule, test_store_plan.

53. **The sigma trigger: -4 sd with 0.75 x fair (2026-11-17)**: "for deviations tab, it should now be -4std and 0.75".
   buy_rule.SIGMA_BUY_MAX_RATIO 0.80 -> 0.75 (SIGMA_BUY stays -4.0); RATIO_BUY 0.65 unchanged (read as the sigma
   trigger's pair, as in decision 51's "-4 and 0.8 or less"). Either trigger is a buy, as before. The Deviation tab's
   rule line and boxes start from these. Every scraping PC needs `git pull` and a restart. Tests: tests/test_buy_rule.py.

54. **The Deviation tab's S-curve, way to buy 4 (2026-11-19)**: "this is a very good fit. please add this into the
   maplemarket repo as the fourth filter for deviations ... and save the logics and steps of what to do with data to
   get it refit". Bid ÷ fair = floor + (0.75 − floor) ÷ (1 + (half-way ÷ fair)^steepness): ceiling 0.75 for both kinds
   ("ceiling is same for everyone at 0.75x"), floors at or under each kind's lowest 1% point (stackable 0.25,
   non-stackable 0.50), half-way and steepness the mesos-weighted 1% quantile fit ("the entire curve is to optimize
   mesoweighed 1% curve minimal deviation") over the items we trade: stackable 20,000 / 0.93, non-stackable 78,800 /
   0.67 (2026-11-11 to 11-19 data). A page filter, opening unticked: the buyers are unchanged. The why, the data and
   the refit steps: research/optimize/DEVIATION_SCURVE.md; the fit: research/optimize/fit_bid_scurve.py.

55. **The Deviation tab: only the S-curve, and a Refit button (2026-11-19)**: "for deviations tab i want you to retire the
   3 other filter. just keep the fourth one. and have it active. and have a button i can click for it to refit all those
   parameters." The margin rule, the σ trigger and the × fair trigger are off the tab (the live buyer, buy_rule.py, is
   unchanged and still shown as Live limit / Live buys); the S-curve always applies, with the website's fitted numbers.
   Refit: the page asks the website, the refit PC (research/optimize/refit_watch.py) fits on the newest data and uploads
   the numbers (research/optimize/DEVIATION_SCURVE.md, "The Refit button").

56. **The live buy rule is the S-curve (2026-11-19)**: "now i want you to adjust the live buyers logic to this S curve
   trigger exactly". buy_rule.USE_S_CURVE: a unit is a buy at or under fair x (floor + (0.75 − floor) ÷ (1 + (half-way ÷
   fair)^steepness)), stackable 0.25 / 20,000 / 0.93, non-stackable 0.50 / 78,800 / 0.67 (buy_rule.S_CURVE, the
   Deviation tab's fit): replaces the margin rule (slot charges, K_REF, CAP), the -4 sd trigger and the 0.65 x fair
   trigger (kept in buy_rule.py behind the switch). The item checks stay (the buy list, 10+ known sales, NX tradable after
   a transaction, our mesos); a stat scroll's whole offer, an NX piece one. The tab's Refit changes the website's numbers;
   the buyer's change at the owner's request. Every scraping PC needs `git pull` and a restart. Tests:
   tests/test_buy_s_curve.py (tests/test_buy_rule.py: the old rule, switched off).

57. **A stackable's minimum fair: 10,000 (2026-11-26)**: "i think we should add it in the logic that for stackables the
   minimum is 10k. and nonstackables is 40k which is what it already is." buy_rule.STACK_MIN_FAIR: a stackable under
   10,000 fair is never a buy, whatever its price (buy_rule.is_buy, limit_price; the money account declines such an order
   before the trip). A piece's minimum stays the buyer's 40,000 (buyer.PIECE_MIN_FAIR, 2026-11-25). Why: under 10k the
   rule made about 19 shop visits a day for 74k at our list, single units all, each visit closing our store for 1.7
   minutes (research/optimize/stackable_floor/README.md). Items bought to sell to an NPC keep their own rule. The
   Deviation tab's buys keep to both minimums (meta live_min). Every PC needs `git pull` and a restart. Tests:
   tests/test_buy_s_curve.py.

58. **Bought to sell to an NPC: a lot must bring 10,000 (2026-11-26)**: "ok so for npc buy triggers lets increase it
   from 2k to 10k minimum." buyer.NPC_MIN_PROFIT: an offer of an item we don't trade is a buy when it is at least 25%
   under its NPC price (NPC_CEILING, as before) and its units bring 10,000 or more at the NPC over their cost
   (buyer.npc_buy; the money account checks an order the same way before the trip). It replaces the S-curve on the
   lot's NPC value fitted to about 2,000 an order (2026-11-25: 0, 3,342, 4.15), which a 10,000 minimum leaves nothing to
   decide. Why: a trip closes our store for 1.7 to 3.5 minutes, 3,400 to 7,000 of its sales
   (research/optimize/stackable_floor/README.md). The 3 real NPC orders of 2026-11-26 brought 3,400 to 6,000 each: none
   would be sent now. The trip to the NPC at 25,000 held is unchanged. Every PC needs `git pull` and a restart. Tests:
   tests/test_npc_buying.py.

59. **The S-curve buys the cheapest 1.5% of the mesos (2026-11-27)**: "i feel like we have more mesos than inventory and im
   not sure if we are too selective", then "1.5% both" (stackable and non-stackable). buy_rule.S_CURVE refitted at 1.5%
   on 2026-11-11 to 11-27 (research/optimize/scurve_share_compare.py; fit_bid_scurve.SHARE 0.015, so the tab's Refit
   fits 1.5% too): stackable (0.20, 12,600, 1.50), non-stackable (0.50, 147,000, 2.37), ceiling 0.80. Was the 1% fit
   (0.20, 21,000, 0.96), (0.50, 318,700, 1.35), which the 1% refit on the new data left the same. Replay of 15.7 days:
   stackable 10.5 -> 24.6 buys a day, +9.42M -> +12.16M; non-stackable 4.1 -> 8.3, +5.58M -> +8.35M, losing buys 4 -> 14
   (0.28M). 2% would add +2.9M more for 18 more losing buys and a step-shaped non-stackable curve. Equipment unchanged
   (equip_feed.CURVE, the 2% fit of 2026-11-21). Every PC needs `git pull` and a restart; the website's Deviation tab
   shows its own fitted numbers until its next Refit or deploy. Tests: tests/test_buy_s_curve.py.

60. **The equipment S-curve: the cheapest 2.5%, floor 0.20 (2026-11-27)**: "lets refit for equipments 2.5% with floor
   0.2", then "yes implement the 2.5% floor 0.2 fit and push it everywhere including the website and the runners now".
   equip_feed.CURVE (and the Equipment tab's FITTED) = 0.20 + 0.55 / (1 + (971,269 / fair used)^1.47), ceiling 0.75; was
   the cheapest 2% on a 0.25 floor (1,097,637, 1.90; 2026-11-21). Fitted on 11-15 to 11-27 (research/optimize/
   scurve_share_compare.py --part equip --floor 0.20): bid 0.22 x fair at 100k, 0.28 at 300k, 0.48 at 1m, 0.66 at 3m
   (live: 0.26, 0.29, 0.48, 0.69); replay of 9.5 days (research/equip_scrolled/assess_2026-11-26/eq_q.py): 31 buys
   for +9.75M (live 39, +10.02M; 4% floor 0.20 would be 56, +13.18M), the same one losing buy. Every PC needs `git pull`
   and a restart; the website's refresh code and Equipment page were updated the same day.

61. **The Deviation S-curve: the cheapest 2% (2026-11-27, replaces 59's 1.5%)**: "ok what we will do is stackable and
   non-stackable keep same floor and ceiling but instead of the 1.5% fit we will run the 2% fit." buy_rule.S_CURVE
   stackable (0.20, 9,700, 1.91), non-stackable (0.50, 126,800, 3.96), ceiling 0.80; fit_bid_scurve.SHARE 0.02. Replay of
   15.7 days: stackable 40.7 buys a day, 1.96M a day, +14.22M, 21 losing (0.08M); non-stackable 10.2, 2.11M, +9.20M, 18
   losing (0.44M) (1.5%: 24.6, +12.16M; 8.3, +8.35M). About 4.1M a day at these rates against ~3.3M mesos held: mesos,
   and how fast the store sells, become the limit. Floors 0.30 / 0.60 and 0.55 were tried and not taken
   (research/optimize/DEVIATION_SCURVE.md). Every PC needs `git pull` and a restart. Tests: tests/test_buy_s_curve.py.

62. **Every buy S-curve: the cheapest 2%, fitted under a 0.80 cap (2026-11-27, replaces 60 and 61)**: "assume that i will
   never buy an item unless price/fair is 0.8 or less", then "i like the fit of C: fit with the cap in the fit. at 2%.
   please update all the buy trigger codes and website and everything with that new fit". The bid is min(0.80, S) x fair,
   S = floor + (top - floor) / (1 + (half-way / fair)^steepness), all four fitted per kind for the capped curve itself (the
   mesos-weighted pinball loss of min(0.80, S) at 2%, every lot of the kind; research/optimize/scurve_cap_fit.py). Of the
   three ways tried, fitting freely then capping fit worse, and dropping the lots over 0.8 then fitting bid near 0 (the
   cheapest 2% of what's left are the deepest bargains). buy_rule: S_CEILING 0.80 (the cap), S_CURVE stackable (0.28,
   10,900, 1.62), non-stackable (0.74, 587,300, 2.44), S_TOP 0.81 / 0.88; equip_feed.CURVE (0.28, top 1.06, 3,578,400,
   1.63, cap 0.80). Bid / fair: stackable 0.53 at 10k, 0.75 at 40k, 0.80 from 100k; non-stackable 0.74 to 300k, 0.80 from
   500k; equipment 0.28 to 300k, 0.37 at 1m, 0.61 at 3m, 0.80 from ~5m. Replay: stackable 532 buys, +14.10M (2% before:
   558, +14.22M); non-stackable 351, +12.70M (135, +9.20M), the same 0.44M lost; equipment 41, +8.52M (2.5% on 0.20: 31,
   +9.75M). The Deviation tab's Refit (fit_bid_scurve.fit_capped, SHARE 0.02) fits the same way under the page's cap;
   both tab pages show each kind's top and the cap. Every PC needs `git pull` and a restart. Tests: tests/test_buy_s_curve.py,
   equip_feed.self_check.
63. **Equipment: a demand discount on the fair and on the cheapest other listing (2026-11-28)**: "i feel like equipments
   don't sell as fast as scrolls and nx ... the fair pricing of equipments need to be improved so that these slow selling
   ones are fair less"; "i also want to undercut rivals. can you do the discount to fair applied to discount to cheapest
   other listing when you do factor in cheapest other listing"; "i really don't want to hold inventory". equip_feed.price:
   fair, the cheapest other listing and the cheapest unsold copy each x (1 - 0.14 / sqrt(1 + identical sales in the last
   3 days)): -14% with none, -10% with 1, -7% with 3, -3% at the table's 20 (DEMAND_K, DEMAND_D); the bid, the 40k floor,
   the list price and the 24 h reprice all take them so. From 45,967 sales (research/equip_scrolled/assess_2026-11-28):
   a group's middle sale against its fair is 0.86 with no sale in 3 days, 0.90, 0.92, 0.94 at 3-5, 0.97 at 12-29, 1.00 at
   30+; out of sample 0.99-1.02 of the discounted fair at every count. Our 30 matched buys replayed: 27 still bought, not
   Dark Shadow (under the floor) nor Steel Slain (over the bid), 186 of 555 equipment relistings. Known cost: price doesn't
   speed an equipment sale in the market data (day-1 10-14% from 0.6 to 1.05 of fair), and the busiest groups sit ~2% low.
   The Equipment tab still shows the fair before the discount. Tests: equip_feed.self_check.

*Decisions 64-69 were taken in commits after 63 and written here on 2026-11-29 (the pricing and buy-trigger audit found
this file behind the live code); each cites the commit that carries the owner's words.*

64. **The fair price as it is computed (2026-11-19, 2026-11-24; replaces 5's smoothing 0.10 and 49's ask weights)**: raw
   = 0.8 S + 0.2 A for every item; S the weighted median of the item's sales (a sale weighing half as much as the one H
   sales newer, H = max(5, a tenth of the last 24 h's sales); 20+ sales); A the 10th percentile of its asks read in the
   last 6 h (3+ asks); smoothed with ALPHA 0.25, jumping straight to raw when raw is 50%+ from the expected fair; sigma the
   item's own (half the 16th-84th percentile gap of its last 50 misses). research/lean/fairmodel.py, FAIR_MODEL in
   research/lean/fair.py.
65. **Our store's price (2026-11-25 a6fb548, 2026-11-27 868c919; replaces 52's "at fair")**: 2% under fair
   (buy_rule.LIST_AT 0.98), rounded down to 3 leading digits then 9s; the expected profit of a buy is counted at that
   price after the fee (7255e9c).
66. **A new NX item (2026-11-25 1686fec)**: its fair is cut by half at first sight, the cut halving every 12 hours; NX only,
   not stars or bullets (6b753c1, 2026-11-28).
67. **The least fair worth a trip (2026-11-26 d1cfaf9, 2026-11-28 07acf7e)**: a stackable 10,000 (buy_rule.STACK_MIN_FAIR),
   an NX piece or a star set 40,000 (buy_rule.PIECE_MIN_FAIR), equipment 60,000 on our list fair (equip_feed.MIN_FAIR;
   replaces 63's 40k).
68. **Equipment buy rule (2026-11-28 e6c787b, df858f9; replaces 62's equipment curve and 63's discounts on the buy side)**:
   base = min(our list fair, the cheapest identical copy listed in the last 3 days and not sold) x N / (N + 2), N the
   identical sales by other sellers each weighing 0.5 ^ (age in days / 4); bid = min(0.80, S(base)) x base, S fitted at
   the cheapest 2% under the cap (0.3001 / 0.8444 / 419,784 / 4.932). 63's demand discount stays on the list side
   (store.equip_fair). The scroll and NX curves stay 62's.
69. **Trade scope and tradability (2026-11-29 d122b28, ff2067f)**: "we trade stat scrolls 10k or higher, nx 40k or higher
   and equips 60k or higher and stars"; never anything untradable or time-limited: every pet and dated item counts as
   time-limited (out of trade_items.buy_ids), a copy whose shop packet carries an expiry date is skipped, and an item the
   game refuses to list is labelled untradable for every PC (nx_trade.refused) and never listed by our store again.
70. **A channel's staleness, one rule (2026-11-29; channel_age.py)**: "most stale channel displayed on pc should
   reconcile with how our channel staleness is chosen for most stale for next scraper". The PCs tab's stalest and
   median channel use the scrapers' rule (a channel is as stale as its 3rd-stalest room, or a room left 20 min behind;
   a room is fresh after a finished visit that read 75% of its shops), no longer the stalest room's last 100% read. A
   visit that saw no shops is a read only when it finished completely: one cut short (channel 20 room 15, 0 of ~18
   seen) left the room taken as read for 7.5 h.
71. **Seven Etc items traded (2026-11-30 23cee80; adds to 69's scope)**: "the items are: Mushmom Spore, Ancient Scroll,
   Scroll Crafting Catalyst, Armor Crafting Catalyst, Flaming Feather, Two-Handed Weapon Crafting Catalyst, One-Handed
   Weapon Crafting Catalyst. So only those items are traded and included, everything else isn't" (trade_items.ETC_IDS).
   Bought on their own S-curve, "the one we just fitted for ETC items 2% one" (buy_rule.S_CURVE_ETC: 0.6812 / 0.8061 /
   28,698 / 2.992 under the 0.80 cap; fitted by HOME-2 on the website's per-item history of the 122 stackable Etc items
   with 10+ sales, 11-11 to 11-30, not by a script in the repo), at a stackable's minimum fair of 10,000; sent as buy
   orders and shown on the Deviation tab as kind Etc. The fair model's groups and the scroll / NX refit leave them out.
   The store's slots go in three tiers, each by mesos back: "nx and scrolls first if there nx and scrolls to sell, then
   equipments, stars/bullets and etc are the second group. and of course third group is items originally bought to sell
   to npc but if fair is higher than npc price and you have a space then list it" (built as: an NPC buy is listed only
   when its list price less the 3% fee is over the NPC price). Held Use and Set-up items that aren't stat scrolls:
   "Second tier, as built" (the owner's answer to HOME-2).
72. **Top speed for big orders; the most profitable first with company (2026-12-01)**: "i want a timing set where it is the
   99.9 percentile human speed as our top speed. and i want to have it where if the expected profit of any single buy
   order is 200k or higher, to use that top speed instead" (the normal trip pace stays the top 10%'s, 2026-11-30). Built
   as buyer.TOP_PROFIT = 200,000: a batch with such an order runs its whole trip, our store's close included, at
   shop_reader.TOP_PACE = 0.7 of the top 10%'s person-bound times (people's speeds about lognormal, sigma ~0.2: the
   fastest 0.1% are exp(-0.2 x 1.81) = 0.70 of the fastest 10%), no calm pauses, until the buying is done. The game's own
   limits are not scaled: a press held 80-130 ms, the Up taps' timing after arriving, every wait for the game. And "if
   there is another player in the shop you go for the highest profit item first": room_crawler.next_order, by expected
   profit while anyone else is in the shop or that isn't known (the list turned back up a page if need be); alone, by
   the list's order as before.
73. **Three buyer tweaks (2026-12-01)**: (1) "when we are in shop the mouse goes to the scroll bar even when the item to
   buy is on the first page ... just directly buy": the first buy on the list's first page by the server's list goes
   straight to its row (room_crawler.buy_in_shop); the scrollbar only for a page turn or a row to read. (2) "lets try
   to find a shop spot in rooms 1-6 portal spot as top priority. so it used to be room 1 to 7, lets make it just 1 to 6
   now" (store.DOOR_ROOMS). (3) The store's order "equip+stars, nx, scrolls, etc": the Etc items and other stackables
   after the stat scrolls, not among them (store.plan's last sort; the choice of the slots unchanged).
74. **The store lists at 1% under fair (2026-12-01)**: "ok lets update our selling logic it is now 1% discount rounded
   down 3 digits + 999s". buy_rule.LIST_AT 0.99 (was 0.98, decision of 2026-11-25); the rounding as before (three
   leading digits, then 9s, always down). Why: asked whether the 2% buys much speed ("2% discount is HUGE in terms of
   speed of sale. almost 2x faster is that correct?"), 2.06 million single-unit rows of the traded items, 2026-11-11
   to 12-01, by price / fair in 1% steps (the share already sold when the shop was first read): a row at 0.98-0.99
   sells as fast as one at 0.97-0.98 (middle hours: scrolls 1.9 against 1.8, NX 1.8 against 1.7, Etc 1.6 against 1.8);
   just under fair NX takes 2.7 h; right over fair every kind falls off (2.4 h scrolls and Etc, 3.9 h NX). The
   expected profit of a buy and the Deviation tab's list price follow LIST_AT; the bids stay on fair.
75. **One fair formula for every item, the champion (2026-12-01)**: "i want equipment and nx and scrolls and etc to all
   have the exact same fair price formula ... as simple as possible and consistent across all items"; "lets save this as
   the fair pricing current champion". fair = 0.5 x S + 0.5 x A (log prices) when 1+ ask, else S; S the weighted middle
   of the last max(6 H, 20) sales, half weight every H sales back, H = max(5, a tenth of the day's sales), 3+ sales; A
   the 10th percentile of the asks up now (latest reading in 6 h), the priced copy or listing left out, held within
   S / 1.5 .. S x 1.5. Equipment copies by their identical copies. No smoothing, no +5% thin book, no demand discount,
   cheapest-ask cap, unsold-copy cap or seller exclusion. Every sale 11-11 to 12-01 by mesos: 11.02% against live's
   11.27%, better in every kind (research/fairprice/unified). The Fair tab (research/lean/fairmodel.py, fair.VERSION 4)
   and the equipment table (equip_feed.price, research/lean/equip.py) run it.
76. **The buy rule N / (N + A) - C (2026-12-01; replaces 56's S-curves, 57's least fairs, 62, 68 and 71's Etc curve)**:
   "Yes, build it" (research/equip_scrolled/assess_2026-11-30_scurve/FINAL_APPROACH.md). A lot of u units at p each is a
   buy when u x (0.80 x fair x N / (N + A) - p) >= C; N the item's sales each weighing half every 4 days (the feed's n4;
   equipment: the identical copies'); A scrolls 30, NX 4, Etc 0, equipment 5 (what 3 offers in 4 at least brought back,
   the 25th percentile); C one account 6,000 / 2,000 / 4,000 / 8,000, two accounts 4,000 / 250 / 1,000 / 4,000 (the
   fewest buy trips keeping 95% of the most gained, each kind scored beside the others' picks; buy_rule.ACCOUNTS picks the
   set, 1 now). No least fair. The store lists every kind at 0.99 x fair (74), equipment too with no 24 h cut ("Yes,
   same for all"), and a store holding more than its slots lists the most profit an hour on the shelf first
   (buy_rule.SALE_HOURS, the 50/50 sale-time estimate). Replay 11-11 to 11-27: one account 45 trips a day, +45.16M; two
   accounts 84, +51.36M; the S-curves 55, +33.58M. Refresh: FINAL_APPROACH.md section 4 (pull the data, A, sale time, C).
77. **The fair's asks counted in full from 0.2x to 5x the sales, the +-50% hold gone (2026-12-01; changes 75)**: "it was the
   gloves for accuracy scroll ... that item's asks was a bimodal thing where people were trying to scam for gloves for attack
   60%. but this chocolate fondue scepter asks were just all strictly higher"; "yes build it and have it replace the 50%
   filter. lets actually do .2x to 5x for the fully allowed range". A (the 10th-percentile ask) is counted in full when
   within S / 5 .. S x 5, and ignored outside (fair = S); before, it was held within S / 1.5 .. S x 1.5, so a scam listing
   at 12x still lifted the fair 22% and a real move was capped at the same 22%. Every sale 11-11 to 12-01 by mesos 10.97% ->
   10.95% (NX 6.71 -> 6.68%, equipment 15.90 -> 15.84%, stat scrolls 9.90 -> 9.91%); sale by sale more moved farther than
   closer (the hold caught many 1.5-5x overpriced listings); Gloves Accuracy Scroll: Intermediate 135k -> 110k (it sells
   ~103k), Soft Chocolate Fondue Scepter 12.3M -> 14.0M (research/fairprice/unified/score_far.py). fairmodel.ASK_FAR,
   fair_simple.ASK_FAR, equip_feed.ASK_FAR (research/lean/equip.py); fair.VERSION 5 (every line drawn again).
78. **75, 76 and 77 taken back: the S-curve buy rule and the fairs as they were before (2026-12-02)**: "please revert the
   entire S-Curve/Fair Price logic upgrade which got implement to the N / N+A -C logic back to right what it was before",
   after Brahma bought a Brown Skullcap at 15k on a 250k fair (its 100-300k sales were mesos transfers: one seller's
   identical copies sold together; its asks 150-450). The code of 262c0b3, 2e829d2, b709660, d975a3c and 8b92be2 reverted:
   decisions 56-74 stand again as they were at 84d7d03 (the S-curves, the least fairs, the Fair tab's 0.8 S + 0.2 A with
   3+ asks held within S / 1.5 .. S x 1.5 and its smoothing, fair.VERSION 3, the equipment table's own fair with its
   demand discount and caps, the 24 h equipment cut); the store still lists at 0.99 x fair (74). The research
   (research/equip_scrolled/assess_2026-11-30_scurve, research/fairprice/unified) is kept.
79. **The store lists at 2% under fair again (2026-12-03)**: "make selling to be .98*fair", after the trend study
   (research/trend_sell/README.md): since noon on 2026-12-01 a listing sells about 2.5 times slower market-wide, and 1%
   of price is 13-15% of speed. buy_rule.LIST_AT 0.98 (was 0.99, decision 74); the rounding as before. The expected
   profit of a buy and the Deviation tab's list price follow LIST_AT; the bids stay on fair.
80. **The store lists at 2.5% under fair (2026-12-03)**: "lets set sell price to be .975 x fair rounded down", after the 1-2 h
   price forecast came out too weak to price by (R2 0.15-0.18 against the fair standing still, research/trend_sell/
   README.md). buy_rule.LIST_AT 0.975 (was 0.98, decision 79, for a few hours); the rounding as before. The expected
   profit of a buy and the Deviation tab's list price follow LIST_AT; the bids stay on fair.
81. **Every offer must bring 15,000 at our list, and an NPC lot 15,000 at the NPC (2026-12-03)**: "i feel like we buy too
   many scrolls. do you think we should make a filter where instead of say 10k fair value scroll min, make it so its like
   10k profit minimum or even 15k profit"; "ok add the 15k scroll minimum and also add it for npc trips too. need 15k
   min"; then "no i want it for all items effectively 15k profit min. so including nx, equip, etc, use everything".
   buy_rule.MIN_PROFIT 15,000: an offer is a buy only when the units we'd buy bring that much at our list (list_profit,
   the fee taken; buy_rule.lot_pays): a stat scroll's or an Etc item's whole offer, an NX piece, a star set, an equipment
   copy (its table's sell price as the fair), on top of each kind's least fair (57); the scraper's trigger, the buyer's
   check of an order before its trip and the Buyers tab's market edge alike. buyer.NPC_MIN_PROFIT 10,000 -> 15,000 (a lot
   bought to sell to an NPC). The buy orders of 2026-11-27 to 12-04, both accounts (954 orders, 806 trips): 253 were under
   15,000 (stat scrolls 215, Etc 19, NX 12, equipment 4, NPC 3); without them 29 fewer trips a day (25%) for 281k a day,
   3.0% of all the expected profit (the scrolls alone: 25 fewer, 2.6%). Scroll lots under it sold slowest: 1-2k realized
   per slot-hour against 12-86k for 20k+ lots.
82. **The S-curves' cap is 0.80 x our list price (2026-12-04)**: "can you see the S curve 0.8 limit is based on fair or our
   listed price which is .975*fair? i want to make it .8*.975*fair". It was 0.80 x fair. buy_rule.S_CAP_OF_LIST 0.80 and
   S_CEILING = 0.80 x LIST_AT (0.78 x fair at 0.975), for the stat scrolls', NX pieces' and Etc items' curves; the
   equipment rule's cap (equip_feed.CURVE "cap", on its base) is the same number. The curves themselves are unchanged
   (refitted under it in decision 83). The Deviation tab follows.
83. **The S-curves refitted on all the data, and the equipment rule's curve, demand cut and chance (2026-12-04)**: "the 0.78
   cap with the all-data refit is what looks like it makes the most sense", then for equipment "3%, N/(N+2), K 0.08"
   (after "i feel like we are too selective"). research/scurve_refit (refit14.py, equip_shares.py, demand_cut*.py, the
   charts scurves_refit.png and equip_shares.png):
   - stat scrolls, NX pieces, Etc items: the 2% fit under the 0.78 cap on 11-10 to 12-03 (S kept a real S: floor 0..cap,
     top under 1.2, steepness 0.3..8). buy_rule.S_CURVE stackable (0.0, 1,453, 0.5485) top 0.802; not stackable
     (0.7352, 766,961, 8.0) top 1.2; S_CURVE_ETC (0.7156, 69,004, 8.0) top 1.2. Bids x fair at 10k / 100k / 1M: scrolls
     0.60 / 0.73 / 0.78 (were 0.53 / 0.80 / 0.80, buying 2.7% of the mesos against 2%); NX 0.74 to ~700k then 0.78; Etc
     0.72 to ~60k then 0.78.
   - equipment: equip_feed.CURVE the cheapest 3% under the 0.78 cap, 0.4303 / 0.8858 / 408,123 / 3.3806 (was the 2% fit,
     0.3001 / 0.8444 / 419,784 / 4.932); the chance stays N / (N + 2) (N / (N + 1): about the same profit, more losers
     and never-resold); DEMAND_K 0.08 (was 0.14: the cut fair each group's middle sale meets, 1.89% off against 4.12%
     on later days; a fair term in it gained nothing). Replay of 16.2 days: 139 buys, +24.2M at our list, no losing
     buy, 6 never resold (0.48M paid), 22 slots at most; the curve before 95 buys, +20.7M, 0, 3.
84. **The store's slots by liquidation value again, whatever the tab (2026-12-04)**: "by liquidation value", after the
   fullest tab first (2026-12-03, cff8397: "prioritize the slot tab that is most full when you list ... like brahma would
   be nx and counterfeits would be use") filled Counterfeits' 12 slots with Use scrolls bringing 7k-12k each and left out
   its Work Gloves (705k worth, paid 330k), Shinkita (570k, 175k), 6 One-Handed Weapon Crafting Catalysts (214k, 24k) and
   Emerald Earrings (179k, 30k): about 1M of profit against 270k listed. store.plan picks the slots by the mesos they
   bring back if all sell, the most first (the one-tier rule of 2026-12-02), every tab alike; listing past a tab's first
   page (cff8397) stays.
85. **A nearly full 30-slot tab goes first in the store (2026-12-04)**: "nx doesn't actually even count in most slots.
   its just use equip etc. because those have a real limit", then "build the nearly-full threshold one". The store still
   picks its slots by liquidation value (84), except that a tab with a real limit (Equip, Use, Set-up, Etc: 30 slots
   each) holding 24 or more items gets the slots first, its dearest first (store.LIMITED_TABS, NEARLY_FULL). NX's Cash
   and Deco tabs (150 and 300 slots) never count. A tab with room left no longer pushes out dearer items (84's case:
   Counterfeits' 12 slots filled with 7k-12k scrolls).
86. **A third buyer/seller account, Illusionists, in shop sell only mode with what Counterfeits traded it (2026-12-04)**:
   "list the shop with all the items i traded from counterfeits buyer seller account to this one. and record it that its
   been transfered. and this is now known as mini-6.1-buyer. and you should update the website buyer tab to reflect we
   have 3 buyer accounts now". Illusionists is mini-6's display :6 (machine mini-6-1-buyer, "mini-6.1-buyer" on the PCs
   tab: central_server.PC_NAMES), on the home line, built from nothing; Brahma, Counterfeits and Illusionists are the
   three. Its config: "trade_account": "Illusionists", "store_slots": 12, "store_name": "Cheap", "shop_sell_only": true
   (owner: "Sell only for now"); it is one of our own stores (trade_items.OUR_SELLERS, store.NAME_TAGS). The owner traded
   it 8 items of Counterfeits' (14 units; owner: "its not 10 items its just 8, the non-nx ones": The Green Relaxer and
   Snail were Illusionists' own, Counterfeits still holds its pair, HOME-2's packet read); it listed 7 at 0.975 x fair in channel 35 room 5 at its first start (The
   Green Relaxer and Snail have no fair in the feed, Blue Calaf no price for its copy). buyers.TRANSFERS records the
   hand-over: on the Buyers tab Counterfeits holds them no more and Illusionists has them at what Counterfeits paid, so
   its sales count their real profit.
   Then (owner, 2026-12-04): "also add for tammyfurke illusionist, they can't trade nx until i say so. so similar like
   counterfeits": "hold_kinds": ["NX"] in its config, as Counterfeits' (no NX buy order routed to it until the owner
   releases it); "we will be moving the pc that controls this to home-2 remote session's pc": mini-6 :6 signed out
   (runner, keeper, game, sandbox and its buyer report timer stopped). The PC that runs Illusionists next needs the same
   keys in its config: trade_account Illusionists, store_slots 12, store_name Cheap, shop_sell_only true, hold_kinds
   ["NX"], money_account true, buy_live true, scrape_only false, vpn_netns false; and a buyer report timer of its own.
87. **Every buy order at top speed, and the trip's dead time cut (2026-12-04)**: "assess the entire buy order time line
   ... i want it to be done as fast as what is reasonably humanly possible. with some human variance. we have been losing
   alot of orders due to our speed. namely the 1169 example"; then "All code changes". Measured on Brahma's 128 trips
   since 12-02 (research/buy_speed): a scraper's sighting to our buy click 19.0 s median (22.8 s 90th pct), 17.0 s at top
   speed. Now: buyer.TOP_PROFIT 0 (every trip at shop_reader.TOP_PACE, no calm pauses in the shop; central_server's
   HIGH_PROFIT routing stays at 100k); the pricing feed pulled in the background, not inside an order's claim (~0.5 s
   before the store's close); a buy trip's store-close sales log written while we walk out; the order's first channel
   try without a second look at the screen (~0.25 s); the cursor sent to the order's sign while the room loads, the
   double-click then placed (~0.3 s); in one shop, each next order's slot taken from the server's newest list (1169: our
   buy of slot 1 moved slot 2 up, and we left the shop for it). The server: a 100k+ room's tie goes to the account
   already in its channel (traders' beat carries its channel). Speed gear on Brahma (the walk, ~1.3 s) is the owner's.
88. **The bait-and-switch seller's shops skipped (2026-12-04)**: "add logic that we skip all shops with that seller number",
   after order 1198: Unpurrbanger's one Gloves Attack Scroll: Intermediate at 999,999 (fair ~2.0M) became, 18 s later in a
   reopened shop at the same spot and title, a Gloves Magic Attack Scroll: Intermediate (fair ~400k) at the same price.
   Its account number (the shop header's seller_id) is 198114893, moobz's (the 2026-12-02 scam). trade_items.
   BLOCKED_SELLER_IDS lists it: the crawl never opens its shops (outcome "blocked", left out of the room's freshness
   count like full or being-set-up shops; one read before isn't kept as read), and the server refuses an order whose
   seller name was ever read under that number (a PC on older code). Its past scans stay in the data.
89. **Brahma keeps no store and waits on floor 1; Brahma and Illusionists race for every order (2026-12-04)**: "right
   now someone else is beating me to the orders ... i want brahma to just be at the fm room now not listed shop. so only
   illusionist list shop. and any order that comes brahma goes for it. and illusionist goes for it. so illusionist has to
   close shop to go for it ... i want brahma to actually stay at the portal area of the second floor". Config
   "no_store": true (Brahma): no store of its own ever (one standing is closed), never logged out for holding nothing,
   and it waits in the Entrance on floor 1 at its up portal (room_mover.to_wait_spot). Config "race_orders": true (both):
   each goes for every order the server has (the race claim, each account once), except a kind it holds back
   (Illusionists: NX); the first there buys it, a later miss never replaces the "bought". Measured first: a channel
   change always puts the character at the Entrance's spawn, x 627, falling to the ground (44 of 44 on :6, from any
   floor), so waiting on floor 1 saves the first portal only for orders in Brahma's own channel.
90. **The roles swapped: Illusionists waits in the FM, Brahma keeps the store; race buys credited to the buyer; a 1 h
   Buyers window (2026-12-04)**: "i also want to switch now have illusionist as the standing in fm while brahma lists
   items ... merge push deploy correct do everything else above too". Config: Brahma drops "no_store" (its store again,
   closed for each race), Illusionists gets "no_store": true (its store closed, it waits on the Entrance's floor 1);
   both keep "race_orders". A race's "bought" names the account that bought it (claimed_by; HOME-2's a4ec3bb, with
   d6fc35a: an order handed back before the racer's purchase is credited too); order 1211 corrected by hand to Brahma.
   The Buyers tab's windows: 1 h, 3 h (default), 6 h, 12 h, 24 h, 7 d.
91. **No race: Brahma is the backup buyer (2026-12-04)**: "lets have it where there is no race, brahma only goes for items
   that is nx or above what illusionist can afford". Config "race_orders" off on both. Brahma: "backup_buyer": true (its
   beat's "backup"): the server routes it a room or order only when no other live account may take the kind (Illusionists
   holds NX) and afford it (central_server.route_room, route_order); alone live it takes everything. Strict: a 100k+ order
   while Illusionists is on a trip waits for Illusionists, never Brahma (HIGH_PROFIT's "first there" doesn't reach a
   backup). Brahma keeps its store; Illusionists keeps no store, top buyer, holds NX.
92. **Counterfeits and Illusionists buy NX, but don't sell it (2026-12-04)**: "both counterfeits and illusionist can
   both buy nx. they just can't sell it". Config "hold_kinds" removed from both (it was ["NX"] since 2026-12-01), so the
   server routes NX to Illusionists first like any other order. Brahma, the backup buyer, gets NX only when Illusionists
   can't afford it. Listing NX stays held on both through logs/nx_list_wait.json (store.nx_waiting) until the owner's
   go-ahead (delete the file); Illusionists keeps no store anyway. The game's first-NX-charge wait only blocks selling:
   Counterfeits bought Slime Stick and White High Top inside it (2026-12-01 23:29), and the game refused both at listing
   (23:51, "3 days 19 hrs 50 min"); that wait ends about 2026-12-05 19:41 CST. Counterfeits' display (:8) stays closed.
93. **Only buyer/seller displays use the home IP; every other display is on VPN, a new display being set up included
   (2026-12-05)**: "ONLY BUYER SELLER WAYLANDS ARE HOME IP ADDRESS. and everything else is vpn. so get those 2 on vpn now
   and make sure that is a known fact going forward for all waylands". It came after HOME-2 had built two new
   buyer/seller displays (linux-home-2 :7 and :10, for a new account) with "vpn_netns": false, so their launchers and the
   owner's sign-in ran on the PC's own line. Moved at 09:41 CST: "vpn_netns" removed from both configs, and each
   launcher's sandbox started again in its own tunnel (mm7, mm10; Canadian residential exits). A display that isn't
   running as a buyer/seller goes through its VPN, whatever its config says: a scraper, and a display being built, signed
   in, or taken through new-to-fm. Only a running buyer/seller display (money_account, not scrape_only, home_line.py) may
   use the PC's own line, and only when the owner says it moves there. Don't build a new display with "vpn_netns": false.
   The Mysterium sign-ins move between displays (sudo linux/vpn_netns.sh take NEW OLD), and at most 2 tunnels are
   connected on a PC at once; an idle tunnel is taken down (sudo linux/vpn_netns.sh down N: its sign-in stays). A tunnel
   whose exit history is another account's (mm7's: the banned FastandFouri's, 2026-11-29/30) has that history set aside
   before a new account uses it, since a connect prefers the tunnel's past IPs.
94. **The Etc S-curve refitted on the twelve items of the owner's Etc list (2026-12-05)**: "can you fit another S curve
   now for ETC with all the included ETC items vs what it is. over all data", then, on the plot: "this is fine implement
   this new S curve for ETC. and update the tabs on the website as well as our buy rules with it". buy_rule.S_CURVE_ETC
   is (0.226, 2,384, 1.219), top 1.2 (was (0.7156, 69,004, 8.0), the 12-04 refit on the seven of 11-30): the same recipe
   (the mesos-weighted 2% pinball loss of min(S, 0.78)) on the twelve (the seven, and Black Crystal Ore, Piece of Ice,
   Arwen's Glass Shoe, Black Sack: Mano and Stumpy, added that morning), every sale 11-11 to 12-05 and HOME-2's offers,
   33,562 lots (research/scurve_refit/etc_refit12.py; the plot: research/untraded_items/work/etc_scurve.png). The bid is
   the cap, 0.78 x fair, from a fair of about 3,000, so at every item on the list; it was 0.72 under ~50,000. Bids up
   on the four cheaper items only: Black Crystal Ore 2,366 -> 2,579, One-Handed Weapon Crafting Catalyst 22,940 ->
   24,968, Piece of Ice 36,944 -> 38,571, Two-Handed 37,382 -> 38,915; 1.75% of the lots' mesos at or under the bid
   before, 1.94% now (target 2%). The Deviation tab's built-in Etc curve and text follow, and it buys Black Crystal Ore
   at any fair as the buyer does (buy_rule.min_fair_ok, trade_items.ANY_FAIR; the export's meta.any_fair).
95. **Our store lists at fair, and an offer needs 10,000 profit (2026-12-07)**: "i want to set no discount so sell is
   just based on fair rounded down", then, on the replay: "lets implement rule C. list at fair rounded to 3 digit then
   9s and 10k min-profit". buy_rule.LIST_AT is 1.0 (was 0.975 from 2026-12-03): store.sell_price is fair rounded down to
   three leading digits then 9s, every kind, equipment too; the S-curve cap, 0.80 x our list price, is 0.80 x fair with
   it (was 0.78), and the expected profit logged with a buy counts the list at fair. buy_rule.MIN_PROFIT is 10,000 (was
   15,000, decision 81), every kind; an NPC lot's own minimum too, buyer.NPC_MIN_PROFIT ("lets set NPC trip to 10k as
   well"; was 15,000, decision 81): a lot 25% under the NPC price needs 40,000 there. The S-curves themselves are
   unchanged. Replay of 23.2 days to 12-04 on the live fair (research/scurve_refit/2026-12-07, assess_all.py: every offer
   bought as if a buyer and the mesos were free, no selling time counted): live 1,021 trips, 134.8M profit, 28 losers
   (-0.4M); this rule 1,271 trips, 146.3M, 33 losers (-0.4M), the same 5 never resold. Not taken: the 3% refit under a
   0.85 cap (2,121 trips, 167.1M, 109 losers -4.1M) and under 0.80 (1,781, 154.9M, 57 losers -1.1M).
96. **The setup patrol: one scraper goes back to the shops that were being set up (2026-12-07)**: on the no-order
   trades (78% of the deals we missed sat in shops seen being set up the visit before; research/no_order_trades):
   "have all the scrapers we have save the stores that were being set up in the database (don't store forever just say
   24h max)", then, in place of the buyer doing it: "just one scraper going at scraper speed goes to revisit all the
   setting up shop channels/rooms. with 15 scrapers, i imagine the most optimal allocation might be to have 14 just go
   most stale and 1 go to check on stores that were in progress". Every scraper's room report carries the room's shops
   being set up (store.report_room_spots "setup"; the game server's list, "users" 1); the server keeps them in ops.db
   setup_shops, a room's list replaced at every visit (a shop open or gone leaves), 24 h at most. The patrol's scraper
   is the PC told to: "setup_patrol": true in its config.local.json, read at every claim (owner: "i'll have work's
   scraper ... run it so i can monitor"; two told to: one at a time). With its channel claim it gets, in place of the
   stalest channel, the free channel with the most shops due a look per second of the trip, and only those rooms
   (central_server patrol_pick, room_mover.PATROL); the channel keeps its place in the line. Due: once, 1.5 to 3 min
   after the first sighting ("a shop is due 1.5 to 3m after it was first seen. and no more because we already staleness
   channel is 6min so we will get to it. but we can tune this in the future to see what works best";
   central_server.PATROL_DUE_S, PATROL_MAX_S). None due, or fewer than 8 PCs scraping: the stalest channel as before.
   Replay (one patrol at a buyer's pace, looks 2 to 4 min after the sighting, 12-05..12-06): +3.9 points of market
   share; a scraper taken off the stalest channels costs about 1.7 at 15 displays.
   Then (2026-12-07): "the code for the patrol scraper should choose 1 channel. then scrape all the rooms in that channel
   that had a setting up shop in the efficent path. and you don't wait around until perfectly next time between rooms.
   you just go room to room. then after assess another channel if it was 1.5min to 3min between": a channel is a stop
   when one of its shops is due (1.5 to 3 min), and the stop is every room of it with a shop seen being set up in the
   last 3 min, a younger one too, walked in the route's order (17-20, 16-13, 7-12, 6-1) with no waiting; each of those
   shops has its one look then. Picked by all those shops per second of the trip.
   Then (2026-12-08), the patrol live on one scraper (HOME-1 :10): "lets set it at 1.5 to 2.5min": PATROL_MAX_S 150,
   for the due window and the stop's rooms alike. One patroller replays the same at any window from 0.5-2 to 2.5-7 min
   (43.1-43.7% of opened shops read in time, 41.8% without it: it always has more due shops than it can reach;
   research/channel_queue section 7).
97. **The skip rule: rooms with few shops and none new come only every 2nd, 3rd or 12th pass (2026-12-07)**: on the
   no-order trades (deals come with new shops: 6-7 deals per 1,000 new shops in every quarter of the rooms, and the new
   shops of the last 20-30 min rank the deal's room best; research/no_order_trades): "if we have a skip rule by new
   shops, how would you construct it. we'll use the 30min. i was thinking of depending on how empty it is, say zero new
   shop and zero shops period you might visit it once every N (large number) pass, then some sort of fit based on to max
   new shops in the time period that is optimal. But smooth the fit with channel fullness", then on the rule proposed:
   "yes build this and push and merge and deploy it". A room's points = the shops standing in it + 2 x the new shops
   seen there in the last 30 min; 9+ points: every pass, 4-8: every 2nd, 2-3: every 3rd, 0-1: every 12th
   (central_server.SKIP_PASSES; the weights from a fit of a room's new shops of the next 30 min, the passes from the
   catch model, N past 12 gains nothing; the channel's fullness added nothing to the room's own). Every scraper's room
   report carries the room's shop numbers (store.report_room_spots "ids"); the server keeps each room's shops, its new
   ones and the passes it was left out of (room_skip), and a PC told to follow the rule (config.local.json
   "skip_rooms": true, read at every claim) gets the rooms to leave out with its channel claim (skip_rooms,
   room_mover.SKIP). Never left out: a room whose last visit came without its shop numbers (an older PC), one not
   reported for 2 hours, a patrol stop's rooms, every room of a channel. Off until a PC sets it.
   Replay (748 deals, 12-05..12-07, the rule knowing only what its own visits showed): 26% fewer room visits, deals
   caught 51.6% -> 54.9% (+4.5 points by mesos; +3.6 on the held-out half).
98. **The skip rule on by default for every Wayland scraper (2026-12-07)**: "lets push it to the github that by default
   all wayland scrapers run this skip room logic". A Linux runner (always on the sandbox Wayland: task_runner) follows
   the skip rule (97) without "skip_rooms" in its config.local.json; "skip_rooms": false turns it off; a PC on another
   system still needs "skip_rooms": true. Checked before the change, on the 3 h the rule had run on all 15 scrapers: the
   server's tier was right for 797 of 800 rooms (the other 3: a report minutes ahead of the visit's record), 1,294 of
   1,428 channel passes left out exactly the rule's rooms (1% of room decisions off, rooms come a pass early), and in a
   replay of 2026-12-06/07's shops no other tier threshold (7-16), new-shop weight (0-4 x, 15-60 min) or skip count
   (2nd/3rd/12th tier: 2-6, 4-48) caught over 0.5% more orders; busy rooms every 2nd pass caught 7% fewer.
99. **The buyer's patrol: the buyer goes back to the shops the scrapers saw being set up (2026-12-07)**: "there should be
   a scraper patrol code where you go into a channel and then check all the stores another account showed was middle of
   listing the store itself. i think you should choose 1.5min to 2min as time where if theres atleast 2 (maybe 3? what
   do you think) shops an account goes patrol it. and instead of a scraper doing it, i think you should code it so the
   buyer account who normally doesn't do anything in FM goes do it". The buyer of two or more live accounts (no store,
   waiting in the Entrance) asks the server every 10 s while idle (POST /api/patrol/buyer; buyer_patrol.py): a stop is
   a channel with 3+ shops first seen being set up 1.5 to 2 min ago and not looked at yet (the scrapers' setup_shops
   table, 96; central_server.BUYER_PATROL_DUE_S, BUYER_PATROL_MAX_S, BUYER_PATROL_MIN), never one a scraper is in now;
   the richest per second of the trip first; its rooms: every room with a shop seen being set up in the last 2 min, a
   younger one too, walked in the route's order, each shop read as a scraper does. 3, not 2: one scraper visit of a
   channel sees ~6.5 shops being set up, 93% of visits have 2+ first seen within 30 s of each other, 77% 3+ (:7 and
   :10's logs, 1,173 visits): at 2 nearly every channel visited qualifies, more than one buyer can walk; 3 still leaves
   several stops a minute, the richest taken. What it sees worth buying goes out as a buy order, as a scraper's
   (buys come from orders alone, 2026-11-24), and the server routes it as any order; one for the buyer ends the walk
   between two shops and is served the usual way. Off until a PC's config says "buyer_patrol": true (read at every
   ask); the scrapers' patrol (96, "setup_patrol") stays as it was and draws on the same table.
100. **The buy curves refitted on the new fair at the cheapest 3.5% (2026-12-08)**: "refit the buy curves on the new
   fair", then, after the all-data replay of the 2%, 2.5%, 3% and 3.5% fits, "Build 3.5%". Every kind's S-curve (stackable,
   non-stackable, Etc, equipment) is the mesos-weighted 3.5% pinball fit of min(S, 0.80) on all the data (11-10 to 12-07),
   traded items only, each sale and each item's cheapest quarter of offers under fair (equipment: under base) against the
   new fair the PCs held at its hour (research/scurve_refit/2026-12-08). Replay of 24.3 days, all four kinds: 2,792 buys,
   +217.6M at our list, 111 losing (1.6M lost), 22 never resold (0.8M paid); the old curves on the new fair 1,888 buys,
   +201.7M, 54, 24. In-sample; sell time, store slots and mesos not counted. buy_rule.S_CURVE, S_TOP, S_CURVE_ETC;
   equip_feed.CURVE; review/deviation.html BUILTIN.
101. **Dead buy rules removed; the equipment chance on the fair's own N (2026-12-08)**: "remove all the dead code and see
   if you use our N instead of the equipments own chance N if that makes sense. If it does i do want to unify the N",
   then "if its not that big we might as well consolidate it". Removed, none of it live: buy_rule's margin rule (slot
   charges, K_REF, CAP), the sigma and ratio triggers, the LP's factors and USE_S_CURVE; the buyer's unreachable feed
   filters and their log fields; equip_feed's demand cut (K 0 since 12-06), stale cap and percentile. Equipment prices are
   identical on all 13,480 groups of the live table. The equipment chance N / (N + 2) now takes the fair's sales N (Ns,
   the group's sales, the seller's and ours left out) instead of the last 20 rows' own count: on the live table 89% of
   groups unchanged, 47 (0.7% of mesos) up 10%+, at most +18.5%, never down (busy groups, the 20 rows topped out near
   20). Replay of 24.3 days at the live 3.5% curve: 297 -> 315 buys, +77.0M -> +78.4M, losers 3 -> 5 (0.1M), never
   resold 22 -> 22 (research/scurve_refit/2026-12-08: n_variants.py, replay_nlive.txt, replay_nown.txt).
102. **The runner's image library on one thread (2026-12-08)**: "lets put the cap on all the runners on this pc. and
   push and merge this on github". task_runner.py sets OPENCV_FOR_THREADS_NUM=1 before OpenCV loads (a PC can set its
   own number in the environment). OpenCV started 16 worker threads a runner on HOME-1 that spin while idle. Measured
   on HOME-1, :6 capped beside :10 and :11 over the same minutes: the runner's Python 18-22% of a core against
   92-154%, context switches 3k/s against 300-500k/s, the whole display 0.8 core against 1.4-1.6; the crawl as fast
   (515 rooms an hour before and after, a shop opened in 0.31 s). A full-frame template match alone: 65 ms on one
   thread, 73 ms on 16 (the PC loaded).

103. **The Buyers tab sooner: no-order rows every minute, buyer reports and the page every 2 min (2026-12-08)**: "i want
   them to show decently promptly just like the actual buy orders", then for Realized profit "maybe we can shorten the
   update from 5min to 2min", and "Build all three". The server's no-order pass (central_server.EDGE_EVERY_S) runs every
   60 s, not 600: it judges only the shops uploaded since its last pass (~40 a minute, ~1 s), so sales are still sorted as
   uploads arrive and fairs and quotes stay hourly. Each buyer PC's report timer (mm-buyer-report-N) every 2 min, not 5
   (a PC's own timer: set again there), and the page reloads every 2 min (~0.6 s a load on the server).
104. **Illusionists lists its NX first while its Deco tab holds 15 items or more (2026-12-08)**: "ok i think for
   illusionist we will have a slight adjustment, until the decorations tab inventory is lower than 15, you will list all
   nx items first", then "and you list nx by cheapest first". config.local.json "nx_first_while_deco": 15 on
   Illusionists' checkout (HOME-2 :9) only: store.plan puts the NX ahead of equipment, stars and scrolls while the Deco
   tab holds that many items or more, still the cheapest by fair first (decision of 2026-12-06); under it, the usual
   order (equipment, stars and scrolls, then Etc, then NX). Other accounts: no setting, nothing changes. A one-off,
   not a standing rule (owner: "i don't want this to be a recurring logic. it really is just a one off logic for
   illusionist account"): the first time the Deco tab is read under 15 the runner takes the setting out of the config
   for good (store._end_nx_first), so it never comes back on.
105. **The buy and hold list again: 18 crate pieces (2026-12-08)**: "lets put a few items on the buy and hold list" (the
   list was emptied 2026-11-19, decision 14's): the top pieces by fair of each fashion crate, after the crate review
   (every NX sold Nov 9 - Dec 8 by crate, rate and fair): Angel Halo, White Label Ring (both ids, 1112222 and 1112100),
   Frameless Glasses, Michael Wings, Cat Soul, Evil Skull, Devil Horns, Pink Rabbit Puppet, Tania Sword, Tania Cloak,
   Dark Musician Scarf, Chained Princess Chain, Frog Label Ring, Pink Angel Syringe, Soft Chocolate Fondue Scepter,
   Ink-and-Wash Painting Name Tag Ring, Starlight Heart Scepter, Ink-and-Wash Thought Bubble Ring. Bought by the buy
   rule as any NX piece, then held: never listed (store.plan), never sold to an NPC, never among a swap's items
   (`trade_items.HOLD_IDS` with the names, `central_server.HOLD_IDS` the same ids).
106. **Throwing stars bought only at 40% off fair or more, for now (2026-12-08)**: "for now put a block on buying stars
   unless its discount is half what is needed so atleast 40% off from fair". About 18:20 CST Nexon posted the v3.0.0
   patch notes (live 12-09): "Increased the number of monsters that can drop Mokbi Throwing Stars, Tobi Throwing Stars,
   and Steely Throwing Knives". Holders sold within minutes (Steely 22M -> 14M, Tobi 4.3M -> 3.0M, Kumbi 830k -> 700k,
   Mokbi 270k -> 200k; shops carrying them 5% -> 16%), while the fair, a median of past sales, still read the old
   prices (Steely 21.75M, last sold 2.7 days before). Every listing under 0.80 x fair was a buy: Brahma took 5 Steely
   at 16,999,999 from one shop in 7 s, Illusionists 1 Steely, 3 Tobi, Kumbi and Mokbi: 114.4M, all both accounts held,
   worth about 98M at that night's last sales. The rule: a throwing-star set (ids 207xxxx: every star, Icicle and
   Wooden Top too; not bullets) is a buy only at or under `buy_rule.STAR_CEILING` (0.60) x fair, every other kind as
   before (0.80). In `buy_rule.s_share`, so the PCs' trigger, the trader's own check of an order before its trip
   (`buyer.order_units`: a star order from a PC on older code is declined with the reason, no trip) and the Buyers
   tab's judgement all use it. "For now": lifted on the owner's word. Not built, proposed only: a cap on the mesos
   one item may take, a check for many sellers under the limit at once.
107. **Steely Throwing Knives: selling paused, for now (2026-12-08)**: "pause the selling of steelies for now". After the
   star crash (106) the accounts held 6 Steely (5 at 16,999,999, 1 at 14,499,999); Brahma's store sold two at fair
   (15,799,999 at 20:13, 15,499,999 at 20:56) while the owner weighed holding against selling at the evening's prices
   (the patch's new droppers are known only once it is live, 12-09). The pause: Steely (2070005) is on the hold list
   (`trade_items.HOLD_IDS`, and the server's copy of the ids), so no store lists it (`store.plan`: "held, not sold (the
   owner's hold list)"), every account alike; the other stars are listed as before. Buying is unchanged (106's 0.60 x
   fair). "For now": lifted on the owner's word, by taking the line out of the list.
108. **The spend limit: 25M in any 24 hours, every account together (2026-12-08)**: "you are allowed to spend max 25mil
   across any 24 hour time window. build that and add that to the code push and merge and deploy when done." After the
   star crash (106: 115M out in one hour) the owner asked what the accounts had ever spent in a window, "culmulative
   out from all accounts", "across all our data": over the 14 days of buy orders before it (1,856 buys, 146.6M) the
   most was 7.9M in 1 h, 10.7M in 3 h, 13.2M in 6 h, 18.3M in 12 h and 26.4M in 24 h. The limit: `buy_rule.SPEND_LIMIT`
   (25,000,000) in `SPEND_WINDOW_H` (24), kept by the server where the accounts take their orders, the one place every
   account's buys pass (`central_server.spend_state`, `claim_orders`): the mesos the orders bought in the last 24 hours
   took, plus the orders on a trip now, and an order is handed out only if its cost fits what's left; a room's orders
   go together as far as they fit, the highest expected profit first. An order that can't fit is closed unbought with
   the reason ("skipped: the spend limit ...": as it comes in, or the moment a buy leaves no room for it), so the Buyers
   tab shows what the limit passed up; one that doesn't fit only while a trip is on waits open. The Buyers tab's top
   line shows what's bought in the window and what's left. The buy rule, the fairs and the star rule (106) are as they
   were. Replayed on the order records: before the crash it stops 9 buys of 1.4M (12-05, 12:59 to 17:17) out of 1,856;
   on the crash evening 8.8M of the 115.5M is bought (the day already had 13.3M out, so no Steely at 16,999,999 fits).
   Changed or lifted on the owner's word (`SPEND_LIMIT`; None: no limit). Server side only: live once the server runs it.
109. **The spend limit and the stars' 40% rule removed (2026-12-08)**: "lets remove the spend limit rule and the stars
   bought only at 40% off fair or more rule. push and deploy." Both go out whole, with the Steely pause (107, replaced
   by 110): the code is the hold list's commit again (f068d68). Stars are bought like any piece again, at or under
   0.80 x fair (`buy_rule.S_CEILING`); `buy_rule.STAR_CEILING`, `is_star` and the trader's refusal of a star order
   are gone. No spend limit: `buy_rule.SPEND_LIMIT` and the server's count of the mesos bought (`spend_state`, the
   Buyers tab's line) are gone; the limit never ran on the server. The entries 106 and 108 stay here as the record.
110. **Steely listed at the higher of fair or the lowest offer (2026-12-08)**: "steelies this is what we will do, we will
   list it at the higher of fair or current lowest offer (rounded down 3 digits and 9s)". Replaces the pause (107):
   Steely is off the hold list and listed again. Its list price: `buy_rule.store_price` (3 leading digits, then 9s,
   rounded down) of the higher of its fair and the lowest offer, where the lowest offer is the cheapest price of
   another seller's listing read at its shop's first read in the last 2 hours (`research/lean/feed.py` LOW_ASK_H; our
   own stores never count), sent in the pricing feed as "low_ask" for the items of `trade_items.LIST_AT_LOWEST`; with
   no offer in those 2 hours, at fair. Every other item: at fair as before. The buy rule and its profit count are
   unchanged (on fair).
111. **Steely Throwing Knives: selling stopped, for now (2026-12-08, late)**: "for now stop selling steelies". An hour and
   a half after 110: Brahma's store sold one at 15,999,999 at 22:45 (the third since the crash, after 20:13 and 20:56)
   and listed the next at 23:27; the owner closed Brahma's game at ~23:29, which took that store down unsold. 3 of the 6
   bought in the star crash (106) are left. The stop is 107's again: Steely (2070005) is on the hold list
   (`trade_items.HOLD_IDS`, and the server's copy of the ids), so no store lists it (`store.plan`: "held, not sold (the
   owner's hold list)"), every account alike; the other stars are listed as before. Buying is unchanged (at or under
   0.80 x fair, like any piece). 110's price rule stays in the code (`trade_items.LIST_AT_LOWEST`, the feed's
   "low_ask") for when the stop is lifted: on the owner's word, by taking the line out of the hold list.
112. **The buy line: 15% under the lowest other offer of the last 30 minutes; built with the line off (2026-12-09)**:
   "ok so lets use plain 30min, and i want this to be built for all items including equipments"; "i know i want 15%
   instead of 12.5% as i think we need more margin im ok losing the steelies of 14 and 14.5m"; "buy now, when nothing to
   compare against"; "build it now and we'll turn it on when it looks good". After the star crash (106), where the fair
   was hours behind falling prices and today's rule bought the fall. The server keeps every unsold offer of other
   sellers read in the last 60 minutes in memory (`low_offers.py`, fed as each scan is uploaded:
   `central_server.lows_add`; every read of a shop; our own stores and an offer one of our orders took left out; an
   equipment copy only against identical copies, `equip_feed.copy_key`) and writes on every new buy order the lowest
   other offer of the last 30 / 60 minutes (owner, 2026-12-09: "lets remove the 10min, lets just keep 30min and
   60min"), how many offers and shop reads are behind them, and the line's verdict
   (`buy_orders.lows`; the Buyers tab's "Lowest other, 30 min"). The line (`low_offers.LINE` 0.85, `over_line`): an
   order whose price each is over 0.85 x the lowest other offer of the last 30 minutes is kept as a closed order
   ("skipped: over the line: ...") and no buyer goes for it. Not judged, bought as now: nothing to compare against in
   the 30 minutes; a buy for an NPC; an equipment order from a PC on older code (it carries no copy key:
   `buyer.low_key`). OFF until the owner says: the line refuses only while the file `low_line_on` exists beside the
   server's databases (`central_server.LOW_LINE_ON`); without it only the numbers and the verdict are written. Today's
   buy rule is unchanged and still decides first, on the PC. The same numbers serve the stores' list price (POST
   /api/lows) and go into a history file every 10 minutes (`low_history.py`: "for each point in time there are 3 more
   additional metrics which is lowest ask right now, lowest ask in the last 30min and lowest as in the last 60min. and
   we can build off that"). Steely's own 2-hour number (110: `feed.low_asks`, the feed's "low_ask") is gone. Backtest
   (research/offer_filter: every offer read 11-10 to 12-09 through today's rule): the 26 days before the crash +195.7M
   without the line, +192.1M with it; the crash night -52.2M without, +5.4M with. Known limit: orders that come in the
   ~3 minutes a deploy takes to open the big database find an empty store and are bought as now.
113. **The stores' list price: toward the lowest other offer of the last 30 minutes, from 300k of fair; built log-only
   (2026-12-09)**: "list it at the higher of fair OR average of fair and lowest current offer", "only if lowest current
   offer is above fair" (12-08); "ok i like the 25% cap"; "lets use plain 30min, and i want this to be built for all
   items including equipments"; asked that day: under 300k "Stay at fair", 1M or more "At the lowest offer", Steely "One
   rule for all"; later that day, asked whether 1M or more should list 2% under the lowest other offer: "Yes, 2% under". At each store set-up the store asks the server once for the lowest other offers of what it could list
   (`store.list_lows`, POST /api/lows: 112's numbers) and `list_rule.py` prices each listing: fair under 300k, at fair
   as before; 300k to 1M, halfway between fair and the lowest other offer of the last 30 minutes when that offer is
   above fair; 1M or more, 2% under that offer (`list_rule.UNDER`; an offer under 2% above fair: at fair); never over fair +25%,
   never under fair; no offer read in
   the 30 minutes, or no answer from the server: at fair; then the store's rounding (3 leading digits, then 9s, down).
   Equipment: on the copy's own price (`store.equip_fair`) and identical copies only; its own price-down rules are never
   undone (`store.equip_limits`): not raised once listed 6 hours unsold (`store.UNSOLD_H`) or while priced down to an
   identical copy, and never past the cheapest identical copy in the equipment table that we would not buy ourselves (a bargain is no
   ceiling). `list_rule.MODE`: "off", "log"
   (built: every store lists as before and writes what the rule would have listed, with the numbers it had, to
   `logs/list_rule.jsonl`) or "on" (the owner's word; a code change, pulled by the PCs). Steely: 110's own rule
   (`trade_items.LIST_AT_LOWEST`, the feed's 2-hour "low_ask") is replaced by this one; its stop (111) was lifted by 114, so it is listed by this rule.
   Built with Steely alone listed at the rule's price in "log" mode as well, since 110 already listed it above fair;
   that exception was taken out the same night (115): Steely lists at fair like anything else until "on". Why 2% under and not at the
   offer (HOME-1's own check, `research/list_above_fair`, 3.87M first-read listings 11-15 to 12-08): a price exactly at
   the lowest other offer, or the one meso under it that the rounding gives, sells like a tie (where that offer is 5%+
   over fair, selling rate against the item's average listing, 1M+: 2.22 at 1-3% under it, 0.49 under it by less than
   0.1%, 0.66 at the same price; 300k-1M: 1.96, 1.06, 1.07). The same check supports the other steps and the +25% cap
   (a listing still the cheapest sells less with every step over fair; nothing of 1M+ sold past +50%), and sizes the
   rule at about +60k mesos a day on items. The same for an equipment copy of 1M or more held to its ceiling: 2% under
   the cheapest identical copy, never level with it ("yes everything 1mil + if being sold at lowest offer in 30min
   which is higher than fair gets 2% discount"); under 1M the ceiling is that copy's price, as before (asked again for 300k-1M: "Keep 1M+ only").
   The numbers over time (`low_history.py`): the 30 and 60 minute numbers and how many offers were read for each, of every key, every 10 minutes, in
   `low_history.db` beside the server's databases; a row only when a key's numbers changed, every snapshot's time kept
   (a gap is the server down), items 30 days, equipment copies 7 (about 160 MB full); `low_history.at(path, key, time)`
   answers a point in time. Why these steps: 30 days of scans to 12-08 (6.66M listings of 879 non-equipment items):
   every % over fair slows a sale and there is no safe band; a mark-up on everything loses, the steps on 300k and up
   gain a little; by value the 30-minute number predicted best for 300k-1M and close to the 60-minute one for 1M+.
   Equipment was not in that backtest: on our 12-03..12-09 listings the rule would have raised 132 equipment copies
   (before their hold rules) and 57 items, so the log-only days are looked at for equipment separately before "on".
114. **Steely Throwing Knives sold again: the stop (111) lifted (2026-12-09)**: "ok lets remove steelies from our no
   trade list". Steely (2070005) is off the hold list (`trade_items.HOLD_IDS`, and the server's copy of the ids): the
   code is 110's again, so a store holding Steely lists it at the higher of its fair and the lowest offer of the last 2
   hours (`trade_items.LIST_AT_LOWEST`, the feed's "low_ask"), rounded down (3 digits, then 9s). The accounts hold 3 of
   the 6 bought in the star crash (106). Buying is unchanged (at or under 0.80 x fair, like any piece). (113, merged after it,
   replaces this price with its list rule; since 115, at fair until that rule is "on".)
115. **Steely: no list price of its own; only the general rules (2026-12-09)**: the owner asked that night that tonight's
   one-off rules be removed, "so we just have the generalized rules and logic we made tonight"; asked whether Steely's
   own exception in 113 should go too (with 113 log-only, Steely alone was listed at the rule's price,
   `list_rule.ON_ALREADY`, carried over from 110): "Yes, remove it". `list_rule.ON_ALREADY` is gone and
   `list_rule.listed` lists at the rule's price only when `list_rule.MODE` is "on": until then a store lists Steely at
   its fair, rounded down, like any item, and the rule's price is only recorded (`logs/list_rule.jsonl`). 110's price
   (the higher of fair and the lowest offer) ends with it. Buying is unchanged.
116. **The fair's quote weight: 0.1 of a sale a quote, every item (2026-12-09)**: "implement this c = 0.1 weight for quotes
   across all items and update the server and all production code with it". The one formula (`fair_formula.py`) stays
   fair = S^w x (Q / premium)^(1 - w); only w changes, from Ns / (Ns + 10 Nq / (Nq + 30)) (a quote 10 / (Nq + 30) of a
   sale, never more than 10 sales' worth in all) to Ns / (Ns + 0.1 Nq) (`fair_formula.Q_SAY`; ten quotes a sale, no
   ceiling). No look-back cap: the sales median's look-back is unchanged (3 to 20). Every item and every equipment copy:
   the server's refresh (`research/lean/sales_fair.py`) and every PC's equipment price (`equip_feed.price`) use the same
   `fair_formula.weight`. Why (12-09 backtest, every sale 11-09 to 12-09, the miss on the next sale, mesos-weighted,
   ordinary sales): on the 531 traded items 5.42% at c = 0.1 against 5.58% on the old weight (flat from 0.05 to 0.2),
   nearly all of it since 12-06; by kind the best c was about 0.1 for NX, 0.16 for stars, 0.04 for Etc, no gain for
   scrolls, and 0.5 for equipment (equipment at 0.1: 13.21% against 12.91% on the old weight; its fair within ~0.3% of
   the old one on average); the owner chose 0.1 for every kind. The sales' share of the fair falls from 94% to 63% by
   mesos: the quotes move it much more than before. The server's state needs no
   rebuild (it keeps the numbers, not the weight): each refresh after the install prices every item with the new
   weight; the Fair tab's points from before it stay as they were computed. A PC prices equipment with it once its
   runner pulls main. The buy rule's S-curve (refit 12-08 on the old weight) is unchanged.

117. **The buy line at 12.5% and on; the c = 0.1 fair live (2026-12-09, late)**: "ok lets do this push and deploy and merge
   all work needed to implement the c = 0.1 fair price for all items. and lets set the discount needed to be at .125.
   push and merge this and take it live." Asked just before: "so if i set it to .125 lower needed, then i would buy the
   14.5 and then the 14mil ones right" (yes: on the crash night the 14.5M Steely was 0.853 of the lowest other offer,
   17.0M; once it is ours the 14.0M is 0.82 of the same 17.0M; the five 17.0M were 0.895 of a 19.0M offer).
   - `low_offers.LINE` 0.85 -> 0.875: an order whose price each is over 0.875 x the lowest other offer of the last 30
     minutes is refused (112's rule otherwise unchanged; nothing to compare against: bought as now).
   - The switch file `low_line_on` beside the server's databases created: the line refuses from now on (112 built it
     off). Off again: delete that file; no restart needed.
   - 116's fair (c = 0.1) installed with it: the server (push_server.py) and the hourly refresh
     (setup_refresh_server.py; its state read on, MODEL unchanged), the runners at their restart (equipment fairs are
     priced on each PC).
   - 27 days of the old fair (research/offer_filter/steely155.py, Steely at 15.5M): 12.5% +201.2M against 15% +197.5M;
     on the c = 0.1 fair not yet replayed (HOME-2's rerun).

118. **The stores' list price: fair, or 2.5% under fair when another seller offers it for less (2026-12-09, late)**
     (a buy is still judged on it; the stores' own price is 227's since 2026-12-15):
   "in terms of selling listing price adjustment, lets just do this. you list at fair. so no more list above fair to the
   lowest offer thing. just sell at fair. OR if there is offer in the last 30min less than fair, sell at fair * .975"
   (said with 117's "take it live").
   - `list_rule.py`: the lowest other offer of the last 30 minutes (the server's, POST /api/lows: other sellers only,
     our stores and the offers our orders took left out; equipment: identical copies) under fair: `UNDER_FAIR` 0.975 x
     fair; otherwise fair. Every item and price, equipment on its copy's own price. Never above fair.
   - In place of 113: no step above fair (halfway, 2% under the lowest offer, the +25% cap), no equipment ceiling
     (`store.equip_limits` and equip_feed.price's "offer" removed).
   - `list_rule.MODE` "on": the stores list at it from each runner's restart onto this code.

119. **The quote premium by kind refitted: 1.05 / 1.04 / 1.10 / 1.10 (2026-12-09, late)**: "lets keep it just by kind.
   and best on all data is the new fit 1.05 1.04 1.1 1.1". `fair_formula.PREMIUM`: stackable (Etc, Use, stars and
   bullets: anything not a scroll, NX or equipment) 1.043 -> 1.050, scroll 1.041 -> 1.040, NX and equipment 1.10 as
   before. The fit (research/premium: every sale 11-10 to 12-09 14:59 UTC, the local database plus the server's rows
   since 12-08 through GET /api/rows; the fair's mesos-weighted miss on the next sale at c = 0.1): the best premium per
   kind on all data; the miss moves under 0.01 points at these values. A premium by price band was looked at and not
   taken (under 0.3 points better in-sample, worse on the held-out half).

120. **"No order" rows sent with the buy orders, at the scan (2026-12-09, late)**: "when we scan a shop it should
   immediately tell us a buy order or no-order and have them share a path ... then build it and retire the old way".
   The scraper's buy check (buyer.on_page) now judges sold slots too: one the buy rule takes is sent at once as a no-order
   ("sold before we read it"), and an offer it skips (fewer sales known, stock limit, NX untradable...) likewise with
   why (buyer.no_order), through POST /api/orders on the order's own thread; the server keeps them in edge.db, never as
   orders (central_server.post_orders, buyers.no_orders). Retired: the server's pass over the uploaded shops every 60 s
   (central_server.edge_loop, buyers.edge_update and Judge). Measured before: of 263 no-order rows in the 24 h to
   12-09 15:00 UTC, 260 were deals already sold at first read, 3 seen up; 740 orders the same day. Server load: one
   small write a no-order (~11 an hour) in place of 1,440 passes a day. Scrapers send them from their next runner start.

121. **The equipment bid: no unsold-copy cap, the chance flat between sales, on the fair (proposal C, 2026-12-09,
   late)**: "Build C as is", after the owner's review of the top 50 variants by fair and by 7-day mesos, hour by hour
   over all the data (research/equip_review; the page with the owner's comments, one a variant). `equip_feed.price`:
   bid = S-curve share x fair x chance, chance = N / (N + 2) on the sales N as of the group's newest sale (the median
   window's n_new: flat between sales; the N faded to now slid the bid every hour and jumped it at each sale). Gone
   from the bid: the cap at the cheapest copy unsold in 3 days (one copy that vanished, or one we bought, held the bid
   at a fraction of fair for days: 75% of hours) and the cut to another seller's cheaper ask under 10 sales (a single
   0.35 x fair ask dropped a bid from 875k to 247k). The 12.5% buy line (low_offers, 117) refuses a price over a
   cheaper offer instead. Kept: the store's list fair and price-down ("sell", "stood": store.equip_fair), MIN_FAIR and
   the 10k profit at our list (buyer.py on "sell"). Backtest, 79 variants, 26 days, every rule under the line: live
   38 buys, 40.5M resale profit, 1 loser, 1 never sold; C 204 buys, 53.8M, 3 losers, 1 never sold (B, no chance
   term: 225, 46.3M, 7, 3; not taken). Known and left: a sale after a long quiet spell still lowers the bid once (the
   fading caught up at it; 38 times on 31 variants, 5%+); the owner chose C as is over D (a plain sales count).

122. **A new item's cut by its group, fitted to the launches (2026-12-09, late; replaces 66)**: "can you refit to real
   data better, it doesnt have to end in just 3 days the cuts ... 5days if needed", "i like the fit except for equipments
   it should be jumpy", "ok lets implement median fits for all items". The trigger decides an item by fair x (1 - cut),
   h hours after its first sale (the feed's first_seen_ms), the cut its group's and gone at 5 days:
   NX 20% halving every 2 h + 16% halving every 16 h (36% at first sale, 10% at 12 h, 6% at 24 h); scrolls 53% / 3 h +
   15% / 72 h (68%, 17%, 12%); Use 3% / 12 h + 22% / 16 h (25%, 15%, 9%); Etc 15% / 4 h + 12% / 48 h (27%, 12%, 9%);
   equipment in steps, its copy's bid and fair (25% to 2 h, 41% to 4 h, 7% to 8 h, 5% to 12 h, 10% to 36 h, 13% to
   48 h, 12% to 72 h, 9% to 5 days). Stars, bullets, pets, Setup: none. `buy_rule.NEW_CUTS`, `NEW_EQUIP_STEPS`,
   `new_share`; the fit and its replay: research/new_item_cuts. Each PC from its runner's restart onto this code.

123. **The fair refresh every 30 minutes (2026-12-09, late)**: "can you also see if we can shorten updates from hourly to
   30min ... for fairs", then "push and implement that if there is no issues". mm-refresh-fair's timer at :20 and :50
   UTC (deploy/setup_refresh_server.py; was :20 only). A run takes ~20 s and 6-10 s of CPU on the server (the 24 h to
   12-09 18:21 UTC); each reads only the sales and scans added since the last (by id), so nothing in it counts runs. The
   PCs look for a newer feed and equipment table every 5 minutes (buyer.PULL_EVERY_S), so a fair is at most ~35 min old
   in place of ~65. Deploys to the server skip :50 now as well as :20.

124. **The new-item cuts with no steps (2026-12-09, late; on 122)**: "how incremental is this cut. i don't want to have
   too big of a block"; "no i want a nice fit for all, for equipments too so it can increment by the hour". Equipment's
   steps replaced by a fit: 51% halving every 1.75 h + 11% x (1 - (h/120)^8) (62% at first sale, 16% at 6 h, 11% held
   from 12 h to 2 days, 9% at 4 days, 0 at 5); scrolls refitted 56% / 3 h + 13% x (1 - (h/120)^2) and Etc 17% / 5 h +
   10% / 120 h x (1 - (h/120)^2), so they ease to 0 by 5 days in place of dropping 4.8 and 2.2 points at it (as close to
   the medians or closer: 3.7 points from 4.0, 1.9 as before). Every cut is worked out at each check: after its first
   6 h none moves 3 points in an hour. NX and Use as in 122. `buy_rule.NEW_CUTS` (a, h1, b, h2, k), one formula.

125. **The PCs' fair downloads: gzip, and only a changed file (2026-12-09, late)**: "Build it", after the server report
   (every runner pulled the pricing feed, 0.64 MB, and the equipment table, 8.6 MB, whole and uncompressed every 5
   minutes: ~2 GB an hour, nearly all of the server's outbound traffic; ~48 GB on 12-08). `sync_client.get` asks for
   gzip (the website's Caddy compresses: 8.63 -> 3.27 MB and 0.64 -> 0.08 MB, measured on the live server) and
   `sync_client.get_new` sends the Last-Modified it holds; `central_server.send_pulled_file` answers 304 with no body
   when it is the file's (/api/feed, /api/equip-feed). The buyer keeps its copy on a 304. The files change twice an hour
   (123), so a runner downloads ~7 MB an hour in place of ~111. Old PCs and the old server work with either side.

126. **The fair refresh checks its place in the sales (2026-12-09, late)**: "yes build the GUARD For renumbering", after
   the server worked the sales since Dec 5 out again with new ids (+85,639) and the refresh's last-sale mark pointed 4 days
   back (82,398 sales would have been read twice; fixed by hand that evening). The mark now keeps its sale's read and
   listing (`last_sale_ref`, `d_last_sale_ref`); a run whose mark no longer is that sale finds it by them (gone: the newest
   sale of the reads up to its own) and logs "the sales were numbered again".
127. **One fair for the NX ids of one item (2026-12-09, late)**: "the fair should just include all the data of all id that
   are the same item" (White Label Ring: 1112100 at 6.0M from 32 old sales and its asks, 1112222 at 2.76M from 430). NX ids
   of one name, category and period count their sales and quotes as the id with the most sales, and every id gets its
   row. Another period stays apart (Megaphone 90 / 30 days), equipment stays by id (Blue Moon: an earring and a top). On
   the running state it counts from the deploy on: an id's own earlier data stays out until a seed from the first sale.
128. **Busy channels split between two PCs, by the number of PCs (2026-12-09, late)**: "sure we can do that. can you
   assess how to do this well in terms of automatically multiple scrapers vs when you then go back to 1 scraper", after
   the skip rule (5848a0a) left channels 1-4 the slow ones (14:10-14:48, 14 PCs: their busy rooms every 2.9 min, the
   rest every 1.8-1.9; one PC to a channel caps them at one PC's pass). A channel every turn whose pass is longer than
   the fleet's round (every channel's change and pass over its turns, / the PCs scraping) is handed out in two halves
   along the route (rooms 17-20, 16-13, 7, 8 and 9-12, 6-1), each its own place in the line and its own PC
   (`central_server.channel_split`, `claim_channel`'s "parts"; `room_mover.PART`). On that day's rooms nothing splits
   under ~11 PCs and never with one; 12 PCs split 1-2, 14 split 1-3, 16 split 1-4. A half scraped stamps its half; the
   channel's stamp is its staler half's; a whole pass clears both. Replaces "never two PCs in one channel" (2026-10-11)
   only for the two halves of a split channel: never the same rooms twice.
129. **The Buyers tab leaves out what we never buy again (2026-12-09, late)**: "Build and deploy", after AP Reset Scroll
   showed as "no order" ("why are we even buy triggering it"; "i don't remember seeing them on my buy tab ever prior").
   Since 7ba4a27 the scrapers send their no-orders themselves and the server kept all but the not-traded list; its pass
   before left out NX items untradable after a trade. Again: an item the server's tooltip labels call untradable after
   a trade, or one a scraper's reason says it never buys (the shop packet's record or the tooltip), isn't kept and isn't
   shown. Buying never changed: those items were never ordered.
129. **Channels 1-4 in fixed halves (2026-12-09, late; replaces 128's automatic rule)**: "Fixed halves", after "i liked
   the simplicity of one scraper per channel ... if you can't give me an ultra simple logic for it that is unfallible
   i'd rather revert to 1 scrapper per channel". Channels 1-4 always count as two channels each (rooms 17-20, 16-13,
   7, 8 and rooms 9-12, 6-1), every other channel whole; each PC takes the place in the line that has waited longest
   (quiet channels' waits over their turns, as 97), never one another PC is in. Nothing counts the PCs
   (`central_server.SPLIT_CHANNELS`; `channel_split` removed). a22b491's first 10 min (15:16-15:25): busy rooms every
   2.1 min in channels 1-2 (3.7 one PC a channel, 14:10-14:48) and 2.0 in 3-4 (2.9), the rest 1.8-2.1 (2.1-2.2).
   Channels 1-4 were the four busiest all of 12-08 and 12-09. A runner that can't take halves gets one of them whole
   only while no PC is in either half.
130. **No channel splitting: one PC to a channel again (2026-12-09, late; reverts 128 and 129)**: "no i don't like this.
   can you please revert all channel splitting logic i just want 1 scrapper per channel and if it got reallocated while
   they are in they can just run it again as they did". a22b491 and 04d5050 reverted: every channel whole, never two
   PCs in one (2026-10-11); a channel handed back to the PC already in it is scraped again from where it stands. The
   ops tables it added (channel_parts, channel_claims.part) stay in ops.db unused.
131. **Equipment bought only at a list fair of 100,000+ (2026-12-09, late)**: "also lets set minimum equipment fair we
   trade to be 100k+". `equip_feed.MIN_FAIR` 60,000 -> 100,000 (on the copy's list fair, `sell`; the Equipment tab's
   copy too). The base copies of Pansy Earrings and Blue Sauna Robe (`equip_feed.BASE_ANY_FAIR`, 2026-12-05) are still
   bought at any fair; NX pieces and star sets keep `buy_rule.PIECE_MIN_FAIR` (40,000). A PC uses it from its next start.
132. **Market edge: only trades we'd make (2026-12-09, late)**: "anything that is considered market edge should be
   things we would trade". The Buyers tab's market edge (our share, ours, all market, the breakdown) leaves out every
   row the low line refuses: buy orders it skipped (`over_line`), and no-orders it would have skipped. Each no-order is
   now judged at the server the moment it arrives, as an order of it would have been (`central_server._judge_no_order`:
   the lowest other offer of the last 30 min, its own seller left out, never "taken"), and its numbers are kept in
   edge.db (`offers.lows`); such a row shows "over low line" with its Low 30m. No-orders from before have no numbers and
   stay counted. Equipment no-orders carry the copy's key from each PC's next start (`buyer.no_order` low_key).
133. **Equipment priced down after 3 listed hours unsold, not 6 (2026-12-09, late)**: "lets reduce the 6h to 3h and push
   and merge", after our equipment's median listed time to a sale came out at 1.1 h (3 in 4 by 3.7 h; 184 sales, 7 days).
   store.UNSOLD_H 6 -> 3: a copy listed 3 h or more unsold lists at the lowest of its fair, the cheapest identical copy
   listed now and the cheapest identical one listed in the last 3 days that didn't sell (decision of 2026-12-07 otherwise
   unchanged). The selling PCs use it from their next start.
134. **Swap at 29, and every store lists the fullest tab first (2026-12-09/10)**: Brahma, the buyer, had 29 of 30 Use
   slots and no swap (Illusionists' fullest tab held 22, over ROOM_AT 20). Owner: "swap at 29 no matter what if other
   account has less than 29", and "whoever is seller should always list the tab that is most full between two accounts
   first. so both brahma and illusionist should be listing use only until its not most full tab". Server: MUST_AT 29
   (the buyer at 29 in a tab swaps with a seller under 29, ROOM_AT or not); trader_state sends each trader's tabs.
   Stores: top_tab, the limited tab holding the most items on any live account (this one's inventory, the others' last
   beats), goes ahead of everything, the NX-first one-off too; replaces NEARLY_FULL (own tab at 24+).
135. **List 2.5% to 5% under fair by the lowest offer (2026-12-10)** (the stores' own price: 227's since 2026-12-15): after Brahma's store showed 10 of 18 items over
   another seller's lowest offer: "use 2.5% discount if there was a lowest offer 30min ago was lower. and up to 5%
   discount if the lowest was 5% lower than fair or more". list_rule.target: the lowest other offer of the 30 minutes
   under fair but not 2.5% under: 0.975 x fair; 2.5% to 5% under: at that offer; 5% or more under: 0.95 x fair (MOST_UNDER),
   never lower; then the store's rounding down. Was 0.975 x fair for any offer under fair (118).
136. **Room memory 30 seconds (2026-12-10)**: home-2-G took channel 2 at 19:33 CST, 12 s after mini-3-6's full pass,
   and skipped only rooms 4, 5, 6 and 12 (the ones under a minute old; a busy channel's pass takes ~2.5 min). Owner:
   "i think we should shorten it from 1min to 30 seconds". room_mover.ROOM_FRESH_MIN 0.5 (was 1 since 2026-12-04): a
   room any PC crawled completely in the last 30 s isn't crawled again when a channel starts. Runner-side only.
137. **No Esc after a buy in a crawled shop (2026-12-10)**: Brahma's buy at ch31 FM1 (20:02 CST) went through the
   room crawl (the fast buy's click missed: the room's view was from before the patch, signs drawn 6 px left since);
   the crawl closed the shop with Esc, which after a buy's boxes opens the game's menu instead (9 such closes that
   day, each right after a buy). Owner: "it wasn't smooth ... see if theres anything that we need to fix", then "Fix
   both, restart". room_crawler.close_read_shop: after a buy (AFTER_BUY) LEAVE STORE's middle at once, never Esc, as
   the fast buy's leave. The traders' room_views.json entries learned before the patch were moved 6 px (dx -6) by hand
   once, so fast buys find their shops again. Runner-side only.
138. **Brahma buyer only, Counterfeits off for the storage lesson (2026-12-10)**: owner: "keep brahma as just a buyer
   only. stop the runner and keeper for counterfeits and record me as i show you how to use the storage to do inventory
   management. so in this time period only 1 account is buyer seller and that is brahma". Config "role": "buyer_only"
   (traders.role): the account is the buyer even as the only live account (the server says "both"): no store of ours, it
   waits in the Entrance for orders, what it buys stays in its inventory. Set on Brahma (:11); Counterfeits' (:8) keeper
   and runner stopped at 20:20 CST, its game left open for the owner. Runner-side only.
139. **Storage (2026-12-10)**: the owner stored 22 stacks with the Storage Keeper on Counterfeits (:8, 20:31-20:32 CST,
   recorded: clicks, screenshots, packets) and took 5 out: "it takes 100mesos to put in. so in the future you can do
   this. to have inventory management ... see if you got all of that can replicate it and then we can push and merge
   it", "there should be packet data for this too so find it and utilize it". storage.py: Scrooge's window opened from
   the Entrance (his name tag found on screen, double-clicked), a stack put in or taken out by its cell (our tab's items
   in slot order; what's stored in the order it went in), each cell's tooltip name checked first, the boxes' Enter;
   each step done only when the game server's own messages say so (the slot emptied and 100 mesos less; the item back
   in a slot). What's stored is kept in logs/storage.json (the storage's own messages aren't recorded). Replicated live
   on :8 20:41: 2 stored, 2 taken out. Not called by the runner yet: when to store what is the owner's to say.
   Then: "make sure when you use storage to use humanized speed, you went lightning fast. so just a variance top 90
   percentile fast not unhuman fast": every step at sr.RUSH (the buy trip's top-10% timings), a look at each box
   before its Enter; "you don't have to constantly reclick the tab. you stay in that same tab until you switch it":
   the tab clicked only when another is wanted (storage.switch_tab). Live 20:44: 3 in, 3 out, one tab click.
140. **Storage rules, run by the traders (2026-12-10)**: owner: "for any tabs we have if the two accounts that are
   active have >= 50 items added together, they both have to store until they have 15 items in that tab. they should
   choose the most expensive items to store first. and the only time you take it out is if you are going to list a shop
   and you don't have enough items then you take out until you have 25 of that tab again the cheapest first ... if you
   have just 1 account and they are both buyer and seller, you always store if you have >25 slots to 15 slots ... you
   withdraw up to 25 full in all slots if you don't have atleast 18 to list the store", "use packet data whenever
   possible. only fall back on ocr if there is no packet data". His answers to the questions: counted in slots; two live
   accounts store at 51+ together in a tab ("to keep it consistent with the one account over 25"); one live account
   alone (Illusionists as buyer only too) at 26+; everything held is for sale; priced by unit fair (equipment: each
   copy by its stats); whichever account is about to list its store with under 18 items takes out; "make sure you can
   always be interrupted by a buy order"; storage scrolls past 30 cells; Equip, Use, Set-up, Etc only (not Cash/Deco);
   the server keeps it, the Buyers tab shows it; "just the buyer tab each accounts one liner ... have one that says
   doing storage".
   - Packets: the Storage Keeper's messages found in client-server's full recording (build 0x6B18B39C): S storage 0x568
     (mode 0x18 his window opening: every tab's stored list and the storage's size; 0x0D/0x09 the answer to a put/take:
     that tab's new list), C storage_request 0xF7 (5 put: slot, item, units; 4 take: tab, index, units; 8 close).
     packet_shop.parse_storage / parse_storage_request, the Feed follows them; MapleMarket's proxy records them from its
     next restart, client-server's recording (packet_shop.DisplayFeed) meanwhile. From packets: what's stored, the
     window open and closed, each step done (his answer), our inventory and mesos. OCR only where there is no packet:
     Scrooge's name tag to click, the count/fee/recover boxes and "You cannot store this item." (the item then
     skipped), and, without packets, the tooltip check and the window's words.
   - storage_policy.py: to_store (per tab over the line: the dearest first down to 15, as many as the storage's free
     slots), to_take (under 18 in the four tabs: the cheapest stored first, each tab back to 25), tick (the window
     opened once, re-planned from the game's lists after every step, stopped at once for a buy order, the window
     closed, the account's line "doing storage" meanwhile). task_runner: in the orders-only trader's turn before its
     store (the buyer's wait, the seller's setup), never with an order waiting. "All" lists each tab in turn: an item
     past the 30 cells in view is scrolled to (the wheel, one row a notch).
   - Server: buyers.py storage_state / storage_events, POST /api/storage (each account's storage after a trip, and
     its puts and takes); the Buyers tab: a Storage line per account, Holdings' Where column (inventory / storage),
     stored stacks held but not in the tabs' slots; the stock record carries storage's rows.
   Live on :8 21:18-21:24: 14 in and out with each step confirmed by the game's answer, one past row 6; the store rule
   on a test line stored the two dearest (Steel Slain, Black Napoleon), the take rule took the two cheapest scrolls;
   everything put back as the owner left it (his 17 scrolls stored).
141. **Storage: one character's own slots, storage before its store (2026-12-09 22:00 CST)**: owner: "any time any
   character has 26 or more slots used in any tab. other than nx, you put items in to storage until you have 15.
   instead of doing two characters coordination. so you can just remove the two characters coordination part. its all
   just one character and their storage and slots fullness that matters"; "you do this before you set up a store ...
   storage first then store second. as long as you have enough items for store after storage is done". Replaces 140's
   two-account line (51 together, and the beats' memory of it, storage_policy.seen): storage_policy.to_store stores a
   tab of 26+ (Equip, Use, Set-up, Etc) down to 15, dearest by unit fair first; a seller about to list keeps 18 in the
   four tabs for its store (keep=LIST_MIN). The take-out rule (under 18 before listing: cheapest first, each tab back to
   25) and the order (the storage step, then the store's setup; a buy order first of all) as in 140. Also from the
   first evening live: to floor 1 by its portal and his tag read once it holds still (storage.open_window); the Buyers
   tab's listed count by store slots (two copies of an item, one span: Illusionists 18 listed showed 16/18); a star or
   bullet set in storage one unit (Illusionists' Tobi sets made its holdings 11,017m).
142. **The store's slots: equipment and stars first, the cheapest first; storage keeps the dearest (2026-12-09 22:20
   CST)**: with storage on, owner: "shop listing priority is always now: 1. all the equipments (all 18 if you can) pull
   from storage to get to 18 if you need. AND any non-stackable use tab. so like stars 2. then scrolls, etc 3. then NX";
   "we try to list the cheapest items first. so we store the most expensive ones. but we still list it from most
   expensive to cheap"; asked: which 18 pieces, "the cheapest"; which equipment stored first, "the priciest first";
   scrolls and Etc, "scrolls first then etc"; the fullest tab first (134), "no its now always equipment first".
   store.list_order: equipment and star and bullet sets, then the stat scrolls, then the Etc items and the rest, then
   the NX, each the cheapest by unit fair first (replaces 28's and 2026-12-02's one tier by mesos back, and 134's
   fullest tab first; the NPC-only items still last; the store still shows its rows the dearest first). Storage
   (storage_policy): a seller about to list keeps 18 equipment and star and bullet sets, the dearest stored; before
   listing with under 18 of them, the cheapest stored come out up to 18, then 141's take-out (under 18 items: each tab
   back to 25). Then (23:10): "in terms of listing for equipments, there is no need to try to avoid duplicates. just
   list the cheapest 18 you can get": equipment copies alike may stand side by side (the 2026-11-27 one-of-each rule
   now for NX, star and bullet sets and Set-up items only). Then (23:40): "and with stars just like equipments you can
   list them no quantity restrictions": star and bullet sets too; the one-of-each rule for NX and Set-up items only.
143. **The server swaps buyer and seller by fullness only at 29 (2026-12-09 23:25 CST)**: the server made Illusionists
   the buyer at 22:26 because Counterfeits "was full (25 slots in a tab)" while storage only starts at 26. Owner: "lets
   do server swap only at 29. because we can do storage now if we need to". central_server.FULL_AT 25 -> 29 (= MUST_AT):
   the buyer at 29 in a tab swaps with a live seller under 29; ROOM_AT (20) no longer matters for that swap (the
   short-stock and mesos swaps keep it). The keeper's wait for buy/sell runners was fixed the same evening (4bffa04).
144. **Storage: the stackables first, star and bullet sets last (2026-12-09 23:30 CST)**: Brahma's first trip (Use 30 ->
   15, the dearest first) stored its Steely and Kumbi sets and five Wooden Top sets. Owner: "store the most valuable
   single item fair value stackable first. so you earlier store steelies. don't do that. just store the scrolls before
   stars. as again you are looking to list stars and equips before scrolls". storage_policy._store_first: the
   stackables (scrolls, Etc), the highest unit fair first, then equipment and star and bullet sets (dearest first) only
   if a tab still needs it to reach 15; the same order when storage is nearly full.
145. **Storage reorganized at every trip (2026-12-09 23:31 CST)**: owner: "when you are at storage, you don't just put
   in but you reorganize to get to the 15 slots. so you can withdrawl what doesn't belong there the most. so in brahma
   situation he should withdrawl steelies and stars and put in expensive scrolls as a priority". storage_policy.to_swap:
   in each tab, what belongs in storage the most (144's order: the dearest stackables, then equipment and star and
   bullet sets) put in for what belongs there the least, taken out, while the held one belongs there more; the counts
   kept (one put, one take). Done at the end of every trip (at most 30 swaps, a buy order first), and a trip of its own
   when equipment or a star set is stored while a stackable is held in that tab (misplaced); other swaps only when at
   storage anyway.
146. **Scraper sets regrouped by who ran (2026-12-10 00:00 CST)**: owner: "can you adjust the scrapers into 2 categories.
   everything that was running for last 12 hours is one and the other is the other. i had to switch it up because of
   something earlier". The 15 that crawled 12-09 13:10 CST to midnight (old set 1 with home-1-D, mini-6.1, mini-8.1 in
   place of home-1-C, mini-6, mini-8) are set 2 (8 AM to 8 PM); the other 15 are set 1 (8 PM to 8 AM, on now), since
   the owner swaps every PC to them now. HOME-1: B C E / D F G.
147. **Each equipment sale matched to its own copy by serial (2026-12-09 23:55 CST)**: owner, on the Buyers tab's
   Realized profit row Counterfeits' Blue Sauna Robe paid 560,000, sold at 112,999 (-450,390): "investigate this loss.
   what happened", "was this a records issue or a fair price issue or a item selection when listing issue", then "yes
   build it". A records issue: by the server's reads of our store, the 560k copy (serial 94f8925f…) sold 12-09 00:20 at
   1,369,999 (+768,900) and the 112,999 sale was the copy bought 12-09 18:40 at 9,000 (+100,610); a copy bought 12-01
   at 24,999 was read in our store once (77,699, 12-01 23:57) and never again, no sale logged, and lots_of (each sale
   to the oldest unit of its item) pushed every later sale one copy back. Now: the store's opening keeps the game
   server's own list of its slots with each copy's serial (packet_shop.store_slots, store_policy.save_open_rows); a sale
   (the SOLD list gives its slot) is logged with its copy's serial (slot_serial); buyer_report sends buys' and sales'
   serials; buyers.lots_of gives a sale with a serial to that copy (the store's time on it), the others to the oldest
   unit no serial sale takes. Past sales: tools/backfill_sale_serials.py (our store's listings at the sale's price in
   that opening, from GET /api/rows) into logs/store_sale_serials.json. A copy gone without a sale stays held.
148. **mini-8.2 in place of mini-8 (2026-12-10 00:15 CST)**: everythingbread168 (mini-8 :5, machine mini-8-5) was blocked
   by Nexon 2026-12-09 13:09 and its display deleted; owner: "i made it a new account so it shoould be mini-8.2 and the
   everythingbread is now defunct". mini-8-7 (:7) shows as mini-8.2 and takes mini-8-5's place in set 1; mini-8-5 is
   off the PCs tab (PCS_RETIRED).
149. **Every sandbox identity unique and consistent (2026-12-10 00:35 CST, linux-home-2)**: owner, after the audit showed
   the identities made before 2026-12-05 had no Windows user or LAN address of their own (the PC's login 'main' and
   pasta's 10.0.2.15, the same in each) and two claimed a B760 board and "UHD Graphics 730" this PC's Core Ultra and card
   can't have: "ok we make sure all wayland sandbox are unique and different from each other but consistent with the actual
   identity piecies are all reasonable and consistent". sandbox_identity.rehardware now redoes only what doesn't fit or is
   missing (misfits), and with --force renames a played profile folder (registry and the launcher's download path).
   Done here with --force, each sandbox stopped first: Counterfeits (:8) and Illusionists (:9) board, BIOS, install date,
   graphics name, Windows user, LAN; linux-home-2-F (:7) and linux-home-2-G (:10) Windows user and LAN only (their boards
   already fit). linux-home-2-I (:6) and Brahma (:11) already fit. After: every identifying value differs between the six
   (user, LAN, machine-id, MAC, host name, GUID, router MAC, board serial, RAM, install date); display_walls "nothing
   shared"; :7 and :8 audit all PASS. Board models repeat (B860M D3HP on four), as real boards do.
150. **A launcher patch waited out, not restarted round (2026-12-10 00:45 CST)**: B (:5) and E (:9) signed in on new
   exits but the launcher showed UPDATE (Classic World's 12-09 patch) where PLAY stands; the runner knew only PLAY and
   DOWNLOAD, said "no PLAY" and restarted everything for 15 min. Owner: "if there is a patch or update or download you
   let it finish and then immediately continue not stall or restart when you pressed update or download". UPDATE (left,
   upper half only) is taken as DOWNLOAD; "Verifying" is waited for like a %; the keeper's waits_on_purpose counts "the
   launcher is downloading the game" lines, so no no-room restart mid-patch.
151. **At storage, a tab over 15 stored down to 15, not swapped one for one (2026-12-10 01:00 CST, linux-home-2)**:
   Counterfeits' 00:47 trip stored 11 pieces of equipment (Equip 26), then, at storage anyway, swapped 5 dearer scrolls in
   for the 5 cheapest stored ones with Use at 25; one buy later (Use 26) its 00:50 trip stored all 5 again: 10 steps and
   500 mesos for nothing. Proposed: "while at storage, if a tab holds more than 15, store it down to 15 instead of trading
   one for one. Take things out only when the tab is at 15 or fewer"; owner: "Yes, fix both". storage_policy.tick: when not
   about to list and not taking out, every tab over DOWN_TO stored down to it (dearest first, as to_store) before the
   swaps; a seller about to list keeps what it lists (no storing down, swaps as before). Also: the game's answer checked
   by units (storage.moved), so a put onto a stored stack of its own kind is no longer logged "ANOTHER ITEM" (two at 00:48).
152. **Equipment out of storage before listing; the shop named by what it lists (2026-12-10 01:30 CST, linux-home-2)**:
   owner: "if you are going to list a shop and you can have 18 equipment items but some are in your storage, you are going
   to the storage then getting them right to list. Thats how i want it to be." It was so (storage_policy.to_take, GEAR_MIN
   18: the seller's trip before its store's set-up takes the cheapest stored equipment and star sets out up to 18) except
   when that trip came to store an overfull tab: then nothing was taken out until the next set-up. Now a seller's store
   trip takes them out too. Star and bullet sets count toward the 18 (they are listed with equipment first). And: "if all
   i sell is equipments then shop name is \"Equips\", same with scrolls \"Scrolls\", Nx as \"Nx\"" (store.store_name, by
   the plan count_listable makes before the store is named); a mix keeps the account's name (Counterfeits "Low",
   Illusionists "Cheap", else "Items"); star sets alone are not "Nx". Then: "and same thing if all equipments is sold out
   then you take out scrolls until you have enough or even a full scrolls 18. then etc then nx. and again you only name it
   that if its only that category in your shop": holding under 18 in the four tabs after the equipment, the stored
   scrolls, then Etc (and other Use and Set-up items), then NX are taken out, each the cheapest first, until 18 are held
   (storage_policy.to_take, TAKE_ORDER; was each tab back to 25, any kind). The name only when one kind is listed.
153. **No restart while the launcher's download moves (2026-12-10, mini-10)**: mini-10.1 (:6) clicked PLAY and the 12-09
   patch downloaded after it; at 28% and moving, the runner's 30-s look at the VPN exit (curl to 1.1.1.1 through the
   tunnel the download filled) said "reached nothing": ExitDead, everything restarted, the keeper's own look agreeing.
   The cut-off update left UPDATE in PLAY's place, and two more starts ended in account_fix_stuck until the owner's
   UPDATE by hand. Owner: "you shouldnt interrupt it and restart it when its downloading. make sure the code is updates
   that is the case". After PLAY the exit is looked at only once the % has stood still DOWNLOAD_STALL_S (180 s), and the
   wait runs past UPDATE_MAX_S while it moves; UPDATE seen again after PLAY is clicked like PLAY again (_update_button,
   the same place 150 uses before PLAY); "Verifying" waited for after PLAY too. The keeper restarts nothing but a GPU
   hang while the runner's log has a new "downloading"/"updating the game (NN%)" line within DL_STALL_S (180 s): no
   dead-exit, moved-exit, no-room or failed-fix restart. 150's waits_on_purpose stays as it was.
154. **Minimal test suite (2026-12-10).** Owner: "i want a minimal test suite". Cut dead and duplicate tests, merged small
     ones into the test covering the same code, dropped source-text greps and constant pins. Kept every switched-off
     feature's tests ("i might bring them back. like sales quote list tabs are important to me. and patrol, etc.").
     Mac and Windows retired for good ("yes mac and windows retired for good"): their live scripts cut, with
     order_now_live.py ("no i don't anymore"). Offline 190 -> 160 files, all passing; live scripts 61 -> 10.
     Plan: research/test_trim/PLAN.md.
155. **The fair: the lower of the formula's and the credible low; the 3 h price-down over our bid only; the 1M filter
     (2026-12-10 ~09:30 CST, linux-home-2).** Owner, after the Dark Cleave bought at 1.3M (fair 2.5M, 24 identical asks
     from 2,005,000): "i want equipments to be liquidated fast. but not fitted against the lower of a bargain buy";
     then "set that as our fair just going forward for all items so buy triggers also get filtered from it ... its just
     fair and the usual adjustments to fair"; on the backtest: "ok so fair = lower of today's and the credible low and
     we fix the 6 hour discount cut" (it is 3 h since d6cd347); "for all items we don't trade it if sales N * fair <=
     1mil"; "build all 3 but add that the filter is for all non-nx items. nx items doesnt have a 1M filter".
     - Credible low (fair_formula.credible_low): the other sellers' offers read in the window (items 60 min, equipment
       copies 24 h) and not seen sold, each seller's cheapest, over our buy limit on the formula's fair, the cheapest
       with another within 10% over it. Items: the server's memory (low_offers.Store.credible); central_server.feed_cl
       rewrites the feed every 5 min (fair_formula / cl kept; an NX piece not under its coupon floor) and /api/feed,
       the claims' prices and the Buyers tab serve it. Equipment: the refresh's table carries each group's "cl"
       (sales_fair.asks_of's 24 h copies); equip_feed.price takes the lower, every rule after it on that fair.
     - store.equip_fair after UNSOLD_H (3 h): min(fair, cheapest live ask over our bid, cheapest unsold over our bid).
     - buy_rule.traded_enough: no buy when sales N (4-day half-life, as of now) x fair <= 1,000,000, every item but NX
       (kind NX piece of group NX; stars are filtered); equipment by its copy's N (equip_feed.decide).
     - Backtest (all_7d.db 12-02..12-10, buys 12-05..12-09 07:12, a lot sells when another seller's identical sale is at
       or over our list; every variant with the price-down fix): today's fair +105.8M revenue less spent (1,656 trades,
       185.7M spent, 186 lots unsold); credible-low fair +108.0M (1,343, 139.5M, 0 losses); with the 1M filter +108.7M
       (1,271, 136.7M, 119 lots unsold). The credible low as the fair outright: -441.7M (NX asks over their sales).
156. **Dual sellers: the buyer keeps a store too (2026-12-10 ~08:45 CST, linux-home-2).** Owner: "lets set this up so
     that both buyer sellers are selling. but one of the is priority buyer. so only they will close shop and go buy when
     buy trigger comes except when its 250k or more", then "so a dual seller logic". central_server.DUAL_SELLERS (on):
     the trader state says "dual", and the buyer (traders.no_store false) sets its store up between orders, closes it
     for each buy trip and sets it up again after, as the seller does; holding nothing, it stays in the game (no logout).
     The routing is as it was: a room goes to the buyer first; a seller only on a room with an order expected to make
     HOT_PROFIT (250k) or more (a race), or one the buyer can't take (its mesos short, its tab full, it handed the order
     back). The short-stock swap is off (both stores list what they hold); the full and mesos swaps stand. Config
     "role": "buyer_only" still keeps no store. The Buyers tab says "priority buyer (and seller)".

157. **Dual sellers take turns (2026-12-10 ~10:05 CST, linux-home-2).** Owner: "for 2 seller logic, lets have it they
     alternate who goes for buy order if they can alternate. instead of just one priority buyer". central_server.TAKE_TURNS
     (on, with DUAL_SELLERS): a room goes first to the live account whose last trip is the oldest (traders.trip_at, stamped
     to the millisecond whenever claim_orders hands it orders; never on a trip: first; even: the most room, then the most
     mesos), not to the buyer. One that can't take the room (mesos short, its tab full, tried before) leaves it to the
     other and keeps its turn for the next room. HOT_PROFIT (250k) rooms are still raced by every account that can. The
     buyer label stays (the full and mesos swaps still move it; the buyer holding nothing still stays in the game) but no
     longer decides who goes. The trader state carries "turns" and "next_turn"; the Buyers tab says "buyer and seller,
     taking turns" and marks the one that goes next. Server-side only: no runner restart. To go back to one priority
     buyer: TAKE_TURNS = False.

158. **Three accounts live: one buyer and two sellers (2026-12-10 ~10:35 CST, linux-home-2).** Owner: "i want to set it up
     where i can have all 3 buyer sellers running", "with 3 accounts i want 2 sellers and 1 buyer". central_server._dual:
     dual sellers (156) and taking turns (157) hold only while exactly two accounts are live. With three, the server's
     buyer (chosen_at, as before) keeps no store and waits in the Entrance; every room goes to it first; the two sellers
     keep their stores and buy only HOT_PROFIT races or rooms the buyer can't take (the roomiest of them); the
     short-stock swap is back on with the full and mesos swaps. Back to two live: dual sellers taking turns again.
     Server-side only (the runners read "dual" from the server).

159. **Three accounts live: all three sellers, taking turns (2026-12-10 ~11:00 CST, linux-home-2). Replaces 158.** Owner:
     "i actually don't mind having 3 seller logic. where all 3 are sellers and there is one that is priority buyer that
     alternates. lets keep it that way". central_server._dual is DUAL_SELLERS again, however many are live: every live
     account keeps its store, and each room goes to the one whose last trip is oldest (157) of those that can take it;
     HOT_PROFIT rooms are raced by all. 158 (one buyer and two sellers) was live on the server from 10:56 to this
     deploy. Server-side only.
160. **No equipment copy under 100,000, the two base copies too (2026-12-10 ~12:00 CST, work-1)**: Counterfeits sold a
     base Pansy Earrings bought at 18,500 (order 3568, 01:21 CST: fair 61,768, bid 26,027) for 18,799, by the 3 h
     price-down (the cheapest identical copy listed over our bid). On the live table its fair is 44,444 (the credible
     low; the formula's 60,909) and its bid 18,699, with other sellers' copies at 18,799 and 18,888: a buy at the bid
     sells for a few hundred over it. Asked "but we don't buy any equipments under 100k now right", told of the 12-05
     exception, the owner: "Yes, drop the exception". equip_feed.BASE_ANY_FAIR is empty: Pansy Earrings' and Blue Sauna
     Robe's base copies need MIN_FAIR (100,000) like every copy (was: any fair, 2026-12-05). PC-side only: the scrapers
     judge each copy with equip_feed.decide (buyer.on_page) from their next start; no server deploy.
161. **An offer needs 15,000 profit, every kind and NPC lots too (2026-12-10 ~12:15 CST, work-1)**: owner: "also im going
     to increase minimum profit needed from 10k to 15k for all buy order across everything". buy_rule.MIN_PROFIT 10,000 ->
     15,000 (the units we'd buy, at our list after the fee: scrolls, Etc, NX, star sets, equipment) and buyer.NPC_MIN_PROFIT
     10,000 -> 15,000 (a lot bought for the NPC: at 25% under its NPC price it now takes 60,000 there, at half price
     30,000). 95's 10,000 (2026-12-07) is replaced; 81's 15,000 (2026-12-03) is back. PC-side only: the scrapers judge
     each offer with it from their next start; no server deploy.
162. **TEMPORARY: an offer needs 50,000 profit, NX 15,000 (2026-12-10 ~13:20 CST, linux-home-2)**: owner: "ok i want to add
     a temporary thing min 50k profit to go on buy trip implement that until i say otherwise for all trades", then "only
     exception to this is nx. nx is still min 15k". buy_rule.MIN_PROFIT 15,000 -> 50,000 (stat scrolls, Etc, Use, star
     sets, equipment copies) with buy_rule.MIN_PROFIT_NX 15,000 for an NX piece (buy_rule.is_nx: a feed row of group NX;
     stars and bullets are not), and buyer.NPC_MIN_PROFIT 15,000 -> 50,000 (an NPC lot: at 25% under its NPC price it now
     takes 200,000 there). Until the owner says otherwise: then MIN_PROFIT and NPC_MIN_PROFIT back to 15,000 (161). The
     scrapers judge offers with it from their next start; the buyer/sellers decline an order under it before the trip
     (buyer.order_units) from theirs. No server deploy.
163. **Minimum profit per unit, by kind; NPC lots 25,000 (2026-12-10 ~17:00 CST, linux-home-2). Replaces 162.** Owner: "I
     want to set minimum profit needed per trip (by trip i mean per unit, so for stackable 1 unit is 1) and it is set at
     25k for NX, 50k for Scrolls and ETC and all others, 100k+ for Equipments and Stars"; asked whether a lot of 3 units
     bringing 20,000 each (60,000 together) is skipped: "Per Unit"; "Lots bought to sell to NPC set it to 25k minimum";
     "Yes fully replace the 50k rule thats we set today". buy_rule.lot_pays now asks ONE unit bought at the price to bring
     buy_rule.min_profit at our list (list_profit of 1, after the fee), whatever the offer's size: MIN_PROFIT_NX 25,000 an
     NX item (buy_rule.is_nx, widened to every cash item: an NX piece of group NX or Pet, an NX stackable such as a
     Megaphone, Mystery Fashion Crate or slot film; star sets are not), MIN_PROFIT_TOP 100,000 an equipment copy or a
     star set (207xxxx), MIN_PROFIT 50,000 the rest (stat scrolls, Etc, Use, bullets). buyer.NPC_MIN_PROFIT 25,000, a
     whole NPC lot's (at 25% under its NPC price it takes 100,000 there, at half price 50,000). So a stackable whose one
     unit can't bring 50,000 (a fair under ~52,000) is never a buy, however big the offer. The scrapers judge offers and
     the buyer/sellers check orders (buyer.order_units) with it from their next start.
164. **Fair = min(sales median, quote median / premium) for every kind but NX; credible low 15%, none for NX; equipment
     3 identical sales (2026-12-10 ~17:00 CST, linux-home-2).** Owner: "I want fair price to now be the lower of median
     sales and median quotes for all items except NX", "quote median should be divided by preimum and then used. so min
     (s_med, q_med/prem)"; with only one of them: "then you use the only 1 it has"; "Fair value should include credible
     low which is 2 offers in the last 60min for all other items and 24h for equips that are above the minimum buy target
     and is within 15% of each other. instead of 10%"; "yes on whatever the buy limit for new fair is"; "NX has no
     credible low either and no, NX has no band. its just fair + s-curve"; "for equipments, we will increase this to 3
     identical sales minimum going forward from 2". fair_formula.fair_min / fair_of: scrolls, Etc, Use, star sets and
     equipment copies take the lower of the two medians (S, and Q over the kind's PREMIUM); NX items keep the blend
     (fair_formula.fair, w = Ns / (Ns + 0.1 Nq)). The server's refresh (research/lean/sales_fair.fair_at, by
     fair_formula.kind) and every PC's equipment table (equip_feed.price) use it. fair_formula.CL_BAND 0.10 -> 0.15 (an
     offer counts when another is within 15% over it, exactly 15% included), over our buy limit on the new fair; the
     server's feed_cl leaves NX items (buy_rule.is_nx) as they are. equip_feed.IDENT_MIN 2 -> 3. The equipment chance
     factor (point 4: N / (N + 2) -> N / (N + 1)) is NOT changed: owner, "i am actually thinking of removing this all
     together. so we can build everything else out, implement it and then we can back test ... no n/n+a, n/n+1 and
     n/n+2 with all the new logic first": equip_feed.CHANCE_A stays 2 until that backtest. Server deploy (the refresh
     and feed_cl) and the runners' restart the same evening.
165. **A shop worth the trip: its offers' expected profit 100,000+ together, each at half its minimum (2026-12-10 ~17:30
     CST, linux-home-2).** Owner: "if the entire store's combine potential trades expected profit is >=100k, then you buy
     it as well. so if theres multiple slots that are potential trades with expected profit. and then profit needed to be
     considered is half of what usually you need for 1 trip per unit. so say there is 10 nx items that have expected
     profit of 13k, then that is 130k of edge in a shop you go. or if its stackable and each per unit is 25k or higher and
     theres 5 then there is 125k then you go ... so its also per shop"; "npc lots separate"; "if some are gone you still
     buy what you agreed to go buy. an in order from most expected profit"; "the half-minimum offers has to satisfy the
     s-curve too". buy_rule.SHOP_MIN 100,000, SHOP_SHARE 0.5: in one shop (buyer.on_page; a shop read on the screen page
     by page keeps a running total), every offer at or under its S-curve bid (equipment: its table's bid) whose one unit
     brings SHOP_SHARE of its kind's min_profit or more (NX 12,500, scrolls / Etc / Use 25,000, equipment and stars
     50,000) counts with all its units' expected profit, the ones over the full minimum too (sent at once as before); once
     the total reaches SHOP_MIN the half-minimum ones are sent as orders of purpose "shop", each with the shop's total.
     NPC lots are not counted. The money account takes a "shop" order at SHOP_SHARE (buyer.order_units) and doesn't ask
     the shop's total again (what's gone is gone, the rest bought). In the shop the most profitable order is bought first
     (room_crawler.next_order, since 2026-12-04; now also the screen's careful way, buyer._orders), and when our mesos
     don't cover a batch the most profitable listings go first (traders.split_whole). PC-side only: the server keeps an
     order's purpose already; it still picks the next room by its best single order. tests/test_shop_total.py.
166. **Rooms by their orders together, fairs every 15 minutes, the website on the new rules, Deviation and Equipment tabs
     retired (2026-12-10 ~17:45 CST, linux-home-2).** Owner: "you can push and deploy and have the entire website
     updated as well. this should reflect all account buying and selling and what is coordinated and shown in the
     websites. everything. also let set up the server to update fairs every 15min instead of 30min. when done restart
     runner and have buyer seller relist their shops"; then "you can just retire the equipments and deviations tab. keep
     the code but we don't need it anymore". The server's next trip (central_server.claim_orders, _hot_claims) is the
     room whose open orders together are expected to make the most (_best_room), the room of the best single order
     before; racing stays an order of HOT_PROFIT (250,000) or more. mm-refresh-fair at :05, :20, :35 and :50
     (deploy/setup_refresh_server.py JOBS; ~20 s a run). The Deviation and Equipment buttons hidden on every page
     (data-retired; their pages, data and the on-request rebuild, mm-refresh-tabs, kept). The Fair tab says how the fair
     is made now (min(S, Q / premium) but NX, the credible low) and shows each item's "Fair from"; the Buyers tab marks a
     "shop" or "npc" order and states the buy rule and the coordination.
167. **A room is raced by its orders together (2026-12-10 ~17:50 CST, linux-home-2).** Asked whether a room whose orders
     together bring 250,000+ should be raced by every account too, or only a single 250,000+ order; owner: "Room total
     too". central_server._hot: a room's open orders together expected to make HOT_PROFIT (250,000) or more, or one of
     them alone, go to every live account that can take them (route_room; _hot_claims for a room another account has
     claimed); under it together, by turns as before.
168. **Minimum profit a unit 20,000 NX / 40,000 the rest / 80,000 equipment and star sets (2026-12-10 ~18:00 CST,
     linux-home-2).** Owner: "lets reduce it to 20k 40k 80k for the minimum profit instead of 25, 50, 100 push and merge
     and deploy". buy_rule.MIN_PROFIT_NX 20,000, MIN_PROFIT 40,000, MIN_PROFIT_TOP 80,000 (163's 25,000 / 50,000 /
     100,000); a shop's offers count at half of them (SHOP_SHARE: 10,000 / 20,000 / 40,000), SHOP_MIN 100,000 unchanged.
     NPC lots keep their own 25,000 a whole lot (buyer.NPC_MIN_PROFIT; not among the three named).
169. **Equipment worth 60,000 or less goes to an NPC; everything NPC-bound sold before the next store (2026-12-10 ~18:12
     CST, linux-home-2).** Owner: "any equipments worth 60k or less just designate it as npc sell. and before next shop
     list sell all the npc items". store.NPC_EQUIP_MAX 60,000: an equipment copy whose fair (its own, by its stats:
     equip_feed.price, the credible low included) is 60,000 or less is never listed and is sold on an NPC trip
     (store.cheap_equip, npc_sell, npc_bound); a copy with no price (no table, under 3 sales like it) is not. One-off:
     the first NPC trip after npc_trip.SELL_ALL_FROM (2026-12-11 00:12 UTC) goes whatever it brings (sell_all_due);
     once one is logged in logs/npc_sales.jsonl after it, NPC_TRIP_MIN (25,000) again.
170. **Before listing, every stored stack of what we list comes out (2026-12-10 ~18:50 CST, linux-home-2).** Owner: "when
     an account decides to list an item, it makes sure it gets all stacks of that item from the storage so it doesn't
     just half list". storage_policy.to_take (a seller about to list): first, each stored stack of a stackable (scrolls,
     Etc, Use, Set-up; not equipment or star and bullet sets, one each) that we also hold and that has a fair is taken
     out ("rest"); it joins the held stack, so it takes no slot and doesn't count toward the 18 / equipment rules after
     it. No case of a half listing was found on linux-home-2's three traders before this (160 listed scroll and Etc rows
     since storage began, 12-09 20:00, checked against the storage steps).
171. **Storage keeps room for buy orders (2026-12-10, HOME-1)**: owner: "counterfeits has 30 slots in use and storage
     spaces. so why didn't it free up some use slots. as if there is a buy order for use it won't be able to get it ...
     figure out the logic and improve it". Two causes besides 99057a1's wrong take-out cells: storage ran only with no store
     up, and a full tab gets no buy order for it (central_server.TAB_SLOTS), so a standing store was never closed for it;
     and a tab was stored down only at 26+, so one order could fill it from 25. Now (storage_policy): a tab is stored down
     at 21+ (under 10 free of its 30) to 15; take-outs never fill a tab past 20; a store standing with a 30-slot tab full
     (its rows counted) while storage has room is closed, stored, set up again (full_tab, at most every 30 min).
172. **Storage takes out and keeps only equipment our store would list (2026-12-10 ~20:00 CST, linux-home-2).** Owner, on
     which equipment isn't listed and why: "yes" (to fixing the take-out) "but i see that its not listing just the 18
     equipments but also scrolls so whats going on there". At 19:00 Counterfeits held 17 pieces, 4 of them NPC Blue Sauna
     Robes and 2 copies without a price, so storage took 1 out (to "18") and the store listed 6 scrolls while ~2.4M of
     priced equipment (a 830,000 Sai, a 325,000 Pan Lid, ...) stayed stored; Brahma and Illusionists the same. Now
     (storage_policy.listable): equipment and star sets count toward GEAR_MIN (18) and are taken out only when our store
     would list them: a fair known, not on the hold list, equipment not an NPC copy (store.cheap_equip / npc_only); where
     a tab is at OVER (20) already, a held copy it wouldn't list is stored first to make room ("room"); storing down and
     the swaps at storage put those in before any listable piece. Kept: the cheapest listable stored out first and the
     dearest stored first (owner, 2026-12-09: "we try to list the cheapest items first. so we store the most expensive
     ones"); asked whether equipment should go the other way.

173. **The NPC line reads the formula's fair, never the credible low (2026-12-10 ~20:30 CST, linux-home-2).** Owner: "ok so
     npc decisions should not take in consideration credible fair. fix that upgrade the code". Illusionists' 19:07 NPC trip
     sold four clean Blue Sauna Robes (formula fair 115,000; 8 sales at 110,000-150,000 in the 3 hours before) at 5,400
     each and a Black Napoleon LUK3 WDEF22 ACC4 (formula 100,000) at 13,200: the credible low (decision 155) had them at
     49,999 / 50,000 from two listings each read once 12-18 hours before, under decision 169's 60,000 line. Now
     store.cheap_equip (npc_sell, npc_bound, storage_policy's listable) compares equip_feed.price's "fair_formula" with
     NPC_EQUIP_MAX; the list price and the buy rule still take the credible low. 36 of 9,673 priced groups were over
     60,000 by the formula and under it by the credible low that evening.
174. **The buy line: 20% under the lowest other offer of the last 60 minutes (2026-12-10 ~21:00 CST, linux-home-2).**
     Owner: "also for the 30min low filter, make it 20% not 12.5%", then "and extend it to 60min". low_offers.LINE 0.875
     -> 0.80, LINE_WINDOW "30" -> "60": central_server._judge_order refuses an order (switch file low_line_on, on since
     12-09) whose price each is over 0.80 x the lowest other seller's offer of the same item (an equipment copy: same stats
     and slots left) read in the last 60 minutes; nothing to compare against: bought as now; an NPC order not judged. The
     Buyers tab's low column and section now show the 60-minute low ("Low 60m"). The stores' list price (list_rule,
     30-minute window, 2.5% / 5%) is unchanged.

175. **No storage trip while our standing store already holds what the take-out would bring (2026-12-10 ~20:00 CST,
     linux-home-2).** Owner: "feel like i just saw on restart the account go to storage and then did nothing. it shouldn't
     go to storage if it doesn't need to do a storage transaction. check that". At the 19:30 restarts Counterfeits
     planned "take 12" (6 pieces held, 15 more in its store still standing from before) and Brahma "take 2"; the walk
     closed each store, its rows came back, and both took 0 out, then set the store up again elsewhere. Now a take-out
     planned while our own store's window is up counts that store's rows as held (storage_policy.standing: the rows it
     opened with, less the units sold since): no trip unless it is still short; the runner takes the standing store over
     instead. Rows not known: no trip till the store closes.

176. **The buy line back to 12.5% under, on the 60 minutes (2026-12-10 ~20:30 CST, linux-home-2).** Owner, after the
     walk-through of how a falling run of asks walks the low down (each order the line refuses keeps its offer in the
     low; no floor): "no i like this, but lets set it to .125 instead of .2 and 60 min we'll still keep". low_offers.LINE
     0.875 (was 0.80 from decision 174), LINE_WINDOW "60" kept. The Buyers tab's Low 60m hint says 12.5%.

177. **Only NPC buys go to an NPC; every other NPC sale rule off (2026-12-10 ~20:15 CST, linux-home-2).** Owner, after
     the buy-back of what the 60k line and the name-picked Black Napoleon had sold: "ok so lets turn this sell to NPC off
     now. because we likely won't do it again. it was a 1 off. don't have it anywhere near live code except selling what
     was designated as npc buys". store.npc_sell is true only for a buy made to sell to an NPC (purpose "npc" in
     logs/buys.jsonl, the copy by its serial): equipment of formula fair 60,000 or less (decision 169, 173:
     store.cheap_equip, NPC_EQUIP_MAX), the owner's one-off serials (config.local.json's npc_only, store.npc_only, and
     npc_trip.owner_held's forced trips, also from task_runner), the one-off sell-all trip (npc_trip.sell_all_due,
     SELL_ALL_FROM) and the not-traded scrolls held (2026-12-06) are removed from the code. Storage's listable no longer
     has an NPC line (equipment with a fair is listable; decision 172 otherwise stands). A cut scroll held now stays,
     unlisted. Kept: an NPC buy's trip from NPC_TRIP_MIN, the sale of an equipment copy by its inventory place, and
     tools/npc_buyback.py (by hand only; it buys back a copy not bought for the NPC whose formula fair is over its
     price). Also fixed in passing: storage_policy.fair_of priced every equipment copy None (it gave equip_fair the
     copy's stats already read, not its record), so storage used the item's feed fair for every copy.
178. **Our accounts never set up their stores in the same channel and room at once (2026-12-10 ~20:50 CST, linux-home-2).**
     Owner: "when there is multiple accounts who are sellers especially all race for a buy order they all end up going to
     the same spot to try to open shop all together. you need to make it aware and not overlap". Seen that evening: the
     three live accounts raced for the 20:33 and 20:37 rooms (167's race), then all tried the room they stood in, or all
     went to channel 30 room 4's door spot; Brahma took it, Illusionists was refused after naming and stood with no store
     for 5 minutes. Now a seller claims a channel and room from the server before it tries there (central_server.
     claim_spot, POST /api/traders/spot; store.claim_room in try_here, try_last_spot and open_somewhere's loop): a room
     another account of ours claimed in the last 2 minutes (SPOT_CLAIM_S 120) is skipped for the next place; one claim
     an account, dropped when its search ends without a store; the server out of reach: tried as before. Sharing a room
     with a store of ours that already stands is still allowed (2026-10-16: "you don't have to avoid same channel or
     same room anymore"); only the setting up at once is kept apart.
179. **The buy price the lowest of three apart: the bid on the formula's fair, the credible low, the 12.5% line (2026-12-10
     ~22:30 CST, linux-home-2).** Owner, after the Steely crash's replay (12-08 18:26-18:50: 5 x 17.0M, then 14.5M and
     14.0M; the line at 12.5% was set to buy those two and not the 17.0M): "i feel like we have too many filters and
     discount logic all multiplied on each other now" ... "lets just split them out so its lower of those scenarios not
     combined". Found: the credible low (155, 163-164) lowered the fair the S-curve's bid is on, so after an ask just over
     our bid became the credible low, the next one had to be 20% under it, stricter than the line's 12.5%; the line then
     never decided, and the 14.5M and 14.0M offers were not bought (replay on today's rules). Now the most we pay is the
     lowest of: the S-curve's bid on the formula's fair (buy_rule.bid_fair: the feed's "fair_formula", the new-item cut
     as before; equipment equip_feed.price: on the formula's fair x the chance), the credible low itself (units_trigger's
     and limit_price's cap; the equipment bid's), and the server's 12.5% line on the 60 minutes (176, unchanged). The
     credible low counts only asks over the bid, so it never sits under it: in effect the bid and the line. Unchanged:
     the fair the stores list at and the profit an offer must bring at our list (the lower of the formula's and the
     credible low), NX (no credible low). Replays: Steely 11-11 to 12-10 2 more buys (the crash's 14.5M and 14.0M; the
     17.0M sets refused by the line even on that night's 21.75M fair), the Gloves Attack Scroll: Intermediate 1 more
     (1.48M, 12-05), 68 equipment items' month none changed, the clean CR2 Work Gloves 3 more (480k-650k, fair a day later
     650k-848k).

180. **mini-5.3 and mini-5.4 swap scraper sets (2026-12-10 night, linux-home-1).** The PCs tab showed mini-5.4 (set 2)
     crawling since ~10:00 CST and mini-5.3 (set 1) stopped; owner: "the one row swap it you knwo wahts runnign into its
     acutal runnign set". SCRAPER_SETS: mini-5-11 (mini-5.4) is set 1 (8 PM to 8 AM Regina), mini-5-10 (mini-5.3) set 2.

181. **Scrapers swap sets by themselves every 12 h (2026-12-10 night, linux-home-1).** Owner: "build the automation in the
     code that it automatically swaps it between sets every 12h" ... "test on 1 scraper with the automatic timer and see if
     it works. when testing looks correct push and merge and deploy and install a timer and get it fully set up". The
     server's clock and each PC's 2-minute timer (linux/shift_follow.sh) were there, switched off (no shifts_on), and
     shifts_on would also put the buyer/seller accounts on the clock. New: scraper_shifts_on in the server's data folder
     turns on the scrapers alone; the PCs tab says "swaps by itself: N of M PCs following" per set and marks "auto" each
     display whose PC's timer asked in the last 10 min. Tested on HOME-1 with a test plan: :5 stopped, its Mysterium
     sign-in moved to :7, :7 started (32 s). A PC still needs its timer once (linux/shift_follow.sh GROUPS --install).

182. **All scrapers swapped to the other set now (2026-12-10 ~22:10 CST, linux-home-1).** Owner: "are you ready to make all
     pc swap to the other set now". SCRAPER_SETS' two lists traded places: the 15 that rested 12-10 are set 1 (8 PM to
     8 AM, on now, so they run until 08:00), the 15 that crawled 12-10 set 2. Every PC's timer (linux/shift_follow.sh)
     stops the one and starts the other within 2 minutes of the deploy; a stopped display's tunnel goes down (4b07577).

183. **crestendo168 retired: mini-5.3 off the PCs tab, mini-5 :10 deleted for a new display :12 (2026-12-10 ~23:30 CST,
     mini-5).** Owner: "crestendo168 lets remove that gmail from the wayland made for it and i'll add another account to it
     instead. so you can fully deprecate all crestendo168 stuff"; told that a new account gets a new display (the rule above,
     "Displays: one account each"): "Yes, delete and build"; "and remove that row from pc tab". mini-5-10 (mini-5.3) is in
     PCS_RETIRED (its name kept in PC_NAMES); mini-5-12, :12 built from nothing (linux/new_display.sh 12 --machine
     mini-5-12 --delete-others 10, :10's Mysterium sign-in moved to mm12), takes its place in SCRAPER_SETS' set 1 as
     mini-5.5. Its Google account is the owner's to add. mini-5's shift timer looks after 11 and 12.

184. **Trader swaps go by the last 12 h in the game (2026-12-11 ~07:18 CST, linux-home-2).** Owner: "it should be based on
     last 12h who was most logged in longest gets swapped out". At a swap, the live buyer/seller account with the most time
     in the game over the last 12 hours goes off; the resting one comes in and takes its role. Replaces "the oldest start"
     (12-08). First use: Counterfeits (8.4 h of 12) off, Brahma in; Illusionists (7.0 h) stayed.

185. **The PC's own role reaches the server; a buyer-only account gets every order it can take (2026-12-11 ~07:50 CST,
     linux-home-2, 829be64).** Owner: "i thought when there is a buyer only and buyer seller that all order directly just
     go to the buyer and only the orders thats 250k profit or higher do all accounts go for regardless", "why don't you
     automatically coordinate what the pc sets and what the server knows ... build that simple communication and implement
     it". Each trader beat carries its config "role" (traders.role_set; a config change counts at the next beat). The server
     (route_room, _pc_buyers): a live buyer_only account is the buyer and every room it can take goes to it, turns or not;
     one it can't take (mesos, a full tab, tried before) goes to the others; HOT_PROFIT rooms still go to every account; no
     swap moves the buyer off it. With no buyer_only account live, the turns of 12-10 stand.

186. **Room skip tiers: every pass, every 2nd, every 4th, every 16th (2026-12-11 ~08:15 CST, linux-home-2).** Owner: "lets do
     every pass, 2nd pass, 4th pass and 12 pass now", then ~08:25: "ok i mean every 2nd 4th and 16th. not 12th" (12th was
     live ~10 min). central_server.SKIP_PASSES ((9, 1), (4, 2), (2, 4), (0, 16)): a room of 9+ points (shops standing + 2 x
     new shops of the last 30 min) every pass, 4-8 every 2nd, 2-3 every 4th, 0-1 every 16th. Was every pass / 3rd / 6th / 24th (2026-12-09). The points, the channels' turns and the rest of decision 97 stand.

187. [REMOVED by 190] **Gmail exits are recorded; one Google had a problem on is never used again (2026-12-11 ~09:00 CST, linux-home-2).**
     Owner, making new Gmails in a new display's Chrome on its VPN: "track which ip address i am using so i know if i run
     into a problem with that ip address we won't try it again", "in the record it can also show which email i made on which
     ip address for my references". tools/gmail_ips.py: `now N` notes the exit mmN has (as the internet sees it), `made EMAIL`
     the Gmail made on it, `bad` a problem on it, `list` the record. Private, never in the repo: ~/.local/state/maplemarket
     (gmail_ips.jsonl, gmail_bad_ips.txt) and the main checkout's logs/gmail_ips.txt. linux/vpn_netns.sh connect never
     resumes a listed exit and passes one over on every tunnel of the PC (up to 4 a connect); `now` exits 3 on one.

188. [REMOVED by 190] **A Gmail sign-up's tunnel may leave Canada, on a switch (2026-12-11 ~09:20 CST, linux-home-2).** Owner, after the
     Halifax and Oshawa exits both failed for a new Gmail on :13: "choose a less popular residential vpn address ip. like it
     can be anywhere in the world. but choose the ones you think are least used by other vpn users". `tools/gmail_ips.py
     anywhere N on` lets mmN take an exit in any country given by hand (linux/vpn_netns.sh allowed_cc), its sandbox too;
     `anywhere N off` puts it back to VPN_COUNTRIES (Canada, decision of 2026-12-02), which every other tunnel keeps.
     Least used, as chosen: a small town's only Mysterium residential node on a home ISP (Mysterium's public list), not
     the clusters of hundreds in one city (Yogyakarta, Vyshneve, Lisbon) nor a capital, in a country the sandbox has a zone
     for (GB, DE).

189. **Every trader's store: equipment and stars, then the whole Use tab, then Etc, then NX; storage follows it
     (2026-12-11 ~09:30 CST, linux-home-2).** Owner: "for all trader accounts the priority is equipments tab, use tab, then
     etc tab, then NX for sales. And it goes equips + stars then scrolls and all other use tabs stuff then etc then nx. if
     theres any items in the higher priority tab you should list them first. so brahma i see is listing etc items while it
     can list scrolls. fix the logic then push and deploy". store.list_order: the Use tab's other items (Black Sacks and
     the rest) join the scrolls, ahead of Etc and Set-up (they were with the Etc). storage_policy.to_take: a kind is taken
     out while what's held of it and of the kinds before it is under 18 (it was: while the four tabs held under 18 of
     anything, so Brahma's 8 equipment, 7 scrolls and 4 Etc items, 19, kept its 42 stored Use stacks in storage and it
     listed 3 Etc items). The store's display order (equipment and stars, NX, scrolls, the rest) is unchanged.

190. **The Gmail-on-VPN work scrapped, code and data (2026-12-11 ~09:40 CST, linux-home-2).** Owner, after five exits failed
     (Halifax, Oshawa, Barrhead, Hull, Colton): "just scratch all gmail vpn work code and data. that idea doesn't work".
     Removed: tools/gmail_ips.py and its test, linux/vpn_netns.sh's Gmail list and any-country switch (back to its state
     before d7dac05: every tunnel Canada only, decision of 2026-12-02), the record and lists in ~/.local/state/maplemarket,
     logs/gmail_ips.txt and the five Chrome folders of :13's tries. Decisions 187 and 188 no longer hold. Display :13
     (linux-home-2-K, no account) is kept, closed, its tunnel down.

191. **Every NX item at a fair of 1M or more on the buy and hold list: 7 added (2026-12-11 ~10:45 CST, linux-home-2).**
     Owner: "can you tell me of all items that are nx with fair 1mil or more how many are we missing for that list", then
     "Add all 7". Of the 20 NX items at a fair of 1M+ in the feed, 13 were held (decision 105's list); added: White Choco
     Bunny (1.39M), Torn-Up Jeans (1.26M), Mummy Mask (1.24M), Black Blazer (1.13M), Ragged Top (1.12M), Black Suit Pants
     (1.07M), Silver Earrings (1.06M). trade_items.HOLD_IDS and central_server.HOLD_IDS: 26 ids (25 items; White Label
     Ring has two). Bought as usual, never listed. The 6 held items now under 1M (Tania Sword, Tania Cloak, Chained
     Princess Chain, Frog Label Ring, Pink Angel Syringe, Pink Rabbit Puppet) stay. A one-time addition, not a standing
     rule: an NX item that later rises past 1M isn't added by itself.

192. **Room skip tiers lowered: 5+ points every pass, 3-4 every 2nd, 1-2 every 4th, 0 every 16th (2026-12-11 ~17:10 CST,
     linux-home-2).** Owner, after the 48 h's top no-orders by profit and their rooms' tiers: "can we recalibrate a little
     what is considered tier 1 and tier 2 so all the ones with the biggest missed trades is barely considered tier 1",
     then (shown the cost, ~7 s more a channel a pass) "Yes, change and deploy". The three big misses in skipped rooms
     were in rooms of 5 points (Work Gloves, 5.7M, 9 min between visits), 6 (Devil Horns, 2.1M, 18 min) and 8 (White
     Label Ring, 2.4M, 13 min); the line for every pass goes 9 -> 5, and the lines under it down with it: 4-8 -> 3-4,
     2-3 -> 1-2, 0-1 -> 0 (an empty room with no new shop). On the last hour's 770 rooms: every pass 506 -> 573 rooms,
     room visits a pass 573 -> 622 (+8%; a channel ~86 s -> ~93 s at 6 s a room; 8 channels unchanged, the quietest
     +16-20 s); the channels' turns (CHANNEL_TURNS, by every-pass rooms) unchanged: all 40 every turn. Replaces 186's
     points; its every pass / 2nd / 4th / 16th stand. central_server.SKIP_PASSES ((5, 1), (3, 2), (1, 4), (0, 16)).
     (Later, ~17:20: that cost was overstated: the snapshot counted more new shops than the server does (it counts a
     shop number unseen 6 h); by the server's own points fewer rooms moved, and the first 12 min after the deploy
     showed 14.2 rooms a channel pass against 14.4 before.)

193. **A full relist on call: tools/relist.py N --full (2026-12-11 ~20:40 CST, linux-home-2).** Owner: "lets do a reslist
     fully which is like consider everything in inventory and storage. choose what it needs the relist. do we have that
     built i can call for", then "Yes, build it" and "in the full relist can you see if you can make it check same spot
     first before looking for new fresh spot". store_relist_full.txt in a trader's checkout: its runner closes the store
     and goes the after-a-buy-trip way (the storage step: take-outs and stores by the store tiers; a new plan of the 18
     from all that's held), the spot just closed tried first, once, whatever its age or the door rooms
     (store.keep_last_spot, try_last_spot; only when the saved spot is where the store stood), else the usual search.
     Without --full, tools/relist.py writes store_reprice.txt as before (same spot, the inventory only). (The same
     evening, 6 days of captures found the automatic relist rule, 5+ slots sold out then 60 s empty, selling more than
     1 s empty, a 5-min cap, or 8 or 12 sold at once; no change to it was asked for.)

194. **The buy and hold list is only NX at a fair of 1M or more: the 6 under 1M taken off (2026-12-11 ~22:50 CST,
     linux-home-2).** Owner, after the NX hold research (our own sales Nov 10 to Dec 11: a crate's top pieces fell 26-62%
     against the floor in the 1-3 weeks after it ended, Nov 4, Nov 18 and Black Friday alike): "ok lets just keep it simple
     then, held list is just the nx items thats 1mil or higher in fair right now". Taken off: Tania Cloak (955k), Chained
     Princess Chain (941k), Tania Sword (925k), Frog Label Ring (843k), Pink Angel Syringe (559k), Pink Rabbit Puppet
     (368k); they are bought and sold like any NX again. trade_items.HOLD_IDS and central_server.HOLD_IDS: 20 ids (19
     items; White Label Ring has two), every NX item at a fair of 1M+ in the feed at 22:45 CST. A fixed list, as in 191:
     an item that later crosses 1M either way isn't added or dropped by itself (Heart Balloon, 979k, is the nearest).

195. **NX lists at fair, no discount for another seller's lower offer (2026-12-11 ~23:40 CST, linux-home-2).** Brahma's
     23:21 store had 4 junk NX pieces under the 85,524 fair (83,299, 81,999, 81,199) by decision 135's 2.5%-5% cut,
     one of them after another seller's 65,000 offer; owner: "brahma just listed some nx and i see it is lower than the
     85k. whats going on", then "ok for nx lets remove that 2.5% discount thing if there is a lower offer".
     list_rule.target/quote take nx: an NX piece (the game's cash items and NX_LIKE's palette coupon) lists at fair
     whatever the 30-minute lowest offer; store.plan passes it for kind "NX" less stars and bullets, which keep the
     rule with scrolls and equipment. The lowest offers are still asked and logged (logs/list_rule.jsonl's step says
     "NX lists at fair"). On a trader at its next start (linux/pull_main.sh).

196. **Storage take-outs fixed: the count box with its first word dropped, and a standing store's NX rows (2026-12-11
     ~23:30 CST, linux-home-2).** Owner, Brahma's store mostly NX after its 23:26 full relist: "i don't understand the
     shop listing logic. i feel like we never check the storage and take out all the scrolls there or equip? ... i
     thought it was equip star, then scrolls use then etc then nx. how come we are just directly selling nx". Decision
     189's order held; two bugs kept the 23 stored scroll stacks (123k-850k) in storage: (1) every take-out since 22:23
     stopped at its first stack, the OCR reading the count box as "many do you want to take out?" ("How" dropped):
     storage.box_kind now also knows "many will you / many do you" and "to take out"; (2) a standing store's NX rows
     counted as equipment (an NX piece's id is 1xxxxxx), 13 of them, so 6 stacks were planned out, not 16:
     storage_policy.nx_ids (the feed's NX by buy_rule.is_nx) leaves them out of tick's listed. Storage holds no
     equipment of Brahma's (its Equip tab there is empty). On a trader at its next start.

197. **The summoning sacks ahead of the scrolls (2026-12-11 ~23:45 CST, linux-home-2).** Owner: "also i want to have the
     logic the sacks like stumpy or whatever sacks go above scrolls. not under it. implement and push but don't restart".
     trade_items.SACK_IDS (2100000-2109999: Black Sack: Mano, Stumpy, Mushmom, Shade, ...) and is_sack;
     store.list_order: in the Use tier (1) the sacks first, the cheapest first, then the scrolls and the Use tab's other
     items as before; equipment and stars still ahead of them, Etc and NX after. storage_policy.to_take: the stored Use
     stacks come out sacks first, then the cheapest scrolls. The store's display order (store.plan's last sort):
     equipment and stars, NX, then the sacks, then the scrolls, then the rest (Brahma's 23:36 store showed its Black
     Sacks: Mano and Stumpy under its 15 scrolls). Not restarted: on each trader at its next start.

198. **The inventory tab back to its top, looked at and humanized (2026-12-12 ~06:10 CST, linux-home-2).** Owner, Counterfeits'
     store at 9 of 18 rows: "how come counterfeits in its store is not listing more items like nx", then "ok im ok with
     the fix now the only consideraiton is the scrolling in put has to be humanized. fast but humanized". Its Deco tab
     holds 150-161 NX, so its listings left the tab 23+ rows down; the switch back to a tab wheeled 15 notches up,
     never looked at, which stopped 8+ rows short while the code took it as the top, and every NX pick from 04:23 missed
     (9 NX x 2 tries; failed clicks also pulled 3 listed items out). store.wheel_to_top: the cursor glides onto the
     tab's scrollbar, a flick up as far as the tab was left down (store.TAB_ROWS, kept by click_tab) and 4-7 more, or
     10-16 when that isn't known; a glance at the scrollbar after each flick and another flick till it shows the top
     (80 notches at most), then a nudge of 3-5 when a glance ended it; each flick a burst at game_io's 0.05-0.09 s a
     notch, flicks at least game_io's 1.2 s apart. A missed pick (not a buy order's stop) forgets the tab and its rows,
     so the next pick clicks its tab and wheels it to the top. The scroll down to a slot (show_slot) is as before.
     On a trader at its next start.
199. **Minimum profit a unit 15,000 NX / 30,000 the rest / 60,000 equipment and star sets (2026-12-12 ~20:00 CST,
     HOME-1).** Owner, after the realized-against-expected review of the flips since the 12-09 patch (research/realized:
     buys after the 12-10 rules made 0.98 of expected, one losing lot; the 40,000 minimum alone would have skipped 184
     winning lots worth 3.46M against 75 losing ones worth -0.79M, on the fair of the time): "ok lets reduce minimum
     profit to 15k for NX, 30k for everything else and 60k for equipments now. push and deploy when ready".
     buy_rule.MIN_PROFIT_NX 15,000, MIN_PROFIT 30,000, MIN_PROFIT_TOP 60,000 (168's 20,000 / 40,000 / 80,000; star sets
     stay with equipment, as in 163 and 168); a shop's offers at half of them (SHOP_SHARE: 7,500 / 15,000 / 30,000),
     SHOP_MIN 100,000 and the NPC lots' 25,000 unchanged. The server's Buyers tab text with it; every PC's scrapers and
     traders judge offers and orders with it from their next start.
200. **An NPC lot needs 15,000; a shop worth the trip 50,000 together (2026-12-12 ~20:10 CST, HOME-1).** Owner, after
     199: "you can also reduce npc lot min to 15k as well and shop total you can make it 50k min". buyer.NPC_MIN_PROFIT
     25,000 -> 15,000 (a whole NPC lot's: at 25% under its NPC price it takes 60,000 there, at half price 30,000);
     buy_rule.SHOP_MIN 100,000 -> 50,000 (a shop's offers at half their kind's minimum, 199's 7,500 / 15,000 / 30,000,
     bought when they bring 50,000 or more together). The Buyers tab's text with them; every PC's scrapers and traders
     judge with them from their next start.
201. **Lower minimums: profit a unit 10,000 NX / 20,000 the rest / 40,000 equipment and star sets, NPC lot 10,000; no
     fair floors; 5 sales known; equipment 2 identical sales; the shop total removed (2026-12-13 ~08:40 CST, HOME-2).**
     Owner: "lets reduce profit per unit to 10k, 20k, 40k nx, scrolls/etc/others, equips"; "lets remove the shop total
     buy trigger rule"; "lets remove minimum fair floors rule. and sales history reduce it to 5 known sale of the item";
     "lets reduce equipment to atleast 2 identical sales from 3"; "npc lot you can reduce profit needed to 10k as well".
     buy_rule.MIN_PROFIT_NX 15,000 -> 10,000, MIN_PROFIT 30,000 -> 20,000, MIN_PROFIT_TOP 60,000 -> 40,000 (star sets
     stay with equipment); buyer.NPC_MIN_PROFIT 15,000 -> 10,000 (a whole NPC lot's); buy_rule.STACK_MIN_FAIR 10,000 ->
     0 and PIECE_MIN_FAIR 40,000 -> 0, equip_feed.MIN_FAIR 100,000 -> 0 (each offer by its bid and its unit's minimum
     profit alone); buy_rule.MIN_SALES 10 -> 5; equip_feed.IDENT_MIN 3 -> 2 (also the equipment fair's first sales
     left out). The shop total (165, 200) off: buy_rule.SHOP_SHARE 0.5 -> 1.0, so no offer under its kind's whole
     minimum is bought for its shop's together and a "shop" order from a PC on older code needs the whole minimum too
     (buyer.on_page's shop code stays, inert; SHOP_MIN unused). The Buyers tab's text with them (a server deploy);
     every PC's scrapers and traders judge offers and orders with them from their next start.
202. **No room memory; each Entrance floor's direction by the least walk (2026-12-13 ~14:00 CST, HOME-2).** Owner: "each
     floor is not fixed in terms of the direction it takes. but rather from wherever you finish, if the drop down is
     closer to the left most you go left to right or if its closer to right most you go right to left"; "we have a turn
     over time of 2.5min per channel and should not skip any rooms unless its the skip logic based on emptiness"; "lets
     remove the 30 second rule. lets build the optimal pathing". The room memory (136: a room any PC crawled completely
     in the last 30 s left out when a channel starts; room_mover.ROOM_FRESH_MIN, recently_crawled) is removed: only the
     skip rule (97, 98) leaves rooms out. At 30 s it had left out ~0.02 rooms a sweep, the skip rule ~4.2. room_mover.
     route_order: the floors top down as ROUTE has them, each floor's rooms left to right or right to left, whichever of
     those choices walks least from where we stand (a drop lands straight below; a climb at the up portals, at the left
     end; the last floor's end is free, the next channel change puts us at the spawn, x 627); ROUTE's own direction wins
     a tie, and a --rooms list is kept as given. On HOME-2's 5,805 sweeps of 12-10..12-13 (their own room lists; a room
     entry 1.64 s + 6.5 ms a map px, fitted on 110k walks) 51% walk a different order, ~1.7 s less a sweep of ~85 s
     (~2%); the owner's nearest-end rule alone 1.56 s. Every PC's scrapers from their next start.
203. **The buyer's patrol on the server's switch: half the revisit, 1+ shops, bought on the spot (2026-12-13 ~17:00 CST,
     HOME-2).** Owner: "add a toggle for the trader when they are in buyer mode that they also go patrol in terms of the
     channels for rooms where there was shops in the middle of being set up at the scraper runs roughly 60s to 90s since
     (you should always aim for the half mark range of the full revisit which currently is ~160s)"; "of course you open
     any other shops in the room you go and that is also logged in the scanned shop list so the other scrapers don't
     rescrape something the buyer did. and ofcourse buyer can buy whatever gets buy triggered". Asked first, the owner
     chose: the window follows the live revisit; "we'll start with 1+ but might pivot to 2+ if i feel like the trader is
     doing too much"; "BUY on the SPOT. but add it as a buy order so server logs it after the fact"; "One server switch".
     Built on 99's patrol: the switch is the server's file buyer_patrol_on (central_server.BUYER_PATROL_ON; off without
     it; its number the least shops a stop needs, 1 without one: "2" pivots to 2+); the per-PC "buyer_patrol" config is
     gone. The window: half the scrapers' median room revisit (measure_revisit: the gaps between two scraper visits of
     a room over the last 30 min of crawls, the traders' visits left out; worked out every 5 min; 160 s then) +-15 s,
     so 65-95 s at 160 s; a stop's rooms every room of its channel with a shop seen being set up since the window's
     start. Live sample 12-13 ~17:00: ~11 channels had 1+ such shops at any moment, ~2.4 had 2+, ~0.5 had 3+ (99's
     rule). The rooms walked in the least walk (room_mover.route_order, 202); every shop read as a scraper reads it, read
     before skipped, the reads uploaded so the scrapers skip them in turn (as 99 already did). What the rule takes is
     bought on the spot, once the shop is read, the way an order's offers are in an open shop (buyer.spot_buy ->
     room_crawler.buy_in_shop: each slot by the server's list, the list turned to its page; the first live try,
     17:35, bought nothing on the spot: slot 10 was past the first page) and its order sent after the fact, done,
     the buyer's ("bought N at P", claimed from its sighting; post_orders "bought"; orders.log_bought); one not bought
     goes as a scraper's order for the server to route. NPC lots and a shop's-total offers still go as orders. A buy
     order for us still ends the walk between two shops. The buyer asks every 10 s, once a minute while the switch is
     off. The traders from their next start.
204. **The patrol's spot buy asks the low line first (2026-12-13 ~18:30 CST, HOME-1).** Order 4884 (Cape DEX Scroll: Lesser,
     89,999, the hour's lowest other offer 100,000: 0.90 of it) was bought on the spot though the line (12.5% under) would
     have refused it: the line lives on the server, which judged the spot buy only after the fact (203). Owner: "Yes, add
     the check", then "Push and restart". buyer.over_low_line: before a spot buy the patrol asks the server's lowest
     other offers (POST /api/lows, as a store does; the shop's seller left out by account number), each order's key and
     price each as central_server._order_key takes them; one over low_offers.over_line isn't bought and its order goes
     out as any order, for the server to refuse (the Buyers tab's Low 60m). No answer in 3 s, or no seller account
     number: bought as before. PC side only (the traders, from their next start).
205. **NX equipment without the trade-again flag is never bought: the shop packet's own flags (2026-12-13 ~18:50 CST,
     HOME-2).** Owner: "we are suppose to never trade any untradable after a trade item and i see this item clearly
     designated as that on the fair tab. so how did we even trade it in the first place. fix that. find in the packets
     of shop list if you can see if its untradable and block it from a packet level if you can". Brahma bought a Sky
     Blue Laced Cap (pet equipment, 1802005) 12-12 07:32 for 20,000 and Illusionists a Red Ribbon (1802000) 12-13 01:12
     for 89,000; both tooltips had read tradable (11-12) and the shop record's kind (1, equipment) said tradable; the
     game refused both at the store's listing ("This item is unavailable to trade with others."), and only then did
     the Fair tab label them. The equipment record's second flag word carries a u16 of flags (bit 2): in every
     recorded shop list (the traders' recordings 11-29..12-13, 91,527 NX equipment records) the NX equipment we trade
     has 0x210 (376 items, 171 of them resold by our stores) and 16 items have 0x10 alone (the 8 pet equipment pieces
     1802000-1802007 and 8 NX clothes: Goggled Black Cap, Blue Picnic Hat, Kuniragi Hat, Basic Wildcats Baseball Pants,
     Red Training Shorts, Red Rain Boots, Black Baseball Cleats, Red Loose Sox), never both. No 0x200: untradable once
     bought. packet_shop reads the flags; nx_trade.record_untradable decides the record by them (a copy without 0x200
     once is enough); note_record labels it as a refusal is, sent to the server (every PC, an order's buyer, the Fair
     tab). The 14 not labelled yet were sent to the server by hand at 18:45 (every running PC reads them within 2 min).
     Bought and held: those two (109k), left out of every store.
206. **Nothing of 2.5M+ fair is listed until the owner reviews it (2026-12-13 ~22:00 CST, HOME-1).** Steel Slain (WATK 46)
     listed at its fair 10,599,999, a sales median 9 days stale, beside other offers of 13.9M+ and sold in minutes. Owner:
     "just don't sell anything that is 2.5mil+ in fair value. Until I reviewed it. Add that into the logic"; asked
     equipment only or everything (Steely 12.3M and Ilbi 2.97M star sets, a 6.8M scroll and 9 NX pieces were 2.5M+ in
     the feed): "Everything". store.plan: a listing whose fair (an equipment copy's price before the 30-min cut) is
     REVIEW_FAIR 2,500,000 or more is held, not listed, until the trader's config.local.json "reviewed" names it (an
     equipment copy by its serial, else the item id) with a price to list at, or null for the usual price. Was listed
     at fair like anything else. PC side only (the traders, from their next start); the 1.5 h listing rule and the bid
     cap on list fair were not built.
207. **List at the blend when the offers are over fair; the 2.5M hold removed (2026-12-13 ~23:30 CST, HOME-1).** Owner: "if
     both credible low and cheapest copy is above the fair (lower of 2 medians), you use fair is the blended sales and
     quotes median based on the fair formulation we have. Equipments still progress as normal"; replayed on our 36 sold
     1M+ equipment lots: the blend taken on 10, +4.7M if each still sold when it did (+2.9M from the three sold within
     3 h: Steel Slain +2.23M), research/list_1m/rule3.py. "Build it", then "you can remove teh 2.5mil hold. just use this
     new rule for listing. and you can do the same for all items not just equipments with that logic". Equipment
     (equip_feed.price): with the credible low and the cheapest identical copy over our bid both over the formula's fair,
     the list fair is fair_formula.fair's blend (premium 1.10), under the credible low; then as before (under 10 sales
     the cheapest copy, the 3 h price-down). Every other item but NX (already the blend): the feed's "blend"
     (research/lean/feed.py, the item's premium) and central_server.feed_cl's "list_fair", the lower of it and the
     credible low when the credible low and the cheapest offer of the hour over our buy limit (low_offers.Store.cheapest)
     are both over the formula's fair; store.plan lists at it (then the 30-min list rule as before). The bids stay on
     the formula's fair. 206's hold and its "reviewed" config removed. Not replayed for items.
208. **Equipment again needs 3 identical sales and 80,000 a copy (2026-12-14 ~07:30 CST, HOME-2).** Owner, after asking
     whether we buy too much equipment against NX, scrolls and Etc: "lets bring equipments back up to 3 identical sales
     minimum and have it raised to 80k min profit". equip_feed.IDENT_MIN 2 -> 3 (201's 3 back; the equipment fair's
     first sales left out with it) and buy_rule.MIN_PROFIT_TOP 40,000 -> 80,000 (star sets stay with equipment, as in
     199 and 201). In the week 12-07..12-14 equipment was the best kind (434 lots, 61.7M paid, 99.4M realized, 85% sold, a
     median 6.5 h to sale) and NX the one piling up (286 units not on the hold list, 209 never listed: the store lists
     NX last); the 40-80k copies were 75 lots, 2.0M paid, 2.5M realized, 10.6k profit a store hour (NX 15k, scrolls
     38.6k). Since 201, 16 copies of 2-4 identical sales were bought (6.1M), their last identical sale ~9-10 days before.
     The Buyers tab's text with them (a server deploy); every PC's scrapers and traders judge offers and orders with
     them from their next start.
209. **Equipment that cost 250,000 or less is listed at the 3 h price-down from the start (2026-12-14 ~07:40 CST,
     HOME-2).** Owner: "for all equipments that cost 250k or less, lets relist them at what their price-down 3h unsold
     price would be. so illusionist should have some reduction in their prices". store.EQUIP_DOWN_NOW 250,000: a copy
     whose own buy (by its serial, store.copy_costs; with none found, its item's held units' cost) was that or less is
     priced by store.equip_fair as if listed UNSOLD_H already (store.equip_listed_h): the lowest of its fair, the
     cheapest identical copy listed now and the cheapest one unsold in the last 3 days, both over our bid; then the list
     rule as for any listing. Dearer copies wait for their 3 listed hours as before. A standing rule at every store's
     plan; Illusionists relisted on it at once. On its 07:15 listing, 10 of its 18 equipment listings come down (Sai
     49,999 -> 24,999, Blue Sauna Robe 69,999 -> 50,000, Pansy Earrings 215,999 -> 165,000).
210. **Price drops asked by hand, by kind and fair range (2026-12-14 ~07:45 CST, HOME-2)** (--down went with 227; --pct
     stays, off the blend)**.** Owner: "make it so i can
     manually request a price drop at any time for any items by fair price grouping. so in future you can easily
     implement it". tools/price_drop.py N... writes a standing drop into each named runner checkout's store_drops.json
     (price_drops.py; git-ignored) and asks a quick relist (tools/relist.py) unless --no-relist: a group by --kind
     (equip, NX, stars, use, etc, any), --fair-min / --fair-max (the listing's fair, equipment the copy's own) and
     optionally --cost-min / --cost-max (a unit's cost), taken down by --down (equipment: the 3 h price-down's price at
     once) and/or --pct N (at most fair x (1 - N%), rounded as our prices); --hours H for a while, else until --clear.
     --list shows them. store.plan reads them at every plan; a listing in several groups takes the lowest price; a file
     that can't be read is no drop. Each runner takes it from its next start (code), each drop at its next plan.
211. **No automatic price-down: 209's standing rule removed; every hand drop a one-off, the owner's alone (2026-12-14
     ~07:55 CST, HOME-2).** Owner, on hearing that 209 listed every equipment copy that cost 250k or less at its price-down
     from then on: "no remove that. its not automatic. its a one off thing. and its something only i can decide".
     store.EQUIP_DOWN_NOW and store.equip_listed_h removed: equipment waits its UNSOLD_H listed hours as before 209. A
     drop of 210 (tools/price_drop.py) is written only on the owner's word and takes only the stock held when asked: its
     "before" (the time it was asked) leaves out an equipment copy bought after it (its own buy, by its serial:
     store.copy_buys) and a stackable whose item was bought again after it. A listing in several drops takes the lowest
     single price (a percent off the copy's own fair, never off its price-down). 209's request done as such a one-off:
     price_drop.py 8 9 11 --kind equip --cost-max 250000 --down, on the stock held then.
212. **The bid on our list price, every kind (2026-12-14, HOME-1).** Owner: "base = formula fair x chance. -> formula
     fair should be Sell price instead. and that should be applied to all items we buy or sell. the bid is always a
     direct reflection of what the immediate listing sell price is", and "the fair column in the buyers tab should always
     reflect what the actual listed price would be on immediate list". Items: buy_rule.trigger_fair on list_fair (the
     feed's "list_fair", the blend of 207, else its fair); the bid and the profit both on it, no separate bid on the
     formula's fair and no credible-low cap of its own (179's). Equipment: equip_feed.price's base = sell x chance, bid and
     sell settled in turns. The Buyers tab's and the stock's fair: the list price (central_server._feed_load).
213. **The stores' 30-minute cut in the bid too (2026-12-14, HOME-1).** Owner: "whatever the store lists thats the list
     price and we should accurately use that for our buy trigger. so all logic flow that way. now fix the one gap and then
     deploy it". The server asks the buy rule again on every order (and no-order) at our list price cut by list_rule
     (another seller's offer under it in the last 30 minutes: 2.5% to 5% under; NX never), with the same 30 minutes of
     every PC's reads the stores list by (central_server._list_cut). Over the bid there, or under its kind's profit at
     it: refused ("skipped: over the bid at our cut list price", the Buyers tab's "over bid at cut list", out of Trades
     and the edge like the low line's). Still a buy: the order's fair and profit at the cut list price.
214. **Every runner's item list follows its game data; a buyer learns an order's new item; a turned-down order is "not
     tried" (2026-12-14 ~10:20 CST, HOME-2).** Order 5103 (Ascetic Path at 66,666, fair 209,999) was turned down by
     Brahma as "not an item we buy": its game_items had 7,581 items, every other display's 8,463, missing the 12-08
     patch's 884 for 6 days (a runner rebuilt it only when empty or for a shop's unknown item). Owner: "do your proposed
     fix. make sure traders can trade what scrapers send and all new items are automatically included". Now:
     build_game_items.refresh keeps the data's stamp beside game_items (game_items_stamp); shop_reader.require_game_data
     (every pass, every order batch) builds it again when this display's game data is newer than what was read in
     (game_items_current, ~1 s); buyer.order_units first learns an order's item game_items hasn't (buyer.know_item ->
     packet_shop.refresh_items), and the buy lists made from it are made again (buyer.traded, store_policy.traded_ids);
     the server never replaces its game_items with a list missing items it has (central_server.replace_reference). The
     buyer's own "no" before a trip (buyers.TURNED_DOWN: not worth a trip, not an item we buy, ...) is judged
     "not_tried", not "no_packets" (298 orders 12-07..12-14 counted as missed buys); re-judged.
215. **The fair: the blend for every kind, N halving every day, sales H 2-10, C 20, no window (2026-12-14, HOME-1).**
     Owner: "for proposed fair, i want equipment buy chance to use the 1 day as well. and i'll tune it accordingly";
     "build this in. i want new fair to fully reflect this and push and merge when done". fair_formula: fair =
     S^w x (Q / premium)^(1 - w), w = Ns / (Ns + 0.05 Nq), every kind (was: every kind but NX min(S, Q / premium), 164);
     N each point 1 when new, halving every day (was 4); the sales median's half N / 8 inside 2-10 (was 3-20), the
     quotes' 3-50 as before; each median reads the newest kept points, 60 sales / 300 quotes (was the newest
     max(6 H, 20)); premiums 1.05 / 1.04 / 1.10 / 1.10 as before. Equipment's chance N (equip_feed) on the same 1-day
     N. 207's separate list fair (the blend when the credible low and the cheapest offer are over the fair) gone: the
     fair is the blend. Backtest (market tape, every sale of a traded item 11-10..12-14, mesos-weighted miss of the next
     sale; research/bt/half_life_grid.py): 10.58% -> 10.14%; fitted on the first half of the days, scored on the
     second, 11.06 -> 10.68%. The refresh's model four_fair_5: its state is rebuilt from the first sale with --whole
     (the owner's word). The S-curves were fitted on the fair before: the owner tunes them.
216. **The fair: a 3x ask cap on the quote side, premiums 1.06 / 1.04 / 1.10 / 1.09 (2026-12-15, HOME-1).**
     Owner: "lets implement the 3x cap for all items as new fair with premium (1.06 1.04 1.1 1.09) push merge and
     deploy"; "make sure this doesn't slow server operations". fair_formula.ASK_CAP: a quote over 3x its group's sales
     median as of its time is left out of the quote median and Nq, every kind (an equipment copy against its own copy
     group's); a group's quotes before its first sale are kept. The refresh (research/lean/sales_fair.quotes_to) checks
     each new quote as it comes in, against the sales median it already holds: ~0.4 us a quote, ~2 ms of a 35-s run,
     and a quote left out skips its write. Premiums stackable 1.06 / scroll 1.04 / NX 1.10 / equipment 1.09 (was
     1.05 / 1.04 / 1.10 / 1.10): the cap's refit on all days (C 20 as before). Backtest (market tape 11-10..12-15,
     research/bt/half_life_grid.py, cap_dashboard.py): the miss a wash, 10.17% either way, holdout 10.74 vs 10.72%; it
     drops 1.5% of the quotes of the traded items at 100k+ and 3.3% of those of equipment copies at 250k+, the junk
     asks on thin groups. Same model (four_fair_5): the kept quotes from before stay until newer ones push them out,
     unless the state is rebuilt with --whole (the owner's word; done 2026-12-15, see 228).
217. **A copy our buy orders bought is no market offer (2026-12-15, HOME-1).**
     A Work Gloves copy (WATK 3, WDEF 6, CR 1) bought at 1,500,000 by order 5191 (23:53 UTC) stayed in the equipment
     table as its seller's live ask until a scraper would read that shop again; Brahma's store, pricing a copy under 10
     sales at the cheapest other ask, listed ours (bought at 1,800,000) at 1,499,999 and sold it within minutes. Owner:
     "yes" to never counting a copy any of our accounts bought as a market offer; "Push and deploy"; then "if its a buy
     order it should be removed ... we don't always buy it" (7 days' 1,310 equipment orders: 89% bought, 8% sold before
     the click or gone from the shop, ~3% skipped or declined). The refresh (research/lean/sales_fair.ordered) takes the
     copy of every buy order of the last STOOD_D + 1 days, bought or not (ops.db, by serial; the reads up to 2 minutes
     after the order was sent, low_offers.TAKE_SLACK_MS) out of its ask table each run: no live ask, unsold copy or
     credible-low price; a later read of it (still listed, or our own store's listing) stands again. The server's low-offer
     memory already left them out (low_offers.take); a store already left out the copies its own account holds (11-27).
218. **A shop buy's last steps faster (2026-12-14, HOME-2).**
     Two orders lost inside a shop to one rival (4907: sold 1.74 s after we got in, our Enter at 2.01; 5181: sold at
     1.64 s). Owner: "can we not just press enter enter and get it immdediately from that step"; "Yes, all three".
     Loosens the 2026-12-05 pace ("slow everything to just what you said a quick person is") for a buy inside the shop
     only. (1) Each box's first key RUSH_SETTLE_S (~0.06 s) after the box is drawn, was a look of 0.15-0.22 s: the buy
     request leaves ~0.17 s after the box shows, was ~0.30; that was the timing on 2026-12-04 (92 boxes, 0.145 s the
     soonest, no Enter lost). (2) No look before the double-click on the row just checked (0.15-0.22 s). (3) A stack's number
     typed over the 1 the box opens with, highlighted, whatever is for sale (4 of our own boxes with 2 for sale, checked
     against the packets): no 4 Backspaces (~0.5 s). The number is read back from the field, in the shop list's font, before
     the Enter: not read as ours, it's cleared and typed again as before; read as another number twice, the buy is
     cancelled. Expected ~0.3 s a one-box buy (gear, NX), ~0.45 s a two-box one (scrolls), ~1 s a stack. Glides, scrolling,
     the rest on the row before the press and the key holds unchanged. Then (owner, 2026-12-14: "i do want speed up but it has
     to be human as well ... make sure the inputs you have has some variance as well"): the wait at a box and a trip's rest
     before a press spread as a person's (quick_wait: mostly near it, now and then longer), not evenly inside 40 ms.
     tests/test_shop_buy_speed.py.

219. **One pricing module, one table; no S-curves; stars and bullets with equipment; one 60-minute window (2026-12-14
     afternoon, HOME-2).** After the pricing review (research/pricing_review/REVIEW_2026-12-14.md) the owner: "do A1,
     do A2, lets just delete the S-curve and have it where min .8 * list_price as a filter and the min profit. for all
     items. yes do A3. Do A4. do B. For C just have equipments stars and bullets are all one grouping. so everything
     follows that. so min 80k profit, same. One window for the offer rules looks good, lets do 60min for everything for
     c4"; then "yeah lets drop c5 number 2 the odd one out." and "again remove all S-curve" (equipment's too). Now:
     - **pricing.py holds every price**, the same five steps for every kind: fair, list fair, list price (the cut),
       bid, buy line. Every number that differs by kind is one row of `pricing.KINDS` (NX, Scroll, Use, Etc, Stars,
       Equipment): fair rule, premium, offers window, cap, chance, minimum profit, sales needed, new-item cut. An
       item's kind is its feed row's group (trade_items.item_group), the one classifier. buy_rule.py and list_rule.py
       are deleted.
     - **The bid, every kind: the lower of cap x our list price (x the chance it sells, an equipment copy's) and what
       leaves the kind's minimum profit after the 3% fee.** Caps 0.80, equipment 0.75 (kept: the owner's 12-13 number;
       the owner asked 0.80 "for all items" while equipment's curve was still to stay, and was told equipment keeps
       0.75 unless they say otherwise). No curve anywhere: the NX/bullet curve, the stackable, Etc and equipment curves
       are gone, with the Deviation and Equipment tabs' curve boxes and the Refit button.
     - **Stars and bullets: 80,000 a unit**, as equipment (bullets needed 20,000; throwing stars already 80,000); cap
       0.80, no chance, no new-item cut, 5 sales.
     - **One window, 60 minutes**: the stores' list cut reads the last 60 minutes of other sellers' offers (was 30),
       as the buy line and the credible low do. Equipment's credible low keeps its 24 hours and its 3-day unsold copies
       (identical copies are rare). Measured on this PC's 615 set-ups of 12-07..12-14: 10.4% of listings cut (7.9% on
       30 minutes), 342 of 11,020 listed lower.
     - **Equipment lists at its list fair**: "under 10 identical sales, never above the cheapest identical copy listed
       now" (equip_feed.CONS_N, 2026-11-26) is removed. The 3-hour price-down is unchanged, and its clock now runs per
       copy from that copy's own buy (it ran from the item's latest buy, so a second copy bought restarted the first's).
     - **Which offers are bargains, no price to go by (pricing.bargain), with the curves gone.** The curves also drew
       this line (the credible low, the cheapest copy, the 3-hour price-down all leave out what is at or under it). An
       item's stays where its curve stood from a fair of 30,000 up: 0.80 x our list price (under 30,000 the curve was
       lower: 36 feed rows, the dearest of fair 16,999 and none ever a buy, lose a credible low). Equipment's: what we would
       bid for the copy ourselves, and never under 0.42 x our list price x chance (the old curve's floor; the table's
       "bargain"), so a store still follows a cheaper identical copy down to 42% of its list price as before. Built at
       the flat 0.75 first and measured: 2,262 of 27,699 groups' price after 3 hours unsold 50% higher and 408 list
       fairs higher, cheaper copies we would not buy ourselves left unfollowed; as built now 62 and 9 (40 of them
       copies we would now buy). The list fair and the line are still settled in turns (decision 212), now from the
       highest list fair down and never back up (4 groups took turns for ever, the answer by the count of copies).
     - **Found by the replay and fixed: an equipment fair that is a whole price listed one step low.** 10 ** log10 of
       149,999 is 149,998.9999999999, which the store's rounding (down to 3 digits and 9s) took to 148,999: 323 of this
       PC's 7,269 equipment listings of 12-07..12-14, and 3,603 of the table's 27,699 groups (median 0.25% low). And a
       copy offered exactly at the fair is no longer read as "over" it. equip_feed.price rounds the formula's fair and
       the blend to 6 decimals.
     - **Checked on 72 hours of every PC's shop reads (1,085,286 distinct offers, 12-11..12-14), old code against
       new**: scrolls, Use, Etc, stars and bullets: the same 519 buys, no other; NX: the same 445 and 32 more (the
       curve gone; +6% mesos spent); equipment: the same 306 and 142 more (141 the curve and the cheapest-copy rule,
       1 the rounding fix; 140 of them at a list price of 150,000 to 610,000; +36% mesos spent), none fewer; list
       fairs: 520 of 27,699 equipment groups higher (the cheapest-copy rule), none lower. The 60-minute window on the
       7 days of orders bought (2,100): 4 would have been refused at the lower list price.
     - **A refusal names the line that decides**: "over the bid" when the cap is the bid, "a unit brings ... under the
       minimum" when the profit is (it said the cap's number whenever the price was over both).
     - The four items that are neither NX nor equipment and don't stack (two exchange coupons, two chairs; none
       bought) now take their kind's credible low like any Use or Etc item; the feed skipped them.
     - **The server is the one judge of every order**: it asks the same rule as the scraper at the price our store
       would list at now (central_server._rule), cut included; refusal "skipped: not a buy at our list price". So a
       PC on older code can no longer get an order through that the rule of the day refuses (12-14: 37 of 93 equipment
       orders bought brought under the 80,000 set that morning, sent by scrapers not yet restarted). The buyer asks it
       once more before the trip (buyer.order_units): an item on its own feed at the lower of its list fair and the
       order's; an equipment copy at the list price the order carries (the cap, a new item's cut and the 80,000; the
       chance is the server's); an NPC order by the NPC rule first (an equipment copy's NPC orders were judged by the
       equipment rule: 2 of 3 turned down since 12-07).
     - **A new item's cut is its kind's row**: a new pet or stackable of the NX group takes NX's, a Setup item
       Etc's (they had none; no pet or Setup item is on the buy list, and no NX buy was lost in the replay).
       The scraper still sends a "sold before we read it" row for a sold slot whatever the sales known, says
       nothing of a stack with less than one bundle left, and an order sent as an NPC buy of a traded item with
       no NPC price goes by the item's own rule: all three as before.
     - **Every store plan lists at the same price**: a count, the NPC-or-store choice and the set-up all bring the
       server's lowest offers (store.plan_now).
     - After a server restart the offers the rule refused are no longer taken for bought (lows_start).
     - Deleted with their wiring (all were switched off): the fair floors, the sales N x fair filter, the shop-total
       rule and order purpose "shop", LIST_AT, the scraper's live-buy branches, EQUIP_LIVE, the stock cap, the store's
       kind tiers and location factors, the feed's old strategy fields (the ones older PC code still reads stay until
       every PC is past this commit: buy_limit, sell_at, sigma_log10, stock_cap; and the server's 30-minute lows).
     - Not asked for and not done: one scroll premium (C3).
220. **The bid never over the formula's fair; the blend lifts only what we list at (2026-12-14 ~15:00 CST, HOME-2).**
     Owner: "ok so to clarify the only one change you are proposing is that our buy trigger is based off of lower of
     sales and quotes/premium median value. and only our listing logic is affected by the blended-fair if the credible
     low and 60min/24h min offer is higher than the (lower of sales and qutoes median / premium)", then "yes build it".
     Every kind (pricing.bid_on): the bid on our list price (the list fair, cut as before), never over the formula's
     fair of step 1: an item's feed row "fair" (the formula's whenever "list_fair" is over it), an equipment copy's
     "fair_formula". The credible low and the list cut still lower the bid along with the list price. Step 2 is as it
     was: the blend (207) is still what our store lists at when the credible low and the cheapest other offer are both
     over fair, and the bargain line stays on the list price (pricing.bargain), so no list fair moves. This replaces
     212's bid on the blend ("the bid is always a direct reflection of what the immediate listing sell price is") in
     that one case. NX is unchanged (it lists at its fair). A refusal by the cap says "x fair F (we list at L)".
     - **Checked on 7 days of every PC's reads (12-07..12-14)**, each offer and sale judged on the item as it stood
       then, the 60-minute cut and the buy line applied: equipment offers 778 -> 646 copies bought (188.5M -> 138.6M
       spent; expected profit at our list price 201.5M -> 175.5M, ROI 107% -> 127%), sales seen 235 -> 209; the 132
       dropped all had a list fair over the formula's (median 1.33x, 18 at 2x or more), 19 of them priced at or over
       the formula's fair. Scrolls, Use, Etc, stars: offers 688 -> 662 (54.1M -> 50.4M), sales seen 449 -> 436; the 26
       dropped all the blend's (median 1.48x). Nothing added anywhere.
     - Measured and not taken: the bid on the formula's fair whatever we list at. It added 152 equipment copies and 130
       items where the credible low is under the formula's fair; at the price we would list them at, 117 and 105 of
       them bring under their kind's minimum profit (a Steely at 14.5M on the star-crash evening of 12-08 among them).
     - Not decided and not built: equipment's 100,000 minimum and its chance on sales N + quotes N / 10 (measured the
       same day).
221. **On main's new fair: buy on the lower of the two medians, list on it or the blend; the chance N = sales N + quotes
     N / 20, N / (N + a) (2026-12-14 evening CST, HOME-2; branch pricing-consolidation, merged with main 52b637c).**
     Owner, after 215 and 216: "i still want to have the logic of the buy price being based on the lower of sales,
     quotes median/premium, credible low and the 60min low. and the list price being lower of sales and quotes/prem
     median OR the fair blend if both credible low and 60min/24h low is higher than the low of 2 medians"; "I think we
     need to toggle the N/N+a, where N = new sales N + Quotes N/20"; "i still want consolidation in buying selling and
     fair pricing ... re-factor the branch so it still consolidates but incorporates all the new main".
     - **The fair is main's** (215, 216): the blend for every kind, C 20, N halving every day, sales H 2-10, the newest
       60 sales / 300 quotes, the 3x ask cap, premiums 1.06 / 1.04 / 1.10 / 1.09. The server's refresh is main's
       (model four_fair_5: no rebuild); the Fair tab, its misses and sigma go by the blend.
     - **What we buy on and list at is 219 and 220 on those numbers**: step 1 the lower, min(S, Q / premium)
       (fair_formula.fair_min, back; NX the blend); the item feed works it out of the Fair tab's two medians
       (research/lean/feed.step1) and carries the blend as "blend"; step 2 the credible low when it is under the
       lower, the lower of the blend and the credible low when the credible low and the cheapest other offer over the
       bargain line (60 minutes; equipment: its 24-hour credible low and the identical copies listed now) are both over
       it (207, which 215 had dropped on main), else the lower; step 3 the 60-minute cut; the bid never over the lower
       (220); the buy line 0.875 x the 60-minute low. Each kind's premium is fair_formula.PREMIUM's (pricing.KINDS reads
       it: fitted with the fair's other numbers).
     - **The chance (equipment): pricing.chance**, N = the sales N as of the newest sale + the quotes N as of the newest
       quote x 0.05 (fair_formula.Q_SAY, the fair's twenty quotes a sale), N / (N + CHANCE_A). On the table of 12-14
       ~21:00 (9,859 copy groups with 3+ identical sales; 1,056 listed at 250k-50M), cap 0.75: a = 1 mean chance 0.671,
       bid 47.1% of our list price; a = 0.5 0.799, 56.0%; a = 0.25 0.887, 61.9%; a = 0.1 0.951, 65.9%. Main's live rule
       (its S-curve, N = sales N + quotes N, a = 1, on the blend): chance 0.894, 58.6%. The branch carries a = 0.25
       until the owner picks.
     - The branch's first two were 215 and 216, then 217 and 218, then 218 and 219; 219 and 220
       since main took 215 to 218.

222. **Equipment's cap 0.80 like every kind; the chance's a 0.1; equipment's 80,000 a unit kept (2026-12-14 night CST,
     HOME-2; branch pricing-consolidation).** Owner, on 221's numbers: "lets do 0.8 for equipments cap to stay consistent
     with all other items", "keep equipment 80k min", "lets do a = 0.1". pricing.KINDS's Equipment cap 0.75 -> 0.80 and
     pricing.CHANCE_A 0.25 -> 0.1. On the table of 12-14 ~21:00 (1,056 copy groups listed at 250k-50M): the bid 69.2% of
     our list price on average (73.7% median), against main's live 58.6%. Where 80,000 decides the bid moved with the
     cap: an equipment copy's bid is the cap's from a list price of about 471,000 (chance 1; was about 364,000), as a
     star set's. The bargain line (pricing.bargain) unchanged here: its equipment floor, 0.42 x list x chance, is the
     old S-curve's floor, put to the owner the same night with the line 0.80 x list x chance in its place (223).

223. **The bargain line is our buy level: cap x our list price x the chance it sells, every kind; no S-curve left
     (2026-12-14 night CST, HOME-2; branch pricing-consolidation).** Owner, on the proposal "the line becomes 0.80 x our
     list price x chance for every kind": "i like this, it should again bargain line fully reflect our buy levels", and
     before it: "again s-curve should be fully phased out". pricing.bargain(k, list price, chance) = KINDS cap x the list
     price x the chance (a kind with "chance": equipment); the table's "bargain" column (items 0.80, equipment 0.42, NX
     none) is gone. Items: 0.80 x list price as before. Equipment: was the higher of our bid and 0.42 x list x chance
     (the old curve's floor). The bid's minimum profit is left out of the line: an offer that cheap is a giveaway
     whether or not it pays us a trip; where the cap decides the bid (an equipment copy from a list price of about
     471,000 at chance 1) the line is the bid. Where it is used: the credible low (offers over it, on the formula's
     fair), step 2's cheapest other offer, equipment's cheapest identical copy and the store's 3-hour price-down (copies
     over it). Not the buy line: 0.875 x the 60-minute low counts every other offer, as it has since 2026-12-09 (176:
     "no i like this"). On the equipment table of 12-14 ~21:00 (27,805 copy groups priced, cap 0.80, a 0.1): no bid
     changes; the line moves only under ~500k list (median 0.39 -> 0.74 of list under 200k; 0.70 -> 0.74 at 200k-500k);
     78 groups' list fair higher (median +16%, 75 of them under 200k); 112 credible lows higher (+23%, from the copies
     listed now); 2,489 groups' 3-hour price-down target higher (median +50%; 2,459 of them under 200k): a cheaper copy
     under 0.80 x list x chance that stands unsold no longer pulls our store down. The line at our bid exactly (minimum
     profit in) was measured too and not taken: under ~83k of list price it is 0, and 417 groups' price-down went to a
     third (the Blue Sauna Robe at 8,499 of 2026-12-10).
     (This branch's 219-227 were one lower until main's 218 was merged in on 2026-12-15, and 219-224 two lower until
     its 217 was: its commits before that name them so.)

224. **The chance it sells on every kind, in the bid and the bargain line (2026-12-14 night CST, HOME-2; branch
     pricing-consolidation).** Owner, on 223: "chance is not just 1 its just close to 1 for items right"; told it was 1
     on the branch (equipment's alone) and close to 1 if items had one, "Yes, all kinds". pricing.KINDS has no "chance"
     column: every kind's bid is the lower of cap x list price x chance and what leaves its minimum profit, and its
     bargain line cap x list price x chance. An item's chance: the Fair table's new "chance" (research/lean/sales_fair:
     pricing.chance on the sales N as of the newest sale and the quotes N as of the newest quote, not faded to now, as
     an equipment copy's), carried by the feed row (research/lean/feed; pricing.row_chance, 1 for a row without one) to
     the scraper, the server's order check and the buyer (pricing.units), the credible low's line
     (central_server.feed_cl) and the Deviation tab (the table's chance now). why_not names the chance for every kind.
     On the Fair tab of 12-14 ~21:00 (items with 5+ sales, list price = step 1's fair, sales N as of the newest sale):
     NX 432 items, bid lower by 0.93% at the median, 0.42% 24h-mesos-weighted, 4 items 5%+, none 10%+; scrolls, Use,
     Etc and stars 434 items, 150 with a bid at all (the rest under what leaves 20,000 or 80,000), 91 of those unchanged
     (the minimum profit decides), 0.12% mesos-weighted, 1 item 5%+.
225. **A listing's first 30 minutes in our store at the blend (2026-12-15, HOME-2; branch pricing-consolidation;
     replaced by 227 before it went live: the blend, then timed cuts).**
     Owner: "lets have 30min where you list it at just blended fair. and then if that doesn't sell you list it at the
     logic we currently have"; "dont force a store reopen. it just if its listed for more than 30min, at next list you
     adjust the price". pricing.first_list (FIRST_LIST_MIN 30): until something has stood over 30 minutes in our store
     it is listed at the blend of its two medians, whatever other sellers offer (no credible low, no list cut); the
     first set-up after that lists it at step 3's price, and equipment's price-down from 3 hours stays. Never lower than
     step 3's price: NX (on the blend already, or on its floor over it) is listed as before. The clock is the time in
     our store (the 3-hour rule's record, by item), from the copy's own buy for equipment and from the buy of the oldest
     unit we still hold, stored ones too, for everything else (store_policy.held_since): buying more of a stack doesn't
     start it again. A price drop asked by hand goes first. The store's price alone: the bids, the orders' fair, the
     bargain line and which items get the slots stay on step 3's price. logs/list_rule.jsonl keeps each listing's hours
     and "after", the price it goes on to. No store is closed for it, so on the week's real openings of the three
     traders a listing that stood past 30 minutes would have been at the blend for 42 to 44 minutes at the median, 1 in
     10 for over 1.6 hours (7 at Illusionists), up to 18 hours in a quiet night. Counterfeits' 328 sales of that week
     within 30 minutes of listing: sold for 84.06M, listed by the branch before this at 87.23M, with it at 93.18M;
     whether buyers pay the blend over a cheaper offer is not known from past sales.
226. **The chance on the sales in mesos: N x fair / (N x fair + 250,000), every kind (2026-12-15, HOME-2; branch
     pricing-consolidation; replaces 222's a = 0.1 and 224's N / (N + a)).** Owner: "so maybe the chance metric is a
     function of N(sales and quotes) and Fair together in a intuitive way?", "simple and intuitive formulation that also
     accurate represents real sales data"; on the formula: "Yes, every kind". pricing.CHANCE_BAR 250,000: N as before
     (sales N + quotes N / 20, each as of its newest point; an item's own, an equipment copy's identical copies'), fair
     step 1's, so N x fair is about the mesos of it sold in a day and the chance is a half at 250,000 a day. It is
     N / (N + a) with a = 250,000 / fair. The Fair table keeps the N ("chance_n", in place of "chance"); the feed works
     the chance out on the fair it buys by (feed.chance_of), the NX floor included.
     - The week's 1,743 real lots by this chance: under 0.50, 58% took over 2 h listed and a slot-hour earned 16k;
       0.50-0.75 44%, 31k; 0.75-0.90 40%, 55k; 0.90-0.97 21%, 66k; 0.97 up 14%, 316k. Fair alone doesn't tell slow from
       fast (0.54 of 1 on items, 0.52 on equipment; 0.5 a coin), nor does it add to N there: it says what the wait costs.
     - The 7 days' offers, every one judged again by this code: buys 2,335 -> 1,731 (equipment 710 -> 552, NX 949 -> 527,
       scrolls 574 -> 553), 356.9M -> 267.8M spent, profit checked on later sales 214.1M -> 205.2M, losing buys 35 -> 13;
       nothing bought that wasn't before. Equipment's profit at list 202.4M -> 181.9M, most of the dropped copies with no
       later identical sale to check on. Item a = 2, the other way looked at: 1,862 buys, 203.1M, 17 losing.
     - The bargain line (223) goes by the same chance, so it is lower for what sells little: another seller's cheap copy
       of it is a price to go by again. At the week's sales our list price moves on 52 of 1,376 item lots (306.48M ->
       306.34M) and 49 of 384 equipment lots (167.34M -> 166.51M); equipment's price-down from 3 hours follows the cheap
       copies further, as main's does (Counterfeits' store of 12-14 23:29: Pink-Flowered Earrings 149,999 -> 75,999, Steel
       Avarice 111,999 -> 89,999, Adamantium Avarice 119,999 -> 99,999).
227. **Our store's price: the blended fair, then a cut every 30 minutes; nothing else moves it (2026-12-15, HOME-2; branch
     pricing-consolidation; replaces, for the store, 118, 135, 207's credible low, 225 and equipment's 3-hour
     price-down).** Owner: "maybe we keep listing logic super simple. we start with blended fair, then every 30min, we cut",
     "what we have now is very one step and also based on few data points. like credible low or low 60min all is
     fluctuating"; on the depth: "i want it to be around the same if not more aggressive", "equivalent amount of cuts at
     the 3h mark vs live with the formulation or more"; then "yes build this have it fully replace all other listing price
     logic in terms of price adjustments. you just list at blended fair. and then use this to cut every 30min"; and on the number, 1M or 250k: "ok lets do 250k for
     the listing cut parameter. and 250k for the fork's chance parameter" (226's, as it was).
     - pricing.store_fair: the blend (an NX piece the palette floor lifts over it: that). pricing.list_price: after each
       cut 6% x 250k / (blend + 250k) lower (4.3% at 100k, 2% at 500k, 1.2% at 1M, 0.3% at 5M), never under 70% of the blend, nor
       an NX piece under its palette floor (the feed's new "floor"; a feed without it: NX isn't cut). Every kind alike, NX
       too (until now never cut, 195).
     - pricing.cuts_due: one cut at the first set-up after 30 more minutes in the store. No store is closed for it
       ("dont force a store reopen"). Never two cuts at one relist (owner, same day: "you can't have more than 1 cut per
       relist. so say you listed for 1.2 hours, then relist, you can't just cut double the cut amount as you haven't even
       given it a chance at one cut", "once it hits the next cut, you don't keep adding on to it until you reslist it at
       that cut"): the timer stops at 30 minutes and starts again from 0 at the relist that takes the cut. Only a set-up
       that listed it by this rule counts (store.cut_openings: the price log's "cuts"), so what stood for days under the
       old rules starts at one cut at most when this goes live, not ten. On the week's 9,061 relists: never over one.
     - The clock: for equipment the copy's own, from its buy, over the openings it was listed in itself (the price log's
       serial, from now on; its stats on older lines): until now by the item, other copies' hours in it. For anything else
       from the buy of the oldest unit held, stored ones too, or its last sale in our store, the later: a stack that sells
       starts again at the blend. No state file: the store's own logs (store_listed, list_rule, store_sales, buys).
     - Gone: store.list_lows, plan_now, equip_blend, UNSOLD_H, pricing.first_list, equip_feed's c1b and stoodb, the hand
       drop's --down (the 2026-12-14 one-off in the traders' store_drops.json does nothing under this code; --pct stays).
     - Unchanged: what we pay. The bid, the bargain line and the server's order check still go by the lower of the two
       medians, the credible low and the 60-minute low (owner: "i still want to have the logic of the buy price being based
       on the lower of sales, quotes median/premium, credible low and the 60min low").
     - By the store's price, so by the blend now: the slots' order (the cheapest first), what goes to storage, the Buyers
       tab's and the stock's fair, the Variants tab's fair and line.
     - The week to 12-14, three stores: 247 listings unsold after 3 hours stood 10.1% under the blend live, 10.4% by this
       (equipment 16.2 -> 11.4, scrolls 7.3 -> 11.2, NX none -> 7.5; 300k-1M 12.6 -> 6.7, over 1M 6.3 -> 2.3). The week
       replayed (its sales' answer to price estimated, not known): live prices 73.8M profit and 717 sales, the branch
       before this 81.2M and 734, this 93.7M and 939, 5.1% of them at a loss (3.7% live). With 1M in place of 250k: 89.5M,
       981 sales, 14.0% under the blend at 3 hours, no shallower than live at any fair.
     - Known and left (fixed by 228): a thin copy's blend can stand on the one offer we bought ourselves (a Bone Helm bought at 29,999,
       sold at 179,999: blend 31,708): 7 of the week's 283 copies, 4 sales. Our own buys are no sales, but their offer still
       counts as a quote.
228. **An equipment offer we sent a buy order for is no quote of the fair** (owner, 2026-12-15, on a Dark Pilfer bought at
     8,888 and up at 8,149 in our store: "what is the dark pilfer issue is it a bug fix it if it is", "fix it asap then push
     and deploy"; the rule itself is 217's: "if its a buy order it should be removed"). 217 took such a copy out of the
     live asks only; its price stayed in the quote median, so a thin copy we bought cheap listed at what we had paid / 1.09.
     In main before the pricing branch too: the old code gives the same 8,158 on the same table.
     - research/lean/sales_fair.py own_quotes: that copy's (serial) quotes at the order's price read up to the order, bought
       or not. Its earlier asks at another price, and one read listed again later, stay. The first run does every order
       there is, each later one the last day's again. Equipment only. The fair, so both what we list at and what we pay.
     - The week to 12-14, 654 copies we bought, against the next sale of another such copy (340 have one): listed under
       half of it 11 -> 5 (5.38M -> 1.64M under it), over twice it 58 -> 68; under what we paid 23 -> 13 of 611. Median miss
       of the fair 22.9% -> 24.1%, mean 66.3% -> 65.8%. What we buy on: of 362 groups with 3+ sales 36 move, all up, by 5.4%
       at the middle; a bid at 80% over the next sale 74 -> 77 of 265.
     - The Dark Pilfer: 8,158 -> 99,500 at first (what we buy on: 8,999, its last sale): the state still held one seller's
       110,000 to 210,000 asks from before the 3x cap (216). First run 2026-12-15 08:02 UTC: 614 offers taken out; the state before it kept in /srv/market/kept.
     - The state rebuilt from the first sale, so the cap covers the old quotes too (owner, same day, asked whether to: "Yes,
       rebuild"). Built beside the live one (refresh.py --whole on a state and an out folder of its own, 72 min; the live
       prices went on every 15 minutes), compared, then switched in at 09:18 UTC: 12,282,986 quotes read, 506,826 over the
       cap left out. Of 1,791 items 76 moved over 5%, 71 of them down; of 27,831 equipment groups the list price moved over
       5% on 3,145, what we buy on on 581 (276 of the 9,866 with 3+ sales, all but 3 down). The Dark Pilfer 16,124; a Green
       Maro (six sales at 9,700 to 25,000) 95,604 -> 14,429; a Blue Calas (last ten sales 48,000 to 89,999) 154,132 ->
       66,627. The state and the Fair tab files before it: sales_fair.db and fair_web .before-20261215-091848.

229. **At every turn of the shifts the new account is buyer only and the one staying only sells for an hour (2026-12-15
     ~04:50 CST, HOME-2).** Owner, on Brahma setting up a store after the 04:00 turn with Illusionists in sell only mode:
     "why isnt brahma in buy mode and is setting up shop", then "the logic is anytime you have a swap. immediately after the
     new account is a buyer only and the stay on account turns seller only for 1 hour. so in this case illusionist was
     already seller only regardless brahma should have been buyer only". Replaces the 2026-12-13 turn, where the one staying
     was "made seller buyer (not seller only)" at once.
     - The hour (central_server.TURN_SELL_S) is from the turn's clock time (8 PM, 4 AM, noon Regina) and counts while the
       new account is up: no order goes to the one staying, not even one worth 250k+ or one the buyer can't take, and no
       swap for full slots, short stock or mesos. After it as before: a seller that takes orders too, and the swap rules.
       The new account not up (the swap didn't come off): the one staying buys and sells.
     - The new account is the buyer with no store also when the one staying is in sell only mode by its PC. Such an account
       isn't among the live ones (2026-12-02), so the new one counted as the only one and was told to buy and sell. Through
       its first 8 hours while the other is up and only selling; with nobody else up it buys and sells.
     - A PC's own role ("buyer_only", "seller_only") still goes before the server's. The Buyers tab: "seller only until".
     - The server alone: no change in the runners.

230. **Our store is relisted by itself once it has stood 30 minutes and nobody has been in it for a minute (2026-12-15
     ~05:00 CST, HOME-2).** Owner: "i want you to add that shops automatically relist every 30min its been set up when atleast
     1min has passed and nobody is inside. because i see we aren't relisting our items for cheaper due to cut", "make sure
     after 30min of listing (when items get a cut) you relist pretty soon". Illusionists' store, only selling, had stood 3
     hours at its first prices: a cut (227) is taken at a set-up, and nothing closed it but 5 sold slots.
     - store_policy.timed_relist, looked at every 2 s on every buyer/seller beside the 5-sold rule (which stays): 30 minutes
       (pricing.CUT_EVERY_MIN, and 5 s) from the store's opening, kept through a runner's restart. The quick relist
       (store_reprice.txt): the same spot, the inventory only, one cut at most. Someone in it: a minute after they leave.
     - The 34 relists of the three days before all got their spot back; one takes about 2 minutes, the store shut meanwhile.
     - A one-off the same night, by hand and in no rule: Illusionists' Dark Pilfer and Golden Pride (listed at 8,149 and
       6,419) sold to the NPC for 4,200 and 1,900 ("i want you to npc the dark piler and golden price the two items under 10k").

231. **An NPC trip goes at a person's pace and clicks each tab once (2026-12-15 ~05:00 CST, HOME-2).** Owner, after the
     trip of 04:49: "the npc mouse movements were slightly inhumanely fast, slow it down. and i see it clicks the equip tab
     each time. it should only click it once it stays in equip tab until you move it". The fast part was that trip alone: a
     script by hand had left the person's pace (shop_reader.HUMAN) off; the runner's own trips had it.
     - npc_trip.pace: every look, glide and key of a trip, and of tools/npc_buyback.py, at a person's times 1.2, whoever
       starts it (300 px ~0.4 s; that trip's 0.15 s). A tab is clicked once and again only after another one. The wheel turns
       a list up only as far as it has rows out of view (30 notches before, a list of 5 too).
     - A second one-off, by hand and in no rule: Illusionists' Green Maro (listed at 13,599, paid 9,999) to the NPC before its
       next relist ("put it on npc list as well and next relist sell it first").

232. **The buyer stays the buyer for 10 minutes when the seller drops out (2026-12-15 ~05:30 CST, HOME-2).** Owner, on
     Brahma listing a store at 05:21 in Illusionists' sell-only hours: "i see brahma listing a shop??? thats not what we
     agreed to. so what went wrong. is there a bug", then "Yes, fix it". Illusionists' runner was stopped 05:20:38 to 05:24:15
     for the Green Maro trip by hand; after 60 s (TRADER_LIVE_S) Brahma counted as the only account, was told to buy and
     sell and set up a store, closed again when Illusionists was back. A crash or a restart of the seller did the same.
     - central_server._stays_buyer, BUYER_HOLD_S 600 s: the buyer left alone goes on as the buyer, no store, until 10
       minutes after the other's last beat that could take orders (the new column traders.live_at); the one only selling by
       its PC (229) too, from its last beat. Then, or when the other is past its logout: buyer and seller, as before.
     - The seller left alone buys and sells at once, as before. Orders still go only to an account with a beat in 60 s.
     - The server alone: no change in the runners.

233. **The store's timed cuts have no floor (2026-12-15 ~05:40 CST, HOME-2; changes 227).** Owner: "i think there should be no
     70% floor. you should just keep cutting". pricing.LIST_FLOOR is gone: each cut is off the price the one before it left,
     for as long as the thing stands unsold (the 7th cut of a 50,000 item, the 11th of a 183,000 one went under 70%). An NX
     piece is still never under its palette floor. It can be listed under what we paid, as it could before.
     - Last week's three stores replayed with a relist every 30 minutes (230): 91.2M with the floor, 90.8M without, 994 and
       1,014 sales, 7.4% and 9.1% of them at a loss: about even.
     - The runners alone: the server doesn't ask it.

234. **The store's cut is 10% x 250k / (blend + 250k) every 30 minutes, 6% before (2026-12-15 ~05:40 CST, HOME-2; changes
     227).** Owner: "i want to look into increasing the cut aggressiveness. what would it look like if i increased the 6%
     metric to 10% for the cut formula", then, shown the replay below and the advice to stay at 6%: "Go to 10%".
     - 7.1% a cut at 100k, 5% at 250k, 3.3% at 500k, 2% at 1M, 0.5% at 5M. What stands unsold 3 hours is at 64% of a 100k
       blend, 82% of 500k, 89% of 1M (6%: 77, 89 and 93%).
     - Last week's three stores replayed, a relist every 30 minutes, no floor: 4% 94.0M, 6% 90.8M, 8% 88.1M, 10% 86.1M;
       1,004, 1,014, 1,022 and 1,031 sales; 7, 9, 11 and 12% of them at a loss.
     - The cuts already taken are counted again at the new size: what has two of them takes its third from a lower price, one
       bigger step at the first relist after this.
     - The runners alone (pricing.CUT_MOST): the server doesn't ask it.

235. **A relist the store does by itself goes to storage first whenever it's short of 18 (2026-12-15 ~05:55 CST, HOME-2;
     changes 230).** Owner: "given there are so many equipments will illusionist be getting equipments each time to make sure
     he has 18 to list?", then, told it wasn't (only a set-up from nothing went to storage): "have relists go to storage
     anytime it's short of 18".
     - storage_policy.short: what the storage step's take-outs (140, 172, 189) would add, the store's unsold rows counted as
       held: equipment and star sets under 18, then scrolls, Etc and NX while the 18 slots aren't filled. Over 0: the full
       relist (storage, a new plan, the same spot tried first). 0: closed and opened again on the spot, as before.
     - Only the rest of a stack we hold stored is no trip of its own. After a trip that failed, the quick one for 10 minutes.
     - Shut about 3 minutes 15 with a storage trip, about 1 minute 50 without (the last 5 days: 21 and 120 of them); someone
       can take the spot meanwhile, then the usual search.
     - A relist asked for by hand is as before: tools/relist.py quick, --full by way of storage. The runners alone.
     - Fixed ~06:45 the same day: the spot just left was never tried first in a trader's runner (store.ROOMY_ONLY, the search
       after a buy trip, skips the last spot: the owner, 2026-11-25), so the first relist by way of storage went from channel
       20 to 16, as each full relist since 2026-12-11 had gone elsewhere. store.spot_kept: a relist's own spot first, then
       that search; after a buy trip the search alone, as before.

236. **A relist that's due goes the moment nobody is in the store (2026-12-15 ~06:00 CST, HOME-2; changes 230 and the
     5-sold rule).** Owner: "lets cut the relist logic that when a relist is triggered say 5 or more sold or 30min has
     passed, to do it the moment the shop is empty. so if they ever see shop empty they do it. not wait 1min until last
     person there". store_policy.SELL_ONLY_EMPTY_S 60 -> 0 for both triggers, looked at every 2.5 s ("lets do every 2.5s"; ~7 ms a look).
     - Someone in it: never closed on them, as before. A runner started with its store up now counts who came in before its
       start too (it took the store for empty; the minute's wait mostly hid that). The last sale is recorded before the
       relist is planned.
     - The 2026-12-11 replay of 6 days (the 5-sold rule): 1 s empty against 60 s saved 207 minutes of waiting and cut off
       62 sales, 10.0M, about what the saved minutes sell: even.
     - The first relist for its time (Illusionists, 05:58) came 2 minutes after its 30 for the minute's wait and a visitor.

237. **The store is relisted as soon as 9 of its items are due a cut, not only 30 minutes after it opened (2026-12-15 ~06:20
     CST, HOME-2; changes 230).** Owner: "some items have listed for 5min into next relist, we go for a buy order >250k. we
     list again. are we relisting at 30min mark or the 25 min mark when certain number of items get a cut? I personally think
     we should relist earlier at 25min mark if say 9 or more items get a cut". It was the 30 minute mark: an item's minutes
     are kept over a trip, but the store's own 30 started again at its opening, so that item got its cut after 35.
     - store_policy.cuts_ready, CUTS_READY 9: the unsold items whose own 30 minutes since their last cut are up and whose
       price a cut would lower. 9 or more: relisted the moment nobody is in it (236), by way of storage when short (235).
       Fewer: at 30 minutes up, as before. Each set-up keeps its items' timers (list_rule.jsonl, "timer_min" and "next").
     - 4 days of the three stores' openings (274, about 3 in 4 up under 30 minutes) replayed with one clock for all a store
       holds: 33 minutes listed a cut on average before, 59 at most, 30 now; 349 such relists against 258. One in 10 comes
       within 5 minutes of the store's opening; a least time up of 5 minutes offered: "No minimum".

238. **The Fair and Variants tabs show our buy level: the most we'd pay for one, now and back in time (2026-12-15 ~07:00 CST,
     HOME-2; nothing about buying changes).** Owner: "create for me a visualization in the fair and variants tab which
     indicates our buy level. i want to be able to actively see what we are buying at at each point in time given our live
     rules. and see historically what it would have been as well".
     - A green line on the chart (none where we wouldn't buy), "We'd pay now" above it with what set it, a "We'd pay" column
       in both lists, and the line in the Buyers tab's rows. An equipment item on the Fair tab: its most-sold copy's.
     - `buy_level.py`. Now: the served feed, the buyers' table and the hour's offers the server judges orders on. Back in
       time: today's rules (pricing.py's own functions) on the sales, quotes and offers known at each moment, worked out when
       asked from the database, nothing stored: a rule change changes the whole line. It is not what we paid that day. An
       offer those rules would have bought counts as ours at once, as the server does when it sends an order.
     - Held against a separate replay of 386 of a trader's real buys (12-07 to 12-15): the same buy or not on 359, the
       level within 1% on 263 of the 328 with one.

239. **Realized profit shows each sale's cuts: "21% (4)" (2026-12-15 ~07:05 CST, HOME-2; nothing about selling changes).**
     Owner: "in realized sales tab is add a column for cut number and cut % for all the sales", "like it would be 35% (5)".
     - How far under its full price it sold, in all, and how many timed cuts that took. Each PC's report looks the sale up in
       the set-up that listed it at that price (`buyer_report.with_cuts`); "—" for sales from before the cuts (12-15 01:46).
     - "Listed" for an equipment copy is its own hours from the same record: by units, an older copy gone with no sale logged
       took them (a Skull Earrings with 4 cuts and 7.8 h in the store showed 0.0 h).

240. **The store's cut is 15% x 250k / (blend + 250k), not 10% (2026-12-15 ~07:30 CST, HOME-2).** Owner: "lets increase it to
     15%", after 20% and then 10% with 500k in place of 250k were laid out by fair. A cut: 10.7% at 100,000, 8.3% at 200,000,
     5% at 500,000, 3% at 1,000,000, 0.7% at 5,000,000.
     - `pricing.CUT_MOST` 0.15. Every 30 minutes, one a relist, 9 items due (237) and NX's palette floor stay as they were.
     - The cuts something has had count at the new size, so it comes down further at its store's next set-up.
     - The week replayed with a relist every 30 minutes (before 236 and 237): 10% 86.1M and 1,031 sold, 15% 82.1M and 1,054,
       20% 78.6M and 1,067. Told the owner: 10% earned more there; the owner's call.

241. **The buy level line covers all the history there is, is saved, and is kept up with every refresh; a new buy rule is in
     it from then on, never back in time unless the owner says so (2026-12-15 ~07:45 CST, HOME-2; nothing about buying
     changes).** Owner: "green line should span for all items and variants and fair tab across its entire history not just 7
     days"; "include the updating of this buy line with each 15 min refresh right. make sure that it is as computationally
     efficient as possible to not slow down the refresh"; "anytime this buy order logic updates we have to update our
     refresh with it too (no backfill unless i say so but atleast going forward)"; "it loads just as fast as the fair line
     and sales points ... just saved as a data instead of recalc each time".
     - `level_store.py`, `buy_level.db` on the server. Each line once from its first sale by the rules of 2026-12-15; after
       every refresh a process of its own at low priority reads what came in since, once for all lines, and goes on from
       each line's end. The refresh doesn't wait for it. A page reads the saved points.
     - The rules are pricing.py's and equip_feed.py's own functions, so a change of them needs nothing here; the change's
       moment is kept (meta "rules"), every line is looked at then, and what was drawn before stays (238's "a rule change
       changes the whole line" is over). In CLAUDE.md for every session. All of the past again: `--again`, the owner's word.
     - No line: things we never buy, and those with too few sales or whose dearest sale couldn't bring the minimum profit.
       A thing gets its line, from its first sale on, when that changes.
     - The level is looked at every 15 minutes back in time, so a step can be up to 15 minutes late.

242. **The store's cut is 20% x 250k / (blend + 250k), not 15% (2026-12-15 ~07:55 CST, HOME-2).** Owner: "lets increase the cut
     from 15 to 20%". A cut: 14.3% at 100,000, 11.1% at 200,000, 6.7% at 500,000, 4% at 1,000,000, 1% at 5,000,000.
     - `pricing.CUT_MOST` 0.20. Every 30 minutes, one a relist, 9 items due (237), no floor but NX's palette floor: as before.
     - The cuts something has had count at the new size, so it comes down further at its store's next set-up.
     - The week replayed with a relist every 30 minutes (before 236 and 237): 10% 86.1M, 15% 82.1M, 20% 78.6M and 16% of the
       sales at a loss; the owner had these numbers.

243. **In a shop, the buyer skips the rows the game's own list already has sold (2026-12-15 ~09:25 CST, HOME-2).** Owner, asked
     by WORK whether HOME-2 should "build the fix that skips rows the packets already show sold": "Yes, HOME-2 builds it".
     - Order 5414's shop, 09:04:38, two other buyers in it: between our second buy and the third, 0.97 s went on two rows
       the list had sold since our first moment there; somebody took Cargo Pants about 0.2 s before our buy would have
       reached the server. Each such look was 0.3-0.5 s: the cursor put off the list, the greyed row read.
     - `room_crawler.buy_in_shop`: asked of the server's newest list before each order and again after a page turn. Sold:
       the order ends at once ("sold before the click"), no page turned, nothing read; its picture after the last buy.
       Which order goes first, the buys themselves and their pace are as before; with no list the screen decides, as before.

244. **One glove's sales median halves every 20 sales, a one-off (2026-12-15, HOME-1).** Owner, on Work Gloves WDEF 6,
     CR 2, 5 slots left (1082000): "i manually checked all equipments and it really just that one item. so i think we can
     create a one off rule for this item just like gloves for accuracy intermdiate scroll"; over a price floor (its sales
     under 500k not counting): "no i don't like that i like longer half life more"; then "lets do 10x the current half
     life for this glove. which at 2 today is 20", and, shown that 10x becomes 100 when the glove sells a lot: "lets just
     do fixed 20 then".
     - Why: a third of its sales of the week are throwaways (1,500-300,000 beside 0.9-1.3M ones). Its sales median
       halves every 2 sales (N / 8 inside 2-10, decision 215), so the newest two decide it: 259,999 for a 1.1M glove,
       our bid 172k, the fair we bid on anywhere from 2,000 to 1.22M in a week; the 3x ask cap (216) on that median then
       left out every real offer (1.1-1.35M), which is why its chart showed none.
     - The rule: `fair_formula.SALES_HALF_FIXED`, a group (item|copy key) and 20: its sales median halves every 20
       sales whatever its N (60 sales kept, as for every group). Nothing else of its fair, chance or bid changes, and no
       other group has one.
     - Where it is read: the refresh's own median of the group (the ask cap, the item's stat adjustment), the buyers'
       table (the group's "sh", which `equip_feed.price` takes as the half-life: every bid, store price and the Variants
       tab), the buy level's replay and the Variants tab's fair line. A PC bids by it from its next runner restart.
     - On its history (every sale and offer since 11-11, the fair before each sale against that sale;
       research/adaptive_depth/replay6.py, replay7.py the rule as built): the median is 950,000 and the bid 755,842; the
       fair is never under half the offers (at 2: 37% of the last week, 18% of the last two, 8% since 11-20) and stays
       700,000-1,000,000 through the week (2,000-1.22M at 2). The next sale's typical miss: 49.5% on the week (88.9%),
       10.4% on two (9.7%), 7.1% since 11-20 (7.3%). 12 to 20 score alike, under 10 it still collapses, 30 starts to
       lag; 10x (20 to 100 with its N) scored 7.7%. The throwaways still count, so the week's typical miss stays near
       49% at any half-life; the price floor fitted closer (11% on the sales over it) and was not taken.
     - A real move takes about 20 of its sales to move the median halfway (2-3 days at 8 sales a day); a fall is
       followed at once all the same, equipment bidding on the lower of the sales median and the offers.

245. **Every sale of our stores is kept for good on the server, with its exact variant, cuts and discount (2026-12-15 ~12:00
     CST, HOME-2; nothing about buying or selling changes).** Owner: "i want to make sure we are saving this realized trades
     with the item exact variant or item itself and number of cuts and total discount %. as this will eventually become
     valuable data i can use to model selling time and real final sale price".
     - Before: each trading PC's own logs had it all in pieces (`store_sales.jsonl`, `list_rule.jsonl`, `buys.jsonl`, never
       trimmed), and the server only the last 14 days of each account's latest report, replaced every 2 minutes, with no
       variant.
     - Now: ops.db's `realized_sales`, one row a sale, never removed (`buyers.keep_realized`, after each report): account,
       time sold, item, variant (the Variants tab's key; the item id for what isn't regular equipment), serial, units, sold
       at and net each, the blend and full price it was listed by, cuts, % under full in all, hours in our store, hours
       held, when and at what we bought it and its fair then, profit. A later report only fills in what wasn't known.
     - A variant the PC doesn't send is looked up by the copy's serial in the shop reads: the last one before the sale. (As
       first deployed, 12-15 11:50, the table took the newest read: buyers scroll what we sell and put it up again, so 109 of
       546 were saved as what the copy became. The server's next start puts them right by itself.)
     - A copy whose own buy isn't in the report takes its buy order's price, never another copy's.
     - It begins with the timed cuts, 12-15 01:46 CST (`buyers.REALIZED_FROM`); the earlier sales, in it for its first
       half hour, are out. Owner: "for this records database we can just start it today from all of today's sales that had
       the actual cut and cut% logic. previous sales and the cut method was crude and unreliable for data and analysis".
       They are still in each trading PC's own logs.
     - Read it with the PCs' token: `GET /api/realized?since=&until=`.

246. **The store's cut is 10% x 250k / (blend + 250k), not 20% (2026-12-15 ~14:45 CST, HOME-2).** Owner: "the discount rate for
     listing per 30min, lets reduce it from 20% to 10%". A cut: 7.1% at 100,000, 5.6% at 200,000, 3.3% at 500,000, 2% at
     1,000,000, 0.5% at 5,000,000.
     - `pricing.CUT_MOST` 0.10. Every 30 minutes, one a relist, 9 items due (237), no floor but NX's palette floor: as before.
     - The cuts something has had count at the new size (as at 234, 240 and 242), so this time what has been cut goes UP at its
       store's next set-up: of the 18 in Brahma's store of 14:23, 11 would stand higher after their next cut than now (an Arc
       Staff with 5 cuts 36,499 to 51,599, The Nine Dragons with 4 cuts 382,999 to 425,999).
     - The week replayed with a relist every 30 minutes (before 236 and 237): 10% 86.1M and 1,031 sold, 20% 78.6M and 1,067.
     - The runners alone (the server doesn't ask it): each trading PC's store has it from its runner's next start. In the record
       of the sales (245) `cut_pct` tells which size a sale had; the number of cuts alone doesn't.

247. **A buy order whose shop closes within 1 second of the scraper being in it is cancelled (2026-12-15 ~16:00 CST,
     HOME-2).** Owner: "for order 5482, or anything like it where we see the shop close before we left the room and it closed
     within 1 second of us being in it, we should just cancel the buy order instead of following through on it".
     - Order 5482 (Mushmom Spore, 200,000): its shop closed 0.12 s after mini-5-13 was in it; Counterfeits changed channel,
       was in the room 7 s later and read the whole room for a shop that was gone. The one other in 3 days: 5190, 0.28 s.
     - The scraper told a close only after it was done with the room. Now each order's own thread looks for its shop's close
       for that first second and tells the server at once (orders.tell_quick_close); the order itself goes out as fast as
       before.
     - The server cancels that shop's orders, open or with a buyer on its way (central_server.CANCEL_CLOSED_S 1.0): done,
       "skipped: its shop closed 0.12 s after the scraper was in it". Not one a scraper saw since (the shop open again). A
       close after more than a second changes nothing: the order is gone for, as before.
     - The buyer hears it on the way (orders.watch_cancel, in the background: no step of a trip waits for it) and turns back
       before the channel change, before the room's portal, or on arrival; other orders of the trip are still gone for.
     - The Buyers tab: "cancelled, shop shut", not counted as a missed buy.
     - Whether an order is gone for, not what we pay: nothing for the buy level line (241).
     - A scraper on older code still tells it after the room: too late for a buyer on its way, but an order still open is
       cancelled.

248. **The buyer/seller accounts work 8 h shifts, 4 h apart (2026-12-15 ~18:00 CST, HOME-2; replaces their 16 h shifts of
     2026-12-13).** Owner: "i want you to design instead of a 16 hour shift with 8 overlap. a 8 hour shift with 4 overlap for
     the trade accounts the mini 3 account rotations", "can you also set it up so the pc tab accurately reflects it too".
     - central_server.TRADE_STEP_H 4: a swap every 4 h from 8 PM Regina, 8 h in, 4 h out, two in at a time, the same hours
       every day. Illusionists 8 PM to 4 AM and 8 AM to 4 PM, Brahma midnight to 8 AM and noon to 8 PM, Counterfeits 4 AM to
       noon and 4 PM to midnight: 16 h a day each, as before.
     - The swap drill as it was (229): the one coming in is the buyer for its first 4 h, the one staying only sells
       for an hour (TURN_SELL_S), then sells and takes orders too. A swap takes about a minute (Counterfeits 2026-12-15:
       started 12:00:28, the buyer 12:01:26); six a day, three before.
     - The Minis' scrapers stay on their own 16 h clock (ROTATION_H).
     - The PCs tab, from the server's clock: the accounts' heading says 8 h on, 4 h off and the next swap (when, who in, who
       out), each row its hours of every day and when it logs out or is back. "auto" beside a display stays while its PC's
       timer asks every 15 minutes, as HOME-2's does (SHIFT_ASKED_S 600 s to 20 min).
     - The first day only: the change from 16 h to 8 h puts Brahma and Counterfeits near 20 h in some 24, so the 19 h login
       limit (online.LIMIT_S) logs each out for about the last hour of a stretch; from the second day 16 h in any 24.
     - The server alone: the PC's timer asks it which displays run; no runner needs the code.

249. **No login limit (2026-12-15 ~18:25 CST, HOME-2).** Owner, told the 19 hours would log two accounts out for an hour on
     the 8 h shifts' first day: "turn that off the 19 hour limit. we should just have a swap requirement of sorts. but i
     don't know if that can be a requirement the same way the 19hour thing is where you just shut it down. instead i'm just
     saying it keeps doing what it does".
     - online.LIMIT_S None (19 h since 2026-12-07, 16 h before): no account is logged out, kept out or refused an order for
       its hours. They are still counted (logs/online.json, the Buyers tab).
     - The shifts are the one thing that takes an account out (248): 16 h in any 24 as long as the swaps come off; no new
       rule for a swap that doesn't.
     - In a runner from its next start: Illusionists 8 PM, Brahma midnight, Counterfeits 4 AM, all before the limit would
       have taken one out. 248's "first day only" falls away.

250. **NX is bought on the lower of its two medians, as every other kind (2026-12-15 ~18:25 CST, HOME-2).** Owner: "can you
     make it so nx stays consistent with equip scrolls etc where it uses lower of two median quotes / premium and sales as
     the buying trigger" (the same evening, shown the what-if, first "lets keep it as is for now").
     - pricing.KINDS NX "fair" "lower": min(sales median, quote median / 1.10), the blend before. The bid, its chance (N x
       fair) and the green line go by it; the palette floor (the coupon's / 5) still holds it up.
     - Only the buying: our store lists NX at the blend and cuts from there (227), as before. Still NX's own: no credible low
       and no 2.5% to 5% cut on other sellers' offers (164, 195), 10,000 minimum profit.
     - The what-if on 7 days (12-08 to 12-15, 687 NX buys): of the 466 (49.1M) the rules of that evening still bought, 47
       (15.4M) are refused by this, 419 (33.7M) bought. 6 of the 47 had sold (+0.12M), 41 not.
     - The server works it out (research/lean/feed.step1), so every PC has it from the server's first refresh after the
       deploy, no runner restart. The green line's past stays as drawn.

251. **Our own stores' sales and quotes count as any shop's, everywhere (2026-12-15 ~20:30 CST, HOME-2).** Owner: "i want to
     do that all our sales and quotes are logged without dicrimination as one of the market. in fact you should assess if
     there are anyotherwhere it is like that to see if we should not do that"; then "i don't want to measure it just
     implement it and make sure its correctly implemented. as the logic is consistent."
     - Now counted, left out before: our listings in the fair's quotes, so its quote median and N (sales_fair.new_quotes);
       the hour's offers and shop reads (low_offers: the buy line, the credible low and the cheapest of every item); an
       equipment copy's credible low and unsold copies (sales_fair.asks_of); the green line (buy_level, level_store); the
       backtests' tape (tools/market_tape.py); the volumes of the hand-run not-traded list (tools/equip_exclude.py: not
       run again for this).
     - Our sales already counted, on the terms of everyone's: what had sold by the shop's one read. Still so.
     - Not the market's data, as before: we never buy from our own store (buyer.own_store), so it isn't in the lists of
       offers to buy (the Deviation and Equipment tabs); the labels "ours" of the Variants and Buyers tabs; what we BUY is
       no sale (2026-12-10) and an equipment offer we ordered no quote (228).
     - Ours and a stranger's shop give the same numbers: the twin worlds of tests/test_sales_fair.py, test_low_offers.py and
       test_buy_level.py.
     - From the deploy on: our openings read before it are not gone back for, and no line or fair of the past is redrawn.
     - Known and told the owner: an item few others offer follows our own timed cuts down (227: a relist every 30 minutes or
       so is a new opening, so a new quote). Simulated for 1,000,000 with 10 other quotes a day, no sale, every opening read:
       after 12 hours our price at 2% of the starting fair, 62% before this; with 50 other quotes a day no difference.

252. **The hold list is 3 items, held for ever, bought at 0.99 x the lower median (2026-12-16 ~02:30 UTC, HOME-1).** Owner:
     "these are the 3 items on my hold. make sure this is working. and i hold them forever. and no other items are on my
     hold list" and "we instead of our usual buy trigger, have a new buy trigger just for these 3 items. it is: .99 * lower
     of sales median and offer median/ premium"; then "Yes, build it".
     - Held (trade_items.HOLD_IDS, HOLD_COPIES; central_server.HOLD_IDS for the swap): Ink-and-Wash Painting Name Tag Ring
       (1112223), Soft Chocolate Fondue Scepter (1702048), and only the Work Gloves copy WATK 10, WDEF 6, CR 2, 0 slots
       (1082000 by its copy key). Never listed, never sold to an NPC, never moved in a swap. The 20 held before (crate
       pieces, NX at a fair of 1M+) are sold again as usual.
     - Bought at pricing.HOLD_BID 0.99 x fair (step 1's lower: min(sales median, quote median / premium); for the gloves
       the copy's own, equip_feed's fair_formula) in place of the cap, minimum profit, chance, new item's cut, sales count
       and the 12.5% buy line. Every other item as before. No limit on how many: mesos and space only.
     - Where: pricing.units (item_id), equip_feed.decide_key, central_server._judge_order and _rule, buyer.order_units and
       the scraper's page loop. The Variants and Fair tabs' green buy-level line (research/lean/buy_level.py) still draws
       the usual rule for these 3. tests/test_hold_list_buy.py.

253. **The chance's bar and the listing cut's both 400,000, the cut 15% (2026-12-16 ~04:30 UTC, HOME-1).** Owner, after the replay of
     our buys since 12-15 (400k: 29 of 269 buys not made, 3.8M of 56.9M expected profit) and the tables by fair: "ok lets
     do both for now 400k is the parameter for both for now", then "actually reduce equipments back to 80k, just the 250k
     to 400k for those 2 formulas" (equipment's minimum profit stays 80,000; 100,000 was asked, then taken back).
     - pricing.CHANCE_BAR 250,000 -> 400,000: the chance N x fair / (N x fair + 400,000), every kind (226). Our bid on
       what we buy: about 74.5% -> 71.6% of fair at the median.
     - pricing.CUT_FAIR 250,000 -> 400,000 and CUT_MOST 10% -> 15% (owner, same hour: "lets increase the cut % from 10 to
       15%. and implement that"): each 30-min cut 15% x 400k / (blend + 400k): 12% at 100,000, 6.7% at 500,000, 4.3% at
       1,000,000, 1.1% at 5,000,000 (227, 246).
     - The buy-level line follows from the next refresh after the deploy (no backfill). Scrapers, buyers and stores at
       their runner restart.

254. **What was bought for an NPC is sold there at the first chance, whatever it brings (2026-12-16 ~05:30 UTC,
     HOME-1).** Owner: "i want to add npc logic that each time you have npc sellable items you just go and sell them asap
     after next buy order or shop will restart. no matter what amount. just go sell exactly what yo ushould sell to npc at
     first availability".
     - store.NPC_TRIP_MIN 25,000 -> 1: any amount makes the trip.
     - The seller: as before, before its store opens or restarts (store.open_own -> npc_trip.sell_held).
     - The buyer, which has no store and so never went: npc_trip.sell_held in its wait between buy orders (task_runner),
       at most a minute after a buy trip, never with an order waiting or our store's window up.
     - What goes is unchanged: store.npc_bound, only what was bought on an NPC order (decision 177), not the hold list,
       not what the store's plan lists. A trip once started isn't cut short by an order (the order waits for it).

255. **Every sale of our own stores is a sale of the market, seen by a scraper or not (2026-12-16 ~13:30 UTC, HOME-1).**
     Owner: "i think fundementally our own sales should be included in the sales data points. so can you make it so its
     included even if a scraper didn't see it. and backtrack and find all our sales and push it into the sales database
     and refit and republish the website and deploy".
     - Replaces 251's "our sales on the terms of everyone's: what had sold by the shop's one read": scrapers saw 451 of
       ~3,200 sales of our stores (Brahma 248, Counterfeits 117, Illusionists 86).
     - own_sales.py: each sale of a trader's ledger (logs/store_sales.jsonl, the game server's own list; the buyer report's
       14 days every 2 minutes, central_server.keep_realized) is put in central.db as a read of our store that saw the
       slot sold (source "own", no machine, local_id the sale's key, as buyers.realized_rows' n): sales.record_for_scan
       works it out as any shop's sale (exact time, units and price each; equipment with the copy's stats as last read
       in a shop), a rebuild of every sale too. sales.py unchanged.
     - A scraper's read of our store from that account's first ledger sale on is no sale (central_server.our_units): the
       ledger has it. Before it (and AMWF / Thrifty / Thrift, no ledger) as before.
     - Backfill: HOME-1's Brahma ledger (11-25 to 12-06), HOME-2's Counterfeits (from 12-01 22:17 CST), Illusionists (from
       12-04) and Brahma (from 12-07); the scraper reads of our stores since worked out again (own_sales.py --again).
     - No refit (owner, after: "fair refit just leave it. as long as in future our sales are part of sales data im ok and
       its fitted to that then"): the 15-minute run read the 3,197 sales put in like any late sale (in its time order,
       its N faded by its age); the fairs and lines drawn before stay. A run from the first sale, if ever, reads the sales
       in time order (research/lean/sales_fair.BY_TIME); runs that go on read by id, as before.
     - Deployed 2026-12-16 13:24 UTC (808b09f, both copies); backfill 3,197 sales (2,049 + 1,353 + 1,072 units, 884M
       mesos), 1,157 scraper reads of our stores worked out again. The ~450 sales those reads had were read by the
       13:33 run before they left the table: counted twice in the fair state until newer sales push them out.

256. **A scraper on this PC's own line, only where the owner allows it; WORK's :5 and :6 first (2026-12-16 ~14:00 UTC,
     WORK).** Owner, in WORK's chat: "ok for your scraper runner, i want you to have the wayland sandbox setting that its
     still scraper but doesn't use vpn with mysterium. it just uses local ip address. implement that as an option (which
     only i can allow and is off by default) and then restart your runners on it."
     - home_line.uses_home_line: a scraper (not a buyer/seller) is on this PC's own line when its config says
       "vpn_netns": false AND "scraper_home_line" holds the owner's words and date; without the key, or with true or an
       empty string, it is its VPN as before (decision of 2026-12-03 otherwise unchanged). Every place that picks a
       display's network goes by it: linux/sandbox.sh (pasta in this PC's own network, MM_NO_VPN), shift_follow.sh (no
       tunnel to check or take down), keep_runner.sh and exit_watch.py (no exit to watch), account_recover_mac (no
       tunnel to take down for a new exit), new_display.sh and setup_own_display.sh.
     - account_recover_mac.current_exit on the own line reads the sandbox's own record (sandbox_exit.py), not
       vpn_netns.sh status: a tunnel mm<N> left up from before isn't the sandbox's exit.
     - Only the owner allows it: every session here has passwordless sudo, so nothing on a PC can stop a session by
       itself; the key holds the owner's words, and CLAUDE.md says a session sets it only on the owner's word in its own
       chat, never on a peer's relay.
     - WORK: :5 and :6 (work-1.2.1, work-1.1.1) set; their tunnels mm5 and mm6 taken down with their sign-ins kept
       (1f0ba701), so they can go back by removing the two keys. Each account signs in once on this PC's address (the
       new-exit sign-in, Google).
     - The PCs tab (owner: "make sure pc tab reflects it"): vpn_plans.py report sends the PC's displays on its own line
       (own_line, by home_line.py), the server keeps them with its tunnels, and the Mysterium card says "No VPN, on their
       PC's own line: ...". :6 first: 07:54 CST on this PC's own network, icbc signed in on it by itself (Google).

257. **No VPN, no sandbox: the next round of sign-in tries after 1 min, not 2 (2026-12-16 ~13:50 UTC, HOME-2).** Owner,
     with :12 waiting while Mysterium answered 429: "shorten sign-in tries to 1min". login.WAIT_NO_VPN_S 120 -> 60. The
     other waits stay: 30 s between the 5 tries of a round, 5 min after a round that failed for another reason, 30 min
     in the game's maintenance.

258. **A good VPN connection is kept, never dropped for an older one (2026-12-16 ~14:00 UTC, HOME-2).** Owner, after :12 dropped
     two working exits because they were new to it and then got Mysterium's 429 on every connect: "i prefer an older
     connection but you shouldn't be dropping good connected vpn if you are already on one... fix that". vpn_netns.sh
     connect: the saved connection and the display's own cities are still tried first; the first exit that reaches out
     and is fast enough is kept, new or not (KNOWN_TRIES, up to 3 connects more, removed; it was owner, 2026-12-14: "try
     to use one of the ones we had before"). A new exit can mean a Google sign-in. Exits that are dead, slow or marked
     unreliable are passed over as before.

259. **The VPN split is 15/15 on sallyliu and 10/10 on richardzhangg in every shift (2026-12-16 ~14:05 UTC, HOME-2).** Owner, with WORK
     off the VPN (256): "i want you to set it up so that the 16/15 becomes a 15/15 and 10/10 ... so we don't have over
     subscription vpn issues", "see for all shifts that it is set up where it is 15/15 and 10/10".
     - sallyliu (0326ac65): 12 on the Minis (one each, two on mini-2 and mini-4) + 3 on HOME-1. richardzhangg (1f0ba701): 8 on the
       Minis (one each but mini-2 and mini-4) + 2 on HOME-2. WORK none: its mm5 and mm6 stay down.
     - What was wrong: HOME-2's set 2 pair (:7, :13) was both on sallyliu, its set 1 pair (:10, :12) one on each: 17 and 16.
       Now HOME-2 has two richardzhangg sign-ins passed at each turn (shift_follow.sh groups 7+10 13+12), its three sallyliu
       ones parked unused in mm5, mm6 and mm8: never connect them, sallyliu has no room.
     - A Mini's three displays stay one group, so its two sign-ins go on at each turn and its count never changes. No sign-in is
       added or moved to the other account without counting every shift first.

260. **"Shop not there" shows the order's room with the shop's place ringed, not the Entrance (2026-12-16 ~19:00 UTC, HOME-2).** Owner:
     "when i get shop not there, i get a screenshot of the character in the fm main room. which is useless information to
     me. you can just not take that screen shot ... just shows the room the shop was suppose to be in. and circle where the
     shop was suppose to be from packet data ... check to make sure that is computationally fast and not a drag on server".
     - room_mover.order_trip: a "not seen" order's picture is taken as the trip leaves its room, after the buying, with a
       red ring at the order's sign point (the server's place for that shop when the scraper read it; buyer.ring_shop). The
       picture after the trip, back at the Entrance, is no longer taken for any order.
     - Checked on 4 live rooms of both layouts: all 66 shops inside their ring, 64 of them by points stored at an earlier
       read. The picture takes 3 ms, the ring under 1 ms; one picture of ~300 KB a miss, as before (about 5 a day, kept a
       week). No server change.

261. **The Buyers tab's Low 60m is now "Refused": everything our own rules said no to (2026-12-16 ~19:30 UTC, HOME-2).** Owner: "can we have
     these group of refused in the low 60min tab. and just rename that tab as refused tab. so it has all the refused orders
     there instead of making our market share and total market share numbers incorrect with those data points".
     - "refused by the buy rule" rows moved out of Trades into it, beside "over low line" and "not a buy at list price".
       They are in no number above: the market edge left them out already (73.6% of the last 24 h; 71.7% had they counted),
       the order count at the top does now (263 -> 260).
     - The outcome names the rule ("under 5 sales", "over our bid", "under min profit"); the server keeps the why of a
       no-order it would have refused (lows "why"). Owner: "is that min 5 identical sales rule?": it was the 5 sales of
       the item (all 13 no-orders of 24 h, new Christmas NX); the identical one is equipment's, 3.
     - A refused row stays there even when today's minimums would hide it from Trades (buyers.rule_skips).

262. **The green line puts a late sale at its own date (2026-12-16 ~20:10 UTC, HOME-2).** Owner, on the Ink-and-Wash Painting Name Tag
     Ring's dip: "why was there a dip. and is that justified"; then "yes push and implement and deploy this. i want our sales
     to be accurate in when its put in".
     - 255 put 3,290 old sales of our stores in at once at 13:21 UTC. The buy rule (sales_fair.add_sale) has them at their own
       times; the line's replay (buy_level.Group) put each last, as if just sold: the ring's line fell to 6.79M, then 4.77M,
       beside a real bid of 7.5-7.6M. Of 525 traded items' lines 158 moved over 3% then, 73 were still off six hours later.
     - Group puts a sale or quote at its own time now. The lines of every item our ledgers' sales came into are worked out
       again once, from 13:21 UTC on (level_store.LATE); the points before it stay as drawn.
     - A sale at a price we'd have paid ourselves still counts (tested on 227,193 sales of 554 items, the sales median alone:
       the next sale missed by 9.55% as now, 11.84% never counting them, 9.51% only once a second follows). Not changed.

263. **Each sale of our stores counts once (2026-12-16 ~20:50 UTC, HOME-2).** Owner: "yes we need to make sure our sales only gets included once. so logic should be when it
     sold it gets sent to sales data. but it is checked if it was already scraped. if scraped then ignore. if not then
     included." (Asked: the sales counted twice in the live fair taken out, or left to clear on their own.)
     - Each sale of our stores counts once, by the copy that was in first (own_sales.counted, asked by
       central_server.our_units as each is worked out). Our ledger's sale: left out when a scraper's read of that opening
       already counts it, included otherwise. A scraper's read: only what our ledger doesn't have in already. The same
       sale: our account, the item, the price each, the opening it sold in, unit for unit. Replaces 255's "a scraper's
       read of our store never counts", which lost a sale if a ledger ever missed one.
     - In practice the ledger's copy is first (it has the sale's own second, and the sales are worked out in time order), so
       a sale is at the second it sold (262).
     - Tried on 2026-12-14 12:00 on: 535 ledger sales (594 units), 71 of them also read sold by a scraper, every one of the
       71 found at its item and price; 594 counted whatever order the two came in, in 400 scrambled orders and in a rebuild.
     - A star or bullet set sold out has no listed_quantity in a scraper's read: counted as sold all the same (own_sales.SOLD;
       missed by the first cleanup, 21:35 UTC, taken by the second).
     - One time, at the first refresh on this code (sales_fair.once, the state's meta "once"): the scraper's copies of our
       sales out of the kept fair, the buyer's equipment groups and the Fair tab's sales, where our ledger's copy is in
       too. The fair line so far stays as drawn.

264. **The store's cut back to 10% a half hour (2026-12-16 ~21:00 UTC, HOME-1).** Owner: "i want to reduce the discount per
     30min for listing from 15% as the parameter to 10%".
     - pricing.CUT_MOST 15% -> 10%, CUT_FAIR stays 400,000 (253): each 30-min cut 10% x 400k / (blend + 400k): 8% at
       100,000, 4.4% at 500,000, 2.9% at 1,000,000, 0.7% at 5,000,000. NX still never under its palette floor.
     - Only our stores use it (store.py, on the PC): they take it at their runner restart. Nothing on the server reads it.

265. **No limit on offers in the fair (2026-12-16 ~23:55 UTC, HOME-2).** Owner: "i want us to just remove this 3x offer logic limit for
     offers. so everything the same except just include all offer data point and not limit it ... make sure everything else is
     exactly the same. you don't need to refit all the lines just make sure this is what is going forwards how fairs are
     calculated."
     - The 3x ask cap (216) is out of the refresh (sales_fair.run) and the buy line (buy_level.Group.quote);
       fair_formula.over_cap and ASK_CAP gone. Premiums, weights, half-lives, the buy and list rules: as they were.
     - From the first refresh on: the offers left out until then stay out (no --whole, no line drawn again). What was
       read before fades (half every day), so a fair is wholly on the new rule after a few days.
     - Tested before (894,894 sales, 7.84M offers, 11-10 to 12-16, the mesos-weighted miss of the next sale): 9.80 -> 9.75%
       (the lower of the two 10.47 -> 10.45%), equipment 19.79 -> 19.54%; 3x the blended fair 9.78%, 2x it 9.83%.

266. **The store's cut down to 8% a half hour (2026-12-17 ~01:20 UTC, HOME-1).** Owner: "ok lets reduce the cut from 10% to
     8%", "the discount for listing 30min".
     - pricing.CUT_MOST 10% -> 8%, CUT_FAIR stays 400,000 (253): each 30-min cut 8% x 400k / (blend + 400k): 6.4% at
       100,000, 3.6% at 500,000, 2.3% at 1,000,000, 0.6% at 5,000,000. NX still never under its palette floor.
     - Only our stores use it (store.py, on the PC): they take it at their runner restart. Nothing on the server reads it.

267. **Less kept on each PC's disk (2026-12-17 ~03:45 UTC, HOME-1).** Owner: "look at all storage we have and see of
     everything what i can do to clean it up ... and see in terms of what we store what we can cut stored additional per
     day in half. i don't want to run into another storage issue", "Yes, all of it", "and push and merge your growth fixes
     so all other runner pc gets it as well".
     - Why: on 12-16 at 19:52-20:02 CST a market tape pull on HOME-1 took the disk under 2 GB; the low-disk guard stopped
       all six scrapers, and D, F and G stayed down for their shift until restarted by hand at 21:30.
     - sync_client.PACKET_KEEP_DAYS 90 -> 30: captures/packets (~50 MB a day per display) stops at ~1.5 GB a display
       instead of ~4.5 GB. Each PC prunes at its runner's next restart.
     - client-server analysis/tls-keys-watch.sh (980507d): each tls-scan-*.pkl memory scan deleted after its keys are
       found (~0.45 GB a day on HOME-1, never deleted until then). Live at each key watcher's next start.
     - HOME-1 cleaned by hand the same night, 4.8 -> ~35 GB free: old central.db, the tape, research data files, the
       scans, Claude scratch, deploy tarballs, journal and apt caches.

268. **The hold list's items live in storage, counted and valued apart (2026-12-17 ~08:50 UTC, HOME-1).** Owner: "i want
     you to add logic for held items. where: 1. you always put them in the storage box after purchase or if they are just
     in inventory. you never take them out of the storage box. In the buyers tab under storage box, you show what item
     (Short name and count you have) so WG, IN, CS for the 3 items and the count. in the wealth part of buyer tab you have
     a split out $m for just those items fair that you don't for inventory. so its split out of inventory for held";
     "lets rename holdings to inven", then "stock".
     - storage_policy: every held one (store.on_hold: HOLD_IDS, the Work Gloves copy by its stats) stored first at each
       storage trip, whatever its tab holds (only storage's free slots limit it); never taken out to fill a store, never
       swapped out. A buyer stores while it waits with no order; a seller with its store up at its next relist.
     - storage.record_items marks them (held, and their fair by storage_policy.fair_of: the copy's own stats).
     - Buyers tab: a Held row under Storage (trade_items.HOLD_SHORT: WG, IN, CS and their count in storage); Wealth reads
       mesos · stock · held, held at their fair, out of the stock ("Holdings" is "Stock" now). PCs at runner restart;
       the server at its deploy (IN and CS by their id at once, WG once its PC marks it).

269. **A Held section on the Buyers tab; stored ones reported at each start (2026-12-17 ~08:59 UTC, HOME-1).** Owner:
     "in buyers tab, holdings section should be renamed stock and there should be a new section of held and restart all
     traders so this gets active when done. and also illusionist has WG 1 in storage. why isn't that recorded. and make
     sure all old buys are".
     - Held: each account's held rows (short name, where, units, paid each from their buys, fair, worth, hours held);
       a held equipment copy's paid isn't told from its item's other copies' (shown —).
     - Illusionists' stored Work Gloves came from a storage report of the code before 268, which didn't mark held copies,
       and a report was only sent after a trip: each runner now sends one at its first storage tick, trip or not.

270. **Deco items can't be stored; Held counts them where they are (2026-12-17 ~12:55 UTC, HOME-2).** Owner: "i want to make
     sure the held items are stored", then "ok so storage can't store deco items. thats good to know. in that case you can
     just remove deco part of under storage in character summary. and automatically have it in held updated correctly. so
     it still shows how many we have."
     - Looked at on Counterfeits (06:47 CST, its held IN ring in the Deco tab): the Storage Keeper's window has Equip, Use,
       Set-up and Etc tabs only, the ring under none of them. So 268's "always stored" is for WG; IN and CS stay in
       the bag's Deco tab (never listed or sold all the same, store.on_hold).
     - Buyers tab, each account's summary: the Storage line without Deco; the Held line counts the hold list's wherever
       they are (buyers.held_counts: bag and storage, each once; it was storage only: Brahma's 4 IN showed 0). The Held
       section's hint says where each is. Live at the server's deploy; nothing changes on the PCs.

271. **The PCs tab says when the game is under maintenance (2026-12-17 ~13:05 UTC, HOME-2).** Owner, at the 7 AM CST
     maintenance: "the shift and keeper and running is exactly the same with the correct swaps ... except you just try
     every 30min right to get in. and on the pc website it will tell you that it is undermaintenance for the ifnormation
     line?"
     - Shifts, keepers and the login's 30 min rounds: unchanged (login.ensure_in_game, maintenance.py).
     - New: a PC whose log last saw the maintenance (the game's popup, the launcher's words, the login's 30 min wait;
       central_server.pc_maintenance) shows "under maintenance" in amber, and its information line says so and when it
       was seen; gone at its next "back in the game" or room read. A buyer/seller keeps its hours on the line. Not shown for
       a PC whose shift is over. From the PCs' own logs: nothing changes on the PCs, live at the server's deploy.

272. **In a maintenance, a sign-in at every :10 and :40 (2026-12-17 ~13:15 UTC, HOME-2).** Owner: "i think when it sees
     maintenance, again it should have pc page show it. but also it should try to log in again at the :10 and :40 time
     rather than just a random 30min interval from last try. so it logs attempt again at 7:40 next, then 8:10 next."
     - maintenance.TRY_AT, next_try; login.ensure_in_game: a round that saw the maintenance is followed by the next one at
       the next :10 or :40 of the clock (was 30 min after its last try). With no game window left its other 4 tries are
       skipped: only a round's first try starts the client. Other waits as before (5 min, 1 min without a VPN).
     - The PCs tab's line names the time: "tries to sign in again at 7:40 AM" (pc_maintenance reads the login's line; a
       runner on the old code: 30 min after its own).
     - Found at this maintenance: a buyer/seller whose game closed never signed in again by itself. Counterfeits read the
       missing window every 40 s, Brahma took its store for standing. Its loop now looks for the closed window each pass:
       out of the game and no orders at once, its last sales logged, the login's rounds, then its store set up anew.
     - On a PC at its runner's next start (a display started at a shift's turn pulls main first).

273. **The game's white popup opens the launcher again; only the launcher's word is a maintenance (2026-12-17 ~13:30 UTC,
     HOME-2).** Owner: "there are two different prompts ... one is in launcher with explicit maintenance other is a white
     popup with 3 possibilities with 1. being maintenance. is that all correctly accounted for", then "what does white
     popup do then. retry launcher? then how come it didnt do that and is staying at white popup. fix it".
     - Its three reasons: a maintenance, a banned IP, an unstable connection. It was taken for a maintenance by itself.
       Now: closed, and the launcher opened at once, on any try of a round (login.ensure_in_game); when it comes after
       PLAY, the launcher is quit and opened again (account_recover_mac._launch, up to 3 times, then all restarted). The
       launcher's "The game is currently under maintenance" is the maintenance: the next try at :10 or :40. Without
       it: the usual 5 min between rounds.
     - It stayed up on Brahma (07:01 to 07:20 CST) because a buyer/seller's loop never looked for the closed game: 272's
       fix, on :8 since 07:15 and :11 since 07:20.
     - The PCs tab says "under maintenance" from the launcher's word on, not the popup's.
274. **Everything starts again by itself after a reboot (2026-12-17 ~14:15 UTC, HOME-2).** Owner, asked after the check
   whether linux-home-2 can run three weeks alone (three sudden resets, 12-11 to 12-14, and each time nothing ran until
   someone logged in and removed the shift files by hand): "ok lets set it up auto restart everything after a reboot".
   For every PC, by the code: linux/shift_follow.sh starts again a display that was started this shift but before this
   login, waits for the desktop, and its timer looks 90 s and 5 min after a login too (--install writes that). Buyer/seller
   report timers are unit files now (linux/buyer_report_timers.sh N ...), not systemd-run's. For linux-home-2 alone:
   automatic login (/etc/gdm3/custom.conf), without which no display can start: they are windows of the desktop. After a
   power cut the PC must also turn itself on: a BIOS setting, by hand (not readable from Linux on the HP).
275. **The way back after a reboot, for every PC (2026-12-17 ~14:50 UTC, HOME-2).** Owner, after linux-home-2's test restart
   (the desktop and the displays came back by themselves; HOME-2-NA ran, but nobody could reach it): "this restart had issues.
   mainly with the home-2-NA session disappearing ... fix it", then "push the proper framework to github so other home and
   mini and work pc can reused it". Cause: it started 4 s before the Wi-Fi, and Remote Control tries once. Claude without the
   app now starts once the network answers (linux/net_wait.sh, both services); linux/claude_session.sh also starts it again
   when it is cut off for 90 s while idle. The steps for any PC: linux/AFTER_REBOOT.md; the check: linux/after_reboot.sh.
   Nothing changes on another PC until its own Claude does the steps on the owner's word (automatic login above all).
276. **A game update tells the PC's Claude by itself (2026-12-17 ~15:00 UTC, HOME-2-NA).** Owner, after the three-week check named
   game patches as the likeliest thing to still need them, and what the check would do was explained: "yes build it. and after
   this patch comes back you might have to redo all packet logic again just a heads up". patch_check.py, every 5 minutes on
   linux-home-2 (mm-patch-check.timer): a game version packet_numbers.py doesn't know, here or on GitHub, is told once to
   HOME-2-NA, 15 minutes after the first display's alert (90 after the new game file when no display got in). The session
   then follows PATCH_UPDATE.md, pushes and tells the owner; no display is restarted for it without their OK.
277. **The patch check runs only after a maintenance that replaced the game's file (2026-12-17 ~15:10 UTC, HOME-2-NA).** Owner, of
   276's look every 5 minutes: "thats stupid right. you should only do it after a maintenance". The timer is gone: systemd
   waits for a change of a display's MapleStory.exe (mm-patch-check.path) and only then starts the check, which ends once the
   session has the message, or after 30 minutes when the version is one we know. One look after a login (a reboot halfway).
278. **After a game update the session does everything without asking, the restarts too (2026-12-17 ~15:20 UTC, HOME-2-NA).**
   Owner: "you said you don't restart displays. why not. after every patch everything goes back to OCR logic ... you should
   directly just fix everything and when it looks good, restart with the packet data. then monitor to see its working fine
   then done. and push and merge and save all the work ... automatic to the point where I don't need to prompt you at all".
   PATCH_UPDATE.md's top: the order, and what else broke after the last two updates. linux/patch_restart.sh N restarts a
   display onto the new numbers and watches it read by them: a scraper at once, a trader when its store closes by itself
   (45 min at most), as the new numbers need the game closed.
279. **Shorter rounds after a game update (2026-12-17 ~15:20 UTC, HOME-2-NA).** Owner: "you should shorten the time of
   monitoring. so instead of 15min you should just wait 5min and traders you should give 15min instead of 45 min, etc. ... i
   want shorter faster iterations until the entire workflow is working fully for a new patch". The session is told 5 minutes
   after the first alert (was 15), 20 after a new game file when no display got in (was 90); a restarted display is looked at
   for 5 minutes in the game (was 15); a trader's store gets 15 minutes to close by itself (was 45), then the next idle
   moment. One scraper first, then the rest, round after round until the whole list in PATCH_UPDATE.md was seen working.
280. **Buying goes on after a maintenance (2026-12-17 ~18:00 UTC, HOME-2-NA).** Owner: "why is buying paused. i want it up
   asap". The price feed's age (nothing is bought past 4 hours, decision of 2026-10-13) was the time of the newest sale any
   scraper saw (since ec7a98a, 2026-12-05). After 4.5 hours of maintenance every shop was new and none had been seen sold
   from, so the traders bought nothing although the server worked the prices out every 15 minutes. The age is now since the
   prices were last worked out (buyer.py feed_age; the 4 hours stay). An order still needs an offer a scraper just saw.
281. **A VPN exit never used: 174.95.3.110, Quebec (2026-12-17 ~19:10 UTC, HOME-2-NA).** Owner: "VPN exit 174.95.3.110 the
   quebec one, please put this in blocked ip addresses as in ones we will nto use". linux/vpn_netns.sh BLOCKED_EXITS, for good
   and on every PC: a connect, a saved connection or an open tunnel that comes out on it goes on to another exit, and
   linux/sandbox.sh starts no display there. The automatic list of unreliable exits stays off (the owner's word of
   2026-12-07), and no other exit is left out. A display already on it moves at its next start on this code.
282. **The store's cut back up to 10% a half hour (2026-12-17 ~19:30 UTC, HOME-1-NA).** Owner: "lets increase the cut
     discount 30min from 8% to 10%". pricing.CUT_MOST 8% -> 10% (undoes 266), CUT_FAIR stays 400,000: each 30-min cut 10% x
     400k / (blend + 400k): 8% at 100,000, 4.4% at 500,000, 2.9% at 1,000,000, 0.7% at 5,000,000. NX still never under its
     palette floor. Only our stores use it (store.py): PCs take it at their runner restart; nothing on the server reads it.
283. **A game update has one lead, and running displays take the new numbers by themselves (2026-12-17 ~20:00 UTC, HOME-2-NA).**
   Owner: "each pc just did its own thing. but it should be more you get scraper logic to packet protocol working and you get
   trader logic to packet protocol working and it runs. im a little concerned when you have multiple claude sessions all working
   on the same thing or some mini sessions just not updating ocr to packet at all. it should be coordinately and then rolled out
   in a simple well planned way ... review the patch update logic and see what you can do to improve it".
   - That day the numbers were on main at 11:48 CST and the last display read by packets at 12:49: each PC's session had to
     restart its own displays; about half changed over only because the noon shift turn started them anew.
   - Now: HOME-2-NA leads for all PCs (CLAUDE.md, PATCH_UPDATE.md's plan): scrapers first, tried on one display before they are
     pushed, then every scraper, then buyers/sellers (packet_numbers.SCRAPERS_ONLY until theirs were seen working).
   - A display whose game's version isn't known looks at GitHub once a minute and goes on by packets from its next room, its
     game, sign-in and store left alone (packet_numbers.follow, refresh; packet_proxy.py renumbers the open connection). New
     numbers alone no longer close a game at a runner's start either (linux/pull_main.sh).
   - tools/patch_rollout.py: try, check, fleet. Tested on made-up traffic (tests/test_numbers_live.py) and on two recorded game
     connections of that day (:7 and :11), every message as the displays' own proxy had read it; not yet on a live update.
   - A fix in other code still needs a restart: at each display's next start, or at once on the owner's word.
284. **A buy asks for what is left as it types (2026-12-17 ~21:00 UTC, HOME-2-NA).** Owner, of order 6018 (14 Ancient Scrolls; one
   sold while Brahma was in the shop, its 14 refused, the other 13 bought by Illusionists): "would brahma have retried it for
   the remaining quantity ... I want to make sure we buy whatever there is". It would have, but 5.6 s after the refusal. The
   server's newest list of the shop had said 13 left 0.7 s before the 14 was typed. Now that list is asked as the number is
   typed (fewer left: that many) and again once it's entered (fewer: the refusal closed unread, the second try buys the rest);
   the buy's record has what was asked for (buyer.Stock, packet_shop.left_in_shop). Never more than the order's units. One
   such refusal in 228 buys of more than one unit so far. On a trader from its next start.
285. **The traders' inputs: a little more variability at the speed they have (2026-12-17 ~21:45 UTC, HOME-2-NA).** Owner, after a
   review of every input of a buyer/seller: "effectively i just want 10% more variability with existing speed to a slightly
   slower one. don't overcorrect. i like the speed as is."
   - A price's and count's digits while listing: 0.10-0.25 s from one press to the next, typically 0.115 (was 0.103, 0.056 at
     its soonest, the same key twice too), each held 0.04 s or more (store.DIGIT_GAP_S).
   - A buy trip's glides: as fast as before at the fastest, 10% slower at the slowest, ~6% slower on average
     (shop_reader.TOP_GLIDE_SPREAD). "no small correction and no overshooting".
   - A buy's boxes: the wait before the Enter ~0.015 s longer on average, its spread 1.6x (buyer.RUSH_SETTLE_S).
   - Kept, asked about: the cursor waits on the order's sign before the room shows ("i want it there"); storage's, the NPC's
     and the walk's pauses; the 30-minute relist; the shifts' turns on the hour. Not to be proposed again.
   - Two inputs at once: none found. One thread sends every input; no two of 11,228 recorded actions within 150 ms. Keys held
     together are a walk's or a jump's (arrow + Up, arrow or Down + Shift).
286. **The wheel's notches a little more varied; a buy box's key never under 0.1 s (2026-12-17 ~22:30 UTC, HOME-2-NA).** Owner:
   "scrolling lets do more variance between each notch just slightly. also buy box i want to make sure its max .1s after
   shadow shows. i dont want it too fast".
   - Between the notches of one turn: 0.05-0.115 s, ~0.072 typically (an even 0.05-0.09 before; game_io/linux.py wheel_gap). No
     pause every few notches: the game ignored a notch 0.2-0.9 s after the last one.
   - A buy's box: its first key 0.1 s after it was seen at the soonest (buyer.BOX_LEAST_S), taken as the fastest it may be; as
     before 285 and since, ~0.16 s typically.
287. **The price chart's hover box cleaned up, an open chart drawn anew every 5 minutes (2026-12-17 ~22:00 UTC, HOME-2-NA).** Owner: "It
   should be Fair: Fair number (in the white bold) Bid: Bid number (in the white bold) Cursor: Cursor Number In the gray not
   bold ... Date and Time ... gray", "at very top if there is Sale: just have Sale: Price * quantity, Seen Date and time, all
   gray no sold on first sight language or other descriptors"; "while i have a chart open it occasionally refreshes ... slow it
   down", "make it every 5min".
   - review/chart.js, so the Fair and Variants tabs' charts too; a quote's line has the sale's form. Gone from the box: the
     sale's kind, its sold-after, "quantity assumed", the copy's note, "off the scale", what sets the bid (the line over the
     chart still says it for now).
   - The 5 min is the open chart's only, its own bid's too. The tab's tables stay at every minute (owner, right after: "the tab
     itself should be fast. like realized sales, trades, no-orders"): their rows change around the chart, which stays where it
     is (buyers.html fill); before, each load drew it anew.
   - The Trades and Refused tables' "Fair" column is "Fair Floor" (owner, of the 1,000,000 there and the chart's 1,164,428:
     "lets have another name for it", then "Fair Floor. call it that"): the lower of the two medians (the credible low for
     some equipment), what a buy is judged on and its profit worked out from; the header's hover says so. The chart's Fair
     is the blend of the two, what the store lists at first. The holdings table's Fair is unchanged.
288. **The NX our stores list: the piece held in the most copies first (2026-12-18 ~04:30 UTC, HOME-1-NA).** Owner: "for nx
     when you list it in shop. instead of cheapest ... you should do most quantity. like if there is 4 of one and only 3 of 2
     and only 1 spot you list the 4 one of them first. then if all things tied you think of cheapest to most expensive".
     store.list_order, the NX tier: the copies held of the piece (store.plan's "held", summed over the bag's slots) the most
     first, then the cheapest by fair as before. Still one of each NX piece in a store at a time; star and bullet sets
     (kind "NX" in the plan) keep their place with the equipment. Only the choice of the slots; the store's shown order
     (store_order) and what is taken out of storage (storage_policy) are unchanged. PCs take it at their runner restart.
289. **Three more VPN exits never used (2026-12-18 ~05:45 UTC, HOME-1-NA).** Owner: "put those 4 vpn ip addresses into our
     list of never connect". From the server's vpn_exit_log, the exits of four accounts (chickennoodlesoup994 mini-1-7 and
     thgiewten61 mini-2-8, both blocked by Nexon; hin283854 mini-10-8, kim227890kimchi mini-2-9) used by two or more of
     them, or by two of them at once, or the exit both blocked ones left from: 184.144.208.228, 24.202.142.123 and
     76.65.184.97 (Quebec), with 174.95.3.110 (281). linux/vpn_netns.sh BLOCKED_EXITS, on every PC, as 281: a display
     already on one moves at its next start on this code.
290. **The fair blend smoothed between refreshes, k = 1 (2026-12-18 ~14:20 UTC, HOME-2-NA).** Owner: "I want us to implement
     k = 1 smoothing for fair price blend going forward. we don't need to backfill and refit the old fair blend. just make
     sure going forward it is going to be smoothed. build, implement and deploy". The owner's formulation: each refresh's
     fair = the last one x w + the formula's blend x (1 - w), the share moved 1 - w = n_new / (n_new + n_prev + k), n = the
     sales + the quotes / 20 read in that 15 minutes, n_prev the same of the 15 minutes before. fair_formula.smooth
     (SMOOTH_K 1): the server's refresh (research/lean/sales_fair.py) writes every item's fair (the Fair tab's table and
     line, the feed's "blend", what our stores list at) and every equipment copy's ("bl" over "bl0" in the buyer's table;
     equip_feed.price's blend) smoothed; a group's first run since starts at its blend, the lines drawn before stay. Nothing
     new read: the fair stays. Never under the lower of the two medians (fair_min): the blend never was, so what we buy on
     and every bid are as before (pricing.bid_on), and no store lists under it. The Variants tab's line is smoothed from
     fair_formula.SMOOTH_FROM_MS on (variants.smoothed). Backtest on every sale of a traded item 11-10 to 12-18, each against
     the fair of the 15-minute refresh before it: the next sale missed 9.83% -> 10.07% (the owner chose steadiness), the
     line's travel 33% -> 16% a day; ~/mm-review-7d/cfit/smooth*.py. tests/test_fair_smoothing.py. Items smoothed at the
     server's deploy; an equipment copy's list price on a PC at its runner's restart onto this code.
291. **The held items bought on the smoothed blend: 0.95 x for the ring and the gloves, 0.91 x for the scepter (2026-12-18
     ~15:00 UTC, HOME-2-NA).** Owner, after the replays of what each trigger would have bought: "implement that as our new
     buy trigger for the 3 held items. so its on the new smoothed fair blend and it is .95x for ring and glove and .91x for
     scepter". pricing.held_bid (HOLD_BID 0.95: the Ink-and-Wash Painting Name Tag Ring and the Work Gloves copy WATK 10,
     WDEF 6, CR 2, 0 slots; HOLD_BIDS: the Soft Chocolate Fondue Scepter 0.91) x the blend, the fair smoothed at k = 1
     (290): an item's the feed's "blend" (the Fair tab's fair), the gloves copy's equip_feed.price's "blend" (the
     refresh's bl / bl0 in it). Replaces 252's 0.99 x the lower median; everything else of 252 stands (no cap, minimum
     profit, chance, sales count or buy line; never listed, never sold; no limit but mesos and space). Replayed on Nov 15
     to Dec 18 (32.7 days), each copy at its first offer at or under the trigger x the k = 1 blend of the refresh before:
     ring 22 copies (133M, 4.1M a day), scepter 9 (202M, 6.2M), gloves 8 (249M, 7.6M): 17.9M a day. Where: the server's order check (_rule: pricing.units, equip_feed.decide_key) at its
     deploy; the buyer's own check (buyer.order_units, its page loop) on each trader at its runner's restart onto this
     code: until then a trader on older code still refuses over 0.99 x the lower median, which is under the new bid for
     the scepter. The green buy-level line still draws the usual rule for these 3 (252). tests/test_hold_list_buy.py.
292. **Store search: rooms kept out by "store_skip_rooms", channel 38 room 4 for now (2026-12-18 ~17:28 UTC, HOME-2-NA).**
     Owner, after closing Illusionists' game because "there was a crowd around my shop" in channel 38 room 4, and
     Counterfeits then headed for the same room: "ok stop choosing that room. go to another channel" / "that room has a
     crowd". The scrapers' free door spot there put it first in every search (roomy_places), players near or not.
     config.local.json "store_skip_rooms": [[channel, room], ...], read at every store search (no restart): left out of
     the rooms tried first, the usual order and the last spot (store.skip_places, open_somewhere, try_last_spot);
     tests/store_open_live.py reads it too, as it is read afresh at each opening. Set to [[38, 4]] on :8 Counterfeits,
     :9 Illusionists and :11 Brahma; remove the pair to allow the room again. Counterfeits' store went up in channel 13
     room 6 at once (11:31 CST). Same time, by hand (mode.py, owner: "illusionist is buyer and counterfeit is seller"):
     Illusionists buyer_only, Counterfeits shop sell only. 3724f73, tests/test_store_spot_claims.py.
293. **The buy chance's bar and the store cut's both 500k, from 400k (2026-12-18 ~17:55 UTC, HOME-2-NA).** Owner, after the
     backtest of the buy trigger on the smoothed blend against the fair floor, each at bars 400k to 5M (offers Nov 20 to
     Dec 11, 7 days to sell): "lets increase the buy discount chance parameter and sell 30min discount parameter from 400k
     to 500k. and we will stick with fair floor as buy trigger price. and fair blend smoothed as sell listing price".
     pricing.CHANCE_BAR 500_000 (the chance it sells N x fair / (N x fair + 500,000), every kind) and pricing.CUT_FAIR
     500_000 (each 30-minute cut 10% x 500k / (blend + 500k): 8.3% at 100,000, 5% at 500,000, 3.3% at 1M). The buy
     trigger stays on the fair floor (pricing.bid_on), the store's list price on the smoothed blend (290); 253's 400k
     replaced. Backtest (~/mm-review-7d/trig): on the floor, 400k -> 500k: 150.5 -> 141.5 buys a day, 25.0M -> 22.8M spent,
     profit on what sold 17.92M -> 17.73M, sold at a loss 258 -> 212 and unsold after 7 days 110 -> 82 units; net with
     half the unsold written off 16.38M -> 16.51M a day (best of every bar), all written off 14.84M -> 15.29M. The smoothed
     blend as the buy base overbought at every bar (400k: 50.8M a day spent for the same 17.92M, 436 units unsold). Where:
     the server's order check and refresh (the feed's chance, the buy level line) at its deploy; each trader's own check
     and store cuts at its runner's start onto this code (pulls main at each shift start). Review pages' text 500,000.

294. **A crowded store closed and set up in another room (2026-12-18, HOME-1-NA). REPLACED by 299 the same day.** Owner: "i want to add logic for store
     listing. if 3 people are in the store and they stay in the store and don't buy anything for 5min or longer (which
     functionally stops any other buyer from visiting the store), you close the store and go somewhere else to open a
     store." Our store full (3 visitors by the game server's member messages) for 5 min (store_policy.CROWDED_S) with no
     one coming, going or buying (a sale resends its list): the full relist (store_relist_full.txt: closed, the storage
     step, a new store), its channel and room kept out of the store searches for 30 min (store.CROWD_OUT_S), the last
     spot with it. Packets only: not known, nothing done. Asked again after 5 min if the store didn't close. Where: each
     trader's runner at its start onto this code. Test: tests/test_sell_only_restart.py.

295. **Stores in rooms 7-12 too, at the door only (2026-12-18, HOME-1-NA).** Owner: "i want to add the logic that you are
     allowed to set up shops in rooms 7 to 12 as well. as long as in 7 to 12, you only choose the two spots immediately
     left or right of portal on that level and nothing else. and again you choose the busiest rooms. similar to the
     rooms 1 to 6". store.DOOR_ROOMS 1-12 (was 1-6): a room with a free door spot (room_space.door_spot, within
     DOOR_NEAR of the door on the arrival floor), almost full, counted in the last hour, the best channel first, tried
     first and there only a door spot taken. store.DOOR_ONLY_ROOMS 7-12: no longer in the 2-4 free spot picks (any spot).
     Room 12 added to ARRIVAL_SIGN_Y (the spot model knows it): the scrapers count it once they run this code. Where:
     each trader's runner at its start onto this code. Test: tests/test_room_spots.py.
296. **The held items: the scepter at 0.95 x the smoothed blend, the ring at 0.90 x (2026-12-18 ~17:50 UTC, HOME-2-NA).**
     Owner: "ok lets make it so fondue scepter is 0.95x and inkwash is 0.9x smoothed fair for buy trigger". pricing.HOLD_BID
     0.95 (the Soft Chocolate Fondue Scepter and the Work Gloves copy WATK 10, WDEF 6, CR 2, 0 slots, unchanged), HOLD_BIDS
     {1112223: 0.90} (the Ink-and-Wash Painting Name Tag Ring). Replaces 291's 0.91 for the scepter and 0.95 for the ring;
     everything else of 291 and 252 stands. Where: the server's order check at its deploy; each trader's own check
     (buyer.order_units) at its runner's start onto this code. tests/test_hold_list_buy.py.

297. **Portal spots only, every room (2026-12-18, HOME-1-NA).** Owner, after 295: "well the thing is all shop list
     selection should only choose portal spots. in all rooms. so make sure that is the case". store.DOOR_ONLY_ROOMS 1-12:
     the store search's rooms are only those with a free door spot (door_places: almost full, counted in the last hour,
     the best channel first), and in any room only a door spot is taken (look_for_space door_only); no 2-4 free spot
     rooms; the last spot gone back to only when it was a door spot (try_last_spot, a full relist's too); "where we
     stand" no longer tried. No room with a free door spot: no store at that search, tried again at the next (8 rooms
     qualified at 17:52 UTC). Where: each trader's runner at its start onto this code. Tests: tests/test_room_spots.py,
     tests/test_relist.py.

298. **The held Work Gloves copy at 0.97 x the smoothed blend (2026-12-18, HOME-1-NA).** Owner: "actually update the held
     item buy discount factor to .97 for work gloves 10 atk 2crit, so its .97 for them. .95 for scepter". pricing.HOLD_BIDS
     {1112223: 0.90, 1082000: 0.97} (the ring unchanged; the Work Gloves copy WATK 10, WDEF 6, CR 2, 0 slots, the only
     Work Gloves held), HOLD_BID 0.95 the scepter. Replaces 296's 0.95 for the gloves. Where: the server's order check at
     its deploy; each trader's own check at its runner's start onto this code. tests/test_hold_list_buy.py.
299. **Every new store in another room than the one before (2026-12-18, HOME-2-NA).** Owner, asked how 294's crowd rule
     works: "No let's edit this logic first. What I want actually is to remove it and just have every time a shop closes
     you go to another room to set up new shop. That should be clean simple logic". The channel and room our last store
     stood in (store.last_room: logs/store_location.json, written at each opening) is kept out of every store search
     (open_somewhere, with config store_skip_rooms), whatever closed the store: a timed or hand relist, a buy trip, sold
     out, storage, a restart. Gone with it: 294's crowd rule (store_policy.crowded, packet_shop.store_crowded_since,
     store.CROWD_OUT), the relists' same spot (the quick relist's reopen on the spot, 2026-11-29; the full relist's spot
     tried first, keep_last_spot / try_last_spot, 2026-12-11) and the last spot gone back to by other runners. The quick
     relist (store_reprice.txt) now closes the store and the runner's set-up branch opens the new one, as the full one
     does. Left as it was: a store window found up but never opened (a fill cut short) is still closed and opened again
     on its spot (store.reopen_here), since it never stood open. Where: each trader's runner at its start onto this code.
     Tests: tests/test_relist.py, tests/test_store_spot_claims.py.
300. **The held scepter at 0.97 x the smoothed blend too (2026-12-18, HOME-2-NA).** Owner: "Ok so I want to adjust it so
     that the buy trigger limit for chocolate scepter and 10atk 2 crit work gloves are .97x fair blend smoothed. So it is
     increased. Keep ink name with .9x. push and merge and make this active". pricing.HOLD_BID 0.95 -> 0.97 (the Soft
     Chocolate Fondue Scepter, 1702048); HOLD_BIDS unchanged: the ring 1112223 at 0.90, the Work Gloves copy 1082000 at
     0.97 (298). Replaces 296's 0.95 for the scepter. Where: the server's order check at its deploy (push_server.py and
     setup_refresh_server.py); each trader's own check at its runner's start onto this code (restarted the same hour).
     tests/test_hold_list_buy.py.

301. **The Buyers tab's chart: the exact copy bought (2026-12-19, HOME-1-NA).** Owner, of order 6437 (a Brown Guiltian INT 5
     bought at 29,000, its card charting every Brown Guiltian at 11,908): "make sure the graph showing on buyer tab is
     always the right one for that exact buy". buyers.chart takes an order's own low key (the copy the server judged it
     on) first, then the stats last read under its serial; a Realized row the same by its order. The card no longer says
     "This copy's stats weren't read" when the key is there. tests/test_buyers_tab.py.
302. **Equipment copies bought from 1 identical sale, at 1/3 or 2/3 of the bid (2026-12-19, HOME-2-NA).** Owner, after
     the 7-day what-if of the gap review (28 more lines, ~22 copies, ~1.9M spent, ~+10M at worth; the same n/5 for items
     added 4 lines and was not taken): "Ok so let just implement the 1/3 2/3 discount but allowed buy trigger going forward
     for equipments variants", then "Approved. And also for bid line and fair line we should show them both for equipment
     variants now that we are trading them if they even have 1 sale identical. So please do that as well. Functionally any
     display on website graphs or lines should fully represent and accurately represent the live process right now". An
     equipment copy with 1 or 2 identical sales by other sellers is bought at 1/3 or 2/3 of today's whole bid (pricing.KINDS
     Equipment "least" 1, pricing.sales_share; equip_feed.BUY_MIN 1, bid_now's "share" and "bid_full"); from 3 the whole bid
     as before (IDENT_MIN 3, still the count the refresh moves a copy's sale into its item's Fair tab line by). Every other
     filter as it was: the cap, the minimum profit, the chance, a new item's cut, the 60-minute buy line after the share;
     0 sales never; items keep 5 sales. The refusal says "over 2/3 of the bid with 2 identical sales: X (the whole bid Y
     from 3)". A copy the share refuses still goes to the NPC check as before (buyer.py). The pages: the green line
     (buy_level.copy_level: why "cap 1/3", "profit 2/3" and so on, the buy line after it) from buy_level.SHARE_FROM
     (2026-12-19 05:25 CST, its deploy), never before it (no backfill: a line drawn from an earlier first sale shows no level under 3
     sales there, as was live, and its fair from the first sale); level_store.worth from 1 sale, and once (meta "thin",
     at most 5 minutes an update) the lines of the copies of 1 or 2 sales that had none. The Variants list's We'd pay marks
     1/3 or 2/3; chart.js words them; the Variants, Fair and (retired) Equipment tabs' texts. Where: the server's order
     check and pages at its deploy (push_server.py and setup_refresh_server.py); each scraper's own check at its runner's
     next start onto this code (traders buy orders as sent: nothing). Tests: tests/test_buy_level.py, equip_feed.py,
     buy_level.py and pricing.py self-checks (their stale chance checks of before 293's 500,000 bar fixed with it).
303. **The held scepter at 0.90 x the smoothed blend; the bid line goes by the hold rule (2026-12-19, HOME-2-NA).** Owner,
     shown the three factors (scepter 0.97, Work Gloves copy 0.97, ring 0.90; decision 300): "Let's set soft chocolate
     scepter at .9 as well and we'll keep work gloves at .97". pricing.HOLD_BID 0.97 -> 0.90 (the Soft Chocolate Fondue
     Scepter, 1702048); HOLD_BIDS unchanged: the ring 1112223 at 0.90, the Work Gloves copy 1082000 at 0.97. Replaces 300's
     0.97 for the scepter. With it, the green "We'd pay" line and the We'd pay now box of the three (buy_level.held_level:
     item_level and copy_level) go by the hold rule they are bought by, its share of the blend, no cap, profit, chance or
     buy line; until then they showed the usual rule (the scepter 16.5M where 24.5M was bought; CLAUDE.md: the line goes
     with the buy rules). From the deploy on, the points drawn so far staying; the saved line's points on the replay's
     blend, which isn't smoothed (OWNER_DECISIONS 290), the now box on the feed's smoothed one. Where: the server's order check and pages at
     its deploy (push_server.py and setup_refresh_server.py); a scraper or trader on older code is held to it by the server's
     check, which comes first (a lower share: no restart). tests/test_hold_list_buy.py, buy_level.py self-check.

304. **The buyer/seller accounts work 7 h shifts, one alone and buying only the hour before each login; no hour of only
     selling (2026-12-20, HOME-2-NA).** Owner, of a 48 h diagram of HOME-1's "Option A" (2026-12-19: "there is 2 hour block
     where only on trader is live and they are on buy only", then "I want shorter like 7 hour split into two", "I like A
     better"): "I also want to remove that when a new trader signs in, the existing one turns seller only. so build it with
     specs of 1hour alone per account per shift"; asked whether the swaps stay: "if the accounts need to shift who is buyer
     and who is seller buyer they can still do so based on mesos and inventory and listing spot right" (yes); "ok build it
     and implement it".
     - central_server.TRADE_SHIFT_H 7 (was 2 x TRADE_STEP_H, 8): a login every 4 h as before (Illusionists 8 PM and 8 AM,
       Brahma midnight and noon, Counterfeits 4 AM and 4 PM Regina), each in 7 h, out 5: Illusionists to 3 AM and 3 PM,
       Brahma to 7 AM and 7 PM, Counterfeits to 11 AM and 11 PM. 14 h a day each (16 before); 6 h a day with one account
       in, 18 with two.
     - The lone hour (trade_shift "alone", hour 3 to 4 of a shift): the one in is the buyer whoever was, no store, every
       order its own (_stays_buyer). A lone account at another time (the other's runner down, a login not come off) as
       before: the buyer 10 minutes (BUYER_HOLD_S), then buyer and seller.
     - TURN_SELL_S 0 (3600 since 229): at a login the new one is the buyer, the one staying a seller that takes the orders
       the buyer can't and the 250k rooms at once; the swaps (a full tab, mesos, the store's stock) go on from the login.
     - The PCs tab: the heading's next logout and next login apart, 7 h on, 5 h off; a row in its lone hour says "alone,
       buying only"; each account's hours of every day.
     - The server alone: the PCs' timers ask it which displays run, the runners their role; no runner needs new code.

305. **The held ring and scepter at 0.95 x the smoothed blend (2026-12-21, HOME-1-NA).** Owner, after the last 3 days'
     offers of the 3 held items against our fair (0.90 would have bought 2 offers, 0.925 5, 0.95 about 26, most of them
     scepters at 5-8% under fair on 12-19): "ok I want to adjust buy factor for scepter and ink name to be .95x instead of
     .9x now. push and deploy everything when done".
     - pricing.HOLD_BID 0.95 (the scepter), HOLD_BIDS[1112223] 0.95 (the ring); the Work Gloves copy stays 0.97.
     - The bid line (buy_level.held_level) takes it from the next refresh on; the past not redrawn.

306. **All 3 held items at 0.97 x the smoothed blend (2026-12-21, HOME-1-NA).** Owner, minutes after 305: "ok actually lets
     make it .97x for all 3 held items for now. push and deploy". pricing.HOLD_BID 0.97 (the scepter), HOLD_BIDS[1112223]
     0.97 (the ring); the Work Gloves copy was 0.97 already. The bid line from the next refresh on; the past not redrawn.

307. **The green "We'd pay" line is the formula's for every item, the 3 held ones too; their 0.97 rule in words beside it
     (2026-12-21, HOME-2-NA).** Owner, asked why the held Work Gloves copy's line wasn't smoothed (the line was 0.97 x the
     replay's blend, which isn't smoothed, decision 303's note): "my standing rule is all visualization should fully and
     accurately reflect live processes ... lets just keep the buy trigger line to be the generalized logic we have for all
     items. which is the formula. so even the held items list will show that line", then, shown the choice, "The formula,
     as any item" (not 0.97 x the smoothed blend) and "No, formula only" (the NPC trigger stays off the line), then "so
     redraw the lines for the 3 held items. and republish the website". Replaces 303's line part: buy_level.item_level
     and copy_level never go by held_level; the line, We'd pay now and the lists' column show the formula's bid as if the
     item weren't held. What we really pay for a held item (pricing.held_bid, unchanged: 306's 0.97 x the smoothed blend)
     comes in /api/buy-level's "held" (central_server.held_now) and the pages say it beside the line ("held item: we
     really pay ..."). The 3 lines redrawn once, by the owner's word: level_store.held, from their first "held" point
     (2026-12-19 12:09 UTC) on by the formula, the points before staying (meta "held"); every other line as drawn. The
     buy itself is unchanged. tests/test_buy_level.py, tests/test_hold_list_buy.py, buy_level.py self-check.

308. **The chance's bar and the 30-minute cut's both 250,000; an equipment copy of 1 or 2 identical sales at 1/2 or 3/4 of
     the bid; the buy line 10% under the lowest other offer (2026-12-21, HOME-2-NA).** Owner: "1. lets set the 30min
     discount factor parameter and the chance discount pamareter to 250k. it is currently 500k 2. lets set the discount
     for 1 identical sales and 2 identical sales to 1/2 and 3/4 vs the 1/3 and 2/3 that it currently is 3. lets reduce the
     60min low and 24h low for items and equipments need to clear from 12.5% to 10%". pricing.CHANCE_BAR and CUT_FAIR
     500,000 -> 250,000 (293's 500k; the chance N x fair / (N x fair + 250k), the store's cut 10% x 250k / (blend + 250k)
     every 30 minutes); pricing.FEW_SHARES {"Equipment": {1: 0.5, 2: 0.75}} in place of 302's n / 3 (a level's why "cap
     1/2", "cap 3/4": the share); pricing.BUY_LINE 0.875 -> 0.90 (176's 12.5%), every kind, on the lowest other offer of
     the last 60 minutes: the one 12.5% rule there was (equipment's 24 h window is its credible low for the list price,
     with no such %). The green line from the next refresh on, no backfill. Where: the server's order check and refresh at
     the deploy (push_server.py, setup_refresh_server.py); a scraper or trader judges by its own copy until its next start.
     The crash night's replay (tests/test_low_offers.py): at 10% the line alone lets the five 17.0M Steely orders and the
     15.0M through too. tests/test_pricing.py, test_low_offers.py, test_low_line.py, test_buy_level.py; self-checks.

309. **The ring and the scepter bought at 0.95 x the smoothed blend, the Work Gloves copy kept at 0.97 (2026-12-22,
     HOME-2-NA).** Owner: "Update the server so the held item list ink name and choco scepter we buy at 0.95 instead of
     .97 and keep work glove at .97". pricing.HOLD_BID 0.97 -> 0.95 (the Soft Chocolate Fondue Scepter, and any held item
     not in HOLD_BIDS); pricing.HOLD_BIDS: the Ink-and-Wash Painting Name Tag Ring 1112223 0.97 -> 0.95, the Work Gloves
     copy 1082000 stays 0.97 (298). The green line stays the formula's for all three (307); the held bid shown beside it
     (central_server.held_now) is the new one. Where: the server's order check at the deploy (push_server.py,
     setup_refresh_server.py); a trader judges by its own copy until its next start (an order it places at 0.95-0.97 x the
     blend meanwhile is refused by the server). tests/test_hold_list_buy.py, pricing self-check.

310. **VPN exits allowed in Canada and the US again (2026-12-22, Mini-9-NA).** Owner: "right now its Canada only but I
     want it to be all Canada or USA VPNs are allowed. please update that." linux/vpn_netns.sh VPN_COUNTRIES "CA" ->
     "CA US" (Canada only since 2026-12-02, 11-29 before that). Every connect, `check` and `allowed` (so linux/sandbox.sh's
     start) now takes either; FAST_PLACES' order is unchanged (its US places come first), a display's own last cities
     still come before them, and a display's own `countries N` list still overrides. Nothing is reconnected by this: a
     tunnel already up in Canada stays. BLOCKED_EXITS unchanged. A PC takes it at its next pull of ~/MapleMarket (sudo
     runs that copy). tests/test_vpn_countries.py, tests/test_vpn_blocked.py.

311. **A Whispers tab: what other players whisper to our buyer/sellers (2026-12-22, HOME-2-NA).** Owner: "can you see if from
     the packet data we have we can save other people's whispers to us", then "ok lets make a whispers tab and shows all 3
     accounts and the whispers they get in chronological order that I can scroll from"; on locking the tab with a link of its
     own: "no lock or private just make it all public". The game server's whisper message (packet_numbers "whisper", S 0x1b6
     on the 2026-12-09 numbers) is kept by packet_proxy, read by whispers.py and sent by buyer_report.py every 2 minutes;
     kept for good in the server's ops database; the page is review/whispers.html: every account in one list by time, the
     newest at the bottom, older ones as it is scrolled up, one account or a word picked above it. The text is the one the
     sender typed (the game shows bad words as ***); their account number is kept nowhere. Read only: nothing answers. Not
     read: friends', party and guild chat (S 0x1b4), scrapers' whispers. A trader sends them from its next start on.
     After a game update the number has to be placed like any other. tests/test_whispers.py.

312. **A display whose account Nexon blocked leaves the turns by itself, for a Blocked list at the foot of the PCs tab
     (2026-12-22, HOME-2-NA).** Owner: "lets also make sure all the current scrapers running on PC tab is correctly set up in
     terms of their turn. the 16hours set"; "see if you can automate if a display is blocked that it automatically updates the
     server and removes it"; then "instead of clearing it, can you just shove it to the bottom of the PC tab under a blocked
     list and log which PC it was with, the date it was blocked and when it was first initialized in terms of running". Found
     that evening: four displays shown as resting were blocked (mini-3.1, mini-9, mini-10.3 on 12-21 20:03, home-1-D on 12-22
     05:27), still had their turns, and at 20:00 took the VPN sign-in of the one still working beside them, which then sat out
     04:00 to noon (mini-9.1); and mini-1 and mini-2 would not have started, their sign-ins in displays taken off the turns
     that day. Now central_server.blocked_displays (ops.db), told by the runner's last log line and by the PC's turn timer
     (linux/shift_follow.sh sends which of its displays hold logs/account_blocked.json): such a display always rests, so its
     sign-in goes to the one whose turn it is. No deploy needed for a new block. The list: PC, display, account, first run (its
     first shop read), blocked, ran for; 22 blocks since 11-30 to start with. Buyer/sellers are not taken out by themselves.
     SPARE_DISPLAYS: mini-1's two defunct, unblocked displays rest too. tests/test_blocked_displays.py.

313. **The Whispers tab has shop chat too, marked [shop] (2026-12-22, HOME-1-NA).** Owner: "can you see in the whispers tab. if we
     are also tracking all the messages sent to us while we are in a shop? and include those as well. and if we include them
     just bracket shop so we know its shop communication". Not until now: only the whisper message was read. Everything said in
     a shop a buyer/seller is in, its own store or one it visits, comes in the shop's members message (packet_numbers
     "mini_room_member", action 2), which the recorder kept already: whispers.parse_shop, sent and stored with the whispers
     (column shop), what our own character says left out. The first run reads the last 7 days again for it. The server first,
     then the buyer PCs: an older server would keep such a line unmarked. tests/test_whispers.py.

314. **The store's slots: the NX first (2026-12-23, HOME-2-NA).** Owner: "I want to add logic where the priority of what gets
     listed is nx now first. Then eq and stars then scrolls and etc". store.list_order, every trader's store: the NX (one
     of each piece, the ones held in the most copies first, then the cheapest: 288), then equipment, star and bullet sets,
     then the Use tab's (sacks, scrolls, the rest), then Etc and Set-up; within each the cheapest by fair first. The NX were
     last from 2026-12-09 (142, 189). Storage follows it (storage_policy.nx_slots, to_take): each NX piece our store would
     list takes a slot, in the bag or in the standing store, and only what fills the rest comes out of storage, so a store
     18 NX fill makes no trip for equipment. Storing is unchanged (a seller about to list still keeps 18 pieces of
     equipment: the NX sell and the next store needs them). The order a store shows its list in (store_order: equipment, NX,
     sacks, scrolls, Etc) is unchanged. Illusionists' one-off of 2026-12-08 ("nx_first_while_deco") is gone from the code:
     no display had it set any more. Traders take it at their runner's next start. tests/test_store_plan.py,
     tests/test_storage.py.

315. **The Fair price and Variants tabs list what was only ever offered too (2026-12-23, HOME-2-NA).** Owner: "I want to add all
     items with at least 1 offer and variant to be included on the tabs". Until now both listed what had a sale (1,908 items,
     28,541 variants that morning; about half the variants this PC saw offered had none). The refresh kept the offers of the rest in its
     state already (its quote table: the unsold listings of each shop's first read, the last 300 a group); never_sold.py
     reads them from there when the server makes the lists. Such a row has its offers, quote median and cheapest offer now;
     its chart is its offers. Its fair (owner, minutes later: "Make sure you have fair for these items. Which would just be
     based on offer median") is the formula's without a sale: the offer median over the kind's premium (1.04 scrolls, 1.06
     Etc, Use and stars, 1.09 equipment, 1.10 NX), not smoothed; an equipment item's on the Fair tab its most offered copy's.
     No bid: that still takes a sale; and a never-sold copy we hold is still listed at its nearest sold variant's fair
     (equip_feed.price_held), which its chart says beside it. They are in the pages alone: the feed and
     equip_feed.json, which the buyers and stores price by, hold the sold ones as before. On the Variants tab they come after
     the sold ones. Hidden on both tabs until the box “Only items with a sale” / “Only variants with a sale” is unticked
     (owner, the same day: "by default just have them hidden in item and variant tab and only bring them if I unclick a
     radiobox"); the line over the table says how many are hidden. The Variants list starts with the most mesos sold in
     7 days (owner, the same day; it was the newest sale). Not listed: an offer whose stats weren't read, one put in a
     shop after its first read. The ▾ filter of a long text column draws its first 300 values, the rest by its search. Every
     chart's fair line starts at the chart's left end with the fair standing then (a line with no point inside was missing).
     tests/test_never_sold.py.

316. **GFA 60% on the hold list, 4 items now (2026-12-23, HOME-1-NA).** Owner, after its comparison with the 3 held: "Ok add it to our
     kept list. And add GFA 60% in that list. And make it at .95x and put it in storage whenever you get it like work gloves. And
     update buyer tab so it shows all 4 ar kept and held. And the inventory we have that is currently set to resell also just keep
     it held". Gloves Attack Scroll: Intermediate (2040801) in trade_items.HOLD_IDS and central_server.HOLD_IDS, "GFA" on the Buyers
     tab, pricing.HOLD_BIDS 0.95 x the smoothed blend: never listed, stored at the next storage trip and never taken out, a whole
     stack bought when one is a buy, whatever we hold of it already too. No limit on how many, as for the other three (told the
     owner: ~10 offers a day at 0.95 x or less, up to ~24M a day). The 0.80 cap, buy line and chance no longer apply to it.
     Where: the server's order check and the Buyers tab at the deploy; a scraper's orders, a trader's own check, store and storage
     at its next start onto this code (until then a trader still lists the ones it has). tests/test_hold_list_buy.py,
     test_buyers_tab.py, test_storage.py, test_list_rule.py, pricing self-check.

317. **The store's slots: the NX last again (2026-12-23 22:52 CST, HOME-2-NA).** Owner: "Ok let's update the sell logic again, let's
     do equip and stars then scrolls and etc and then nx". 314 (that morning, the NX first) is taken back: store.list_order,
     every trader's store: equipment, star and bullet sets, then the Use tab's (sacks, scrolls, the rest), then Etc and
     Set-up, then the NX (the ones held in the most copies first: 288); within each the cheapest by fair first. Storage as
     before 314 too: up to 18 pieces of equipment and star sets taken out whatever NX are held, then the Use tab's, then Etc,
     then NX, a kind while it and those before it are short of 18. The order shown in the store is as it was. Runs on each
     trader from its next start. tests/test_store_plan.py, tests/test_storage.py.

318. **Our own stores' sales and offers count twice (2026-12-24, HOME-2-NA).** Owner: "when sales and quotes data are used in
     sales median and quotes median calculations to have our offer and sales points be worth 2x the weight. so functionally
     make them 2x the quantity for the easiest way of implementation", then, told that doubling the offers lets our own price
     cuts pull a slow item's fair down and offered a backtest first: "do it now". Every item. A sale by one of our stores is
     two sales at its price, one right after the other, an offer of one (each opening of our store, as before: 251) two
     offers: in both medians, in Ns and Nq (so the sales' share, the half-lives and the chance too) and in the smoothing's n.
     Not doubled: the 3 identical sales a whole equipment bid takes, the sales counted on the pages, the credible low, the
     buy line's lowest offer. What we buy is still no sale. fair_formula.OUR_COUNT (2), from OUR_FROM_MS on: the lines drawn
     before it stay. The points kept already count twice too: the first refresh after it finds which are ours
     (sales_fair.ours_twice) and takes them as that run's news, so the smoothed fair moves then. Traders price their own
     equipment by it from their next start; the rest is the server's. tests/test_own_points_twice.py, test_buy_level.py.

319. **Our own stores' sales and offers count once again (2026-12-24, HOME-2-NA).** Owner, the same morning: "let's revert the
     last change we made in terms of our sales and quotes being worth 2x". 318 is taken back whole: ours count as any shop's
     (251). It was live from 07:27 CST to this deploy; the lines drawn in between stay. The first refresh after it takes the
     second copies out of the kept N's and medians (sales_fair.ours_once), a saved buy level line when it is next read
     (buy_level.Group). No trader ran on 318. Before it the owner had a cap on the offers' weight in the blend backtested:
     worse at every size (903,457 sales 11-10 to 12-18: 9.79% without, 9.91% at half, 10.46% on sales alone).

320. **From a login on, the one staying only sells while it has a full shop to list (2026-12-24, HOME-2-NA).** Owner:
     "I want to bring seller only logic back. and this time I want to make it dynamic. before it was when a new trader logs
     in, the other accounts was seller only for 1H. what I want is the other accounts is seller only, only if they have 18+
     items to list or more. so a full shop. so effectively they will re-assess if they should stay seller only when they are
     assessing a relist. if they don't they they turn into seller buyer. so it could be short or long". 304 had taken the hour
     of 229 out; its code (TURN_SELL_S) is gone.
     - From the new account's login: the one that was in, with as many items to list as its store has slots (18), takes no order at
       all, a room worth 250k+ neither ("seller only means it doesn't go for orders 250k+ correct?": yes).
     - The look (central_server._assess): each time its store has been set up, a relist's too, by its own count of what it would
       list (the beat's "stock": the store's rows and what it holds beside them, after storage's take-outs). 18+: seller only
       until the next one; fewer: seller and buyer, and so until the next login (owner, before the deploy was an hour old: "only
       ... applicable on the existing account on login from the new account ... its not in every single shop list you just decide to
       be seller only"). What sells or is bought in between changes nothing. As the other logs in, before its first store: by its
       count of then. The one that came in is never seller only, nor one a swap made the buyer since the login.
     - The swaps: the buyer full (29 in a tab) still hands over to it; the short-stock swap waits for the relist that finds it
       short. An order the buyer can't afford waits for one that can: a seller only one doesn't take it.
     - Alone, or the buyer: never. The Buyers tab says "seller only (full shop, ...)". The server alone: no change in the
       runners. tests/test_traders.py.

321. **No seller only again (2026-12-24, HOME-2-NA).** Owner, minutes after its deploy: "lets just stop one second ... lets revert
     this seller only each relist". 320 is taken back whole: as 304 has it, from a login on the one staying is a seller that
     takes the orders the buyer can't and races for the 250k+ rooms. It was live 08:22 to this deploy. The two columns it
     added to the server's traders table (full_shop, assess_at) stay there, read by nothing.

322. **A seller leaves its store for a room worth 500k or more, not 250k (2026-12-24, HOME-2-NA).** Owner: "lets just simply
     increase the 250k to 500k which is the trigger for the seller buyer account to close shop and go for the order".
     central_server.HOT_PROFIT: a room's open orders together (or one alone) expected to make it: every account that can take
     it goes at once. Under it the buyer goes alone, the seller only for what the buyer can't take, as before. The chance
     and the cut (pricing.CHANCE_BAR, CUT_FAIR) stay at 250k. The server alone. tests/test_traders.py.

323. **The ring, the scepter and GFA 60% bought at 0.925 x the smoothed blend (2026-12-24, HOME-2-NA).** Owner: "Ok let's reduce
     the buy factor from .95 to .925 for GFA, ink and scepter. Push and deploy". pricing.HOLD_BID and HOLD_BIDS: the Ink-and-Wash
     ring 1112223, the Soft Chocolate Fondue Scepter 1702048 and GFA 60% 2040801, 0.95 until now (309, 316). The Work Gloves
     copy 1082000 stays 0.97 (298). The green line stays the formula's (307), the held bid beside it follows. Where: the
     server's order check and pages at the deploy; a scraper's orders and a trader's own check in the shop at its next
     start onto this code. tests/test_hold_list_buy.py, pricing self-check.

324. **What we got at a fair of 5M or more is sold only with the owner's OK, under Held, Others; Stock a row for each different
     copy (2026-12-24, HOME-2-NA).** Owner: "all items that are 5mil fair or higher require my explicit approval to sell. So just
     group them in held list and under others"; "once they enter others they stay there. The only check is if at time of got item
     it was 5m+"; "we have two black napolean cap but in stock it groups them together even though I think they are a separate
     variant. So please correctly have them labeled in stock".
     - The check (sell_ok.waits, trade_items.SELL_OK_FAIR): once, on the buy's own record: the higher of the page's fair then
       (the smoothed blend, kept with every order from now on: its lows "blend", the buy log's "blend") and the careful fair the
       buy was judged on (all there is for a buy from before). What it's worth later changes nothing. Equipment by the copy's
       serial; anything else by the item, got since 2026-12-24 00:00 CST (its units can't be told apart: all of them wait).
     - Held as the hold list's (store.on_hold): never listed, stored at the next storage trip, never taken out (Deco items stay
       in the bag). Bought by the usual rule, as before.
     - The OK: tools/ok_to_sell.py DISPLAY --ok SERIAL|ITEM --why "the owner's words", only on the owner's word for that very thing;
       an item's OK is for the units held then. Listed from the next store set-up. In the Buyers tab's Stock within seconds
       (owner, the same afternoon: "I want to make sure when I remove an item from held to stock it shows on the buyer tab as
       well"): the account's report carries the OKs ("sell_ok"), sent at once by the tool and every 2 minutes.
     - The Buyers tab: Stock's equipment a row for each different copy, its stats and slots left under the name (its buy order's
       copy key; buyers.by_copy); Held has "Others" under the list's four, counted on the account's card and in "held" worth.
     Where: the page at the server's deploy; a trader's store and storage at its next start onto this code.
     tests/test_store_plan.py, test_buyers_tab.py, test_hold_list_buy.py.

325. **The ring, the scepter and GFA 60% bought at 0.90 x the smoothed blend (2026-12-24, HOME-2-NA).** Owner, some hours after 323:
     "also reduce bid from gfa ink name and choco scepter from .925 to .9". pricing.HOLD_BID and HOLD_BIDS; the Work Gloves copy
     1082000 stays 0.97 (298). Where and how as 323. tests/test_hold_list_buy.py, pricing self-check.

326. **The store lists the dearest first, storage keeps the cheapest (2026-12-24, HOME-2-NA).** Owner: "I want to edit the logic now
     instead we should list most expensive first rather than cheapest. This applies to all items catogories. Still in the
     category order. And nx you list duplicates first. Implement". The cheapest had gone first since 2026-12-09.
     - store.list_order (who gets the 18 slots): the kinds in the order of 317 (equipment, star and bullet sets; the Use tab's,
       the sacks before the scrolls; Etc and Set-up; NX), in each the highest unit fair first. The NX: the piece held in the
       most copies first (288, one of each a store as before), then the dearest.
     - Storage the same way round (storage_policy): a tab is stored down the cheapest first (still the stackables before
       equipment and stars), taken out and swapped the dearest first.
     - New, before our store is set up: when something of the next 18 lies in storage though 18 are held, a trip to swap it for the
       cheapest held (best_stored): the dearest had all been stored until now.
     - The order the store shows its list in was the dearest first already (store_order). Held things (the hold list, 324's
       Others) stay out of it all. Each trader takes it at its next start. tests/test_store_plan.py, tests/test_storage.py.

327. **Two trader schedules, switched with one command (2026-12-24, HOME-2-NA).** Owner: "I want you to have two options for me in
     terms of trader schedule. I want two sets of times one is what we have now with 1 hour one trader option and second is old
     set of full over lap 2 trader at any one point in time. So we can easily switch between them".
     - "solo": as 304, 7 h in, 5 h out, one alone and only buying the hour before each login. In force until the owner switches.
     - "overlap": as 248, 8 h in, 4 h out, two in at any time (Illusionists 8 PM to 4 AM and 8 AM to 4 PM Regina, Brahma midnight to
       8 AM and noon to 8 PM, Counterfeits 4 AM to noon and 4 PM to midnight). Without 229's hour of only selling: 304 took that
       out by itself, and 320's came and went (321).
     - tools/trader_schedule.py solo | overlap (nothing: which is on), only on the owner's word: POST /api/shift/trade, kept on the
       server (central_server.TRADE_SCHEDULE_FILE), at once, no deploy, no restart. The logins are the same in both. The PCs
       tab's heading names the schedule. No button there: the page is open to anyone. tests/test_traders.py, test_pcs_view.py.

328. **Giveaways out of the fair's sales median, for the list price only (2026-12-24, HOME-2-NA).** Owner, of a Black Napoleon sold at
     1,439,999 while other shops asked 2.3M to 2.7M (two sales of 418,888 and 650,000 that morning, both sold before a scraper
     read their shops, had pulled its fair from 2.47M): "I feel like sales that are under our bid line maybe shouldn't count as
     sales in sales median"; after the backtests: "Let's do that. Push and merge and deploy. We use the 80% and chance line and
     anything below that we don't include in sales median". It takes back his "leave it as is" of 2026-12-16.
     - pricing.cheap_line: 0.80 (CHEAP_SALE) x the lower of the two medians x the chance it sells, every sale in, as it stood at the
       refresh before the sale. No minimum profit and no hour's low offer in it, so not always the green line. A sale at or under
       it is marked for good (sales_fair.add_sale), left out of the sales median and N of the blend: the fair shown, what our
       stores list at. Every kind; held items by the same line ("I don't want held items treated any differently").
     - What we buy by keeps every sale: the lower median, the chance, the bid, the green line. Only the held items' bids (0.90 and
       0.97 x the fair) follow the fair.
     - Backtest, 2026-11-10 to 12-23, 934,501 sales: next-sale miss 7.20% as before, equipment 14.13 -> 14.03; a unit of equipment
       listed after such a sale brings 4.2% more; on the higher bid it would have lost (233 more buys, -7.5M and 17M unsold), so
       the bid is left. Longer half-lives all missed more. ~/mm-review-7d/belowbid2, halflife, simpleline.
     - Once, at the first refresh: the sales kept marked by the group's own numbers before each (mark_cheap), the fairs that moves
       started at their blend. The green and blue lines go on from there (no backfill).
     Where: the server's refresh and pages at the deploy, equipment's list price in each trader at its next start (until then at
     its old blend; the bids are the same either way). tests/test_cheap_sales.py.
329. **Backtests are scored by rolling cross-validation (2026-12-25, HOME-2-NA).** Owner: "split data into 10 sections score on
     earlier one and test on second and fit on earlier two then test on third etc until you fit on earlier 9 and test on last
     tenth and add that for what default backtest time series logic is". research/bt/rolling_cv.py, the rule in CLAUDE.md.
     - First used on outlier cutoffs in the fair, 304 settings, 938,807 sales from 2026-11-09 23:00 to 12-25 02:32 (miss of the
       next sale by mesos paid, the nine tests together): no filter 9.671%, live (328, 80% x chance) 9.613; low sales out by a
       share x chance 9.607 (picks 60% six times of nine; 60% fixed 9.600), by a fixed width 9.660 (a fifth of the fair); high
       sales or offers out 9.688, worse than none; low and high together 9.621. By mesos at the usual price: 10.753, 10.780,
       10.735, 10.759, 10.730, 10.718. A two-sided band: worse at every width. Nothing changed in the fair.
     tests/test_rolling_cv.py.
330. **THE fair leaves out the sales under the sales median / 1.5 and the offers over the offer median x 1.5 (2026-12-25,
     HOME-2-NA).** Owner: "I want to simplify my outlier logic. Don't bias towards the .80 times chance we have now"; "Ok so ur
     saying cut anything below sales median/1.5 and offer above offer median*1.5"; "Ok implement that and refit everything with
     it and then push and deploy". It takes the place of 328 (sales at or under 0.80 x the lower median x the chance).
     - fair_formula.CUT 1.5, cut_median: each side's median taken again without those points, its N less their share, looked at
       anew each refresh: nothing is out for good, no marks. High sales and low offers stay (leaving them out never missed less).
       Every kind, held items too, what was only offered too. What we buy by (the lower median, the chance, the bid, the green
       line) keeps every point; the held items' bids follow the fair.
     - Refit with it by rolling cross-validation (329), every sale 2026-11-09 to 12-25, in only if it won by mesos at the usual
       price and by mesos paid: the fair's own offer median reads newer offers, H 3 to 25 (CUT_QUOTES; 3 to 50 before; 9 of 9
       sections). The premiums (a refit a category missed more) and Q_SAY 0.05 stay. Not taken: the smoothing (the fit always
       wants less of it: it is there for a steady line, 290); N halving every half day (10.66 against 10.73, but it is in the
       chance and the bids too).
     - Miss of the next sale, the nine tests, live 328 -> this: usual price 10.780 -> 10.695, normal sales 7.018 -> 6.946, mesos
       paid 9.613 -> 9.590. Selling (one unit listed at the fair, timed cuts, 7 days) it brings a little less than 328: equipment
       522.1M -> 518.9M, the rest 729.0M -> 725.7M, equipment an hour after a giveaway -4.1%: two giveaways of about one price as the
       newest sales are most of the median's weight. ~/mm-review-7d/band (refit.py, money.py, vs_code.py: the code against the replay).
     - Once, at the first refresh: 328's marks gone, both sides of every group cut, every fair started at its blend. The green and
       blue lines go on from there (no backfill).
     Where: the server's refresh and pages at the deploy; equipment's list price in each trader at its next start.
     tests/test_fair_cut.py.
331. **One pair of medians for everything, and every line drawn again by it, the old ones kept dashed (2026-12-25, HOME-2-NA).**
     Owner, of 330 (the cut in the fair alone, the bids on every point): "Intuitively if we are saying this is a good fit, I feel
     like the fair floor which is using sales and offer median/prem should also use it"; then, told that only the offers' cut
     in the floor did best in a replay: "Redraw all fair lines with this new formulation. Including it in the bid line as well. So
     everywhere the same sales median and offer median outlier logic exist. And keep the old line for now so I can visually look
     at them. Then when ready I'll tell you to turn the old line off for good".
     - The sales median, the offer median and their N after the cut (fair_formula.CUT, cut_median) are the only ones: the fair,
       the lower of the two we buy on, the chance it sells, the bids, the credible low's line, the pages. fair_formula.QUOTES 3 to
       25 (330's refit) for all of them. How many identical sales a copy has still counts every sale.
     - Replay of buying, every offer 2026-11-09 to 12-25 (bought at the bid, sold at the fair with the timed cuts, 7 days; no
       rival, no 10% under the cheapest offer): every point 345.0M, this 345.7M, only the offers' cut 356.6M.
     - Every line of the Fair and Variants tabs again from its first sale by today's rules, the fair smoothed from the start as
       every refresh would have shown it (level_store.anew, fairs, make: once, in the background after the first refresh, about
       an hour on the server). The lines as they were drawn stay in buy_level.db's table was, up to the first refresh of 330
       (fair_formula.OLD_UNTIL_MS, 03:50 CST), dashed on the charts with a button "Old lines". WHEN THE OWNER SAYS SO: out go the
       table was, level_store.drawn_before, fair_old, the "was" of /api/buy-level, chart.js's oldRuns and the button.
     - 330 had started every fair again at its blend of that moment (not asked for): quiet copies jumped (26 of 45 of our own by
       over 10%). Taken back: at the first refresh every fair is where the rule's own history leaves it (sales_fair.refit).
     Where: the server's refresh, the orders it gives and its pages at the deploy; an equipment bid and list price in each trader
     at its next start. tests/test_fair_cut.py, test_buy_level.py, test_sales_fair.py.
332. **The fair smoothed by a fixed pull, 25% (2026-12-25, HOME-2-NA).** Owner, after a morning of tests of the fair's parts one by
     one ("What we care the most is something that fits the next sales point the best"; "dual objectives of minimal miss metric and
     less fair blend movement"): "Ok let's make it 25% instead our current smoothness logic".
     - fair_formula.PULL 0.25: a refresh that read a sale or a quote of the group moves its fair a quarter of the way to the blend of
       now, whatever it read; nothing new: it stays; never under the lower of the two medians. In place of 290's n / (n + n of the
       refresh before + 1) with an offer a twentieth of a sale (half way for one sale, a twentieth for one offer): three numbers
       fewer. What we buy on, the chance and the bids don't go by it; the held items' bids follow the fair.
     - Every sale of a traded item, sections 2 to 10 of ten, miss of the next sale by mesos / the fair's movement a day: before
       9.57% / 19.2%, 14% 9.52 / 13.7, 20% 9.43 / 16.4, 25% 9.39 / 18.4, 30% 9.36 / 20.3, 50% 9.32 / 27.2. In the first day of a
       lasting fall over 20%: before 12.7%, 14% 13.3, 25% 12.6 (the Steely crash of 12-08: 14% stood 0.8 to 1.9M over the rule before
       for two hours, 25% 0.4M at 20:00). Selling what we'd have bought at the fair, timed cuts, 7 days: equipment 516.7M -> 532.9M
       (halves -1.7%, +8.6%), the rest 725.7M -> 728.0M. A search over every part of the formula (100 changes a round) found no
       other that held on days it had not seen. ~/mm-review-7d/greedy, steely.
     - From the first refresh with it on; no line drawn again (variants.smoothed keeps the old share before PULL_FROM_MS).
     Where: the server's refresh at the deploy; the traders read the smoothed blend from its table, no restart. tests/test_fair_smoothing.py.
333. **The refresh works out only what something came in for (2026-12-25, HOME-2-NA).** Owner: "review all the calculations and steps
     done to get fair updated and see if there's anything we can do to optimize matrix it or reduce redundant computations so that the
     server has as easy of a job every refresh as possiboe", then "upgrade it to make sure the calculations are done exactly to the logic
     we want but optimized with least time and computations needed".
     - No rule or number changed. Eight refreshes of 14 days' data and six of all of it, before and after: 1.5 million rows and files
       the same, 3 blends a millionth of a meso apart (rounding).
     - An equipment copy with no new sale or offer keeps its entry in the buyers' table (sales_fair.entries, the state's eq table): its
       two N's fade alike, so its blend, chance and line stay. ~1,000 of 28,700 copies a refresh worked out, once each; before, all of
       them, twice each. Everything again after a change of the code (its text hashed), or a refresh by code without this.
     - Its groups are read only for those; the offers' numbers from a small table of their own (num) and not from between the offers
       (over 66 MB read each time, and again by the Variants and the Fair tab's lists); our buy orders of the day before against the new
       listings alone; numpy gone from it (its loading took longer than the refresh now does); the copies' listings in one pass.
     - The server's lists after it: a copy's stats put into words once, not at every refresh; the counts of offers in one read; the
       Variants list packed at gzip 5 (a quarter of the time, a tenth larger).
     - On this PC, all history, one refresh in its own process: 6.6 s of processor to 1.4 s, 361 MB to 176 MB. The refresh's log line
       has each step's seconds (deploy/setup_refresh_server.py --status).
     - Gone with it: the one-time repairs of 12-16 (once) and 12-24 (ours_once), done on the server since.
     tests/test_refresh_kept.py: going on from what is kept or from nothing gives the same tables, forty refreshes long.
     - The bid lines after it (level_store.py; 17 s an update, 6,300 of 8,444 lines worked through): any listing of an item had every one of
       its copies' lines loaded, looked at and saved again. Now a copy's line only for its own sales, offers and orders, a copy of its
       offers seen as another copy type, or at the moment one of its offers grows too old (buy_level.due); one with nothing to save is
       not saved. 118 updates of the 88 busiest items' 739 lines, a rule change among them: all 116,492 points the same, 417 lines an
       update to 237, 31 s of processor to 18 (they are the busiest: more is saved on the others).
     tests/test_lines_kept.py: the same lines as with every one worked through, 420 updates long.
334. **The old fair and bid lines are gone (2026-12-25, HOME-2-NA).** Owner: "you can also just remove the old fair blends and old bid
     line. Just have website showing new one going forward we don't care about old one anymore". The dashed lines of before 331, the
     "Old lines" button, their part of the legend and the hover, and the kept lines themselves (buy_level.db's table was).
335. **The Gear tab: the dearest set per class and level (2026-12-25, HOME-1-NA).** Owner: "What is the most expensive item per slot per
     class? Based on items with at least 1 sale that is highest fair ... if it's overall then you cant do top and bottom and if it's 2h
     item you can't do 1h item and shield ... a progression chart based on per level what is the set of the best, total stats and each
     individual pieces stats and total cost and individual piece fairs", then "Just add that as a new tab in the website".
     - gear.py, from the buyers' equipment table at every refresh; no NX. Warrior, Mage, Bowman, Thief, Beginner (the owner named mage
       and magician, one class, and no Bowman).
     - My choices: a piece several classes can wear counts only when its stats suit the class (else all wear the 21 DEX robe, 86.6M); a
       Bowman's weapon is a bow; claws, spears and polearms take no shield (0 of 124 players seen with one).
     - "Min sales" 1, 2, 3, 4, 5, 10, 20: the sets made again of the copies with that many sales alone (owner, the same day: "Make it
       have a filter for min number of sales so rn its 1, I can toggle it for 2, 3, 4, etc and you refit given that").
     tests/test_gear.py.
336. **No fair stands off its blend (2026-12-25, HOME-1-NA).** Owner, told that 79 copies' fairs were over twice what they sell and stand
     for: "Fix all stale fairs".
     - By 332 a refresh moved only the fairs it read a sale or an offer of. A copy seldom seen stood where its last few steps had left
       it: a Sapphire Fitted Mail that sold at 17,000 at 50.9M, a boot offered at 150,000 at 3 mesos. 1,398 of 28,704 copies and 34 of
       1,904 items were over 2x off their blend, 14,748 and 257 over 10%, above or under. Our stores list a copy we hold at that fair.
     - Now every refresh moves every fair the same quarter of the way, news or not, until it is within 0.23% of its blend
       (fair_formula.SETTLED): 2x off is 4% off after ten refreshes. The 25% is the owner's of 332; what has news at every refresh
       moves as before. One time, at the first refresh: every fair nothing came in for starts at its blend.
     - 21 days of kept sales, the next sale's miss by mesos: copies 17.56 -> 16.86%, items 17.45 -> 16.57% (no smoothing at all 16.76,
       16.35); the fairs' movement 3.75 -> 7.05 and 12.1 -> 17.1 (none: 8.4, 20.6). Idle steps of 5%, 10% and 50%: between.
     - What we buy on, the chance and the bids don't go by it; the hold list's bids follow the fair (332).
     - A refresh works out the copies still on their way too: ~2,700 of 28,700 in place of ~900 (333).
     tests/test_fair_smoothing.py, test_refresh_kept.py, test_fair_cut.py.
337. **Every fair drawn again from its first sale by the 25% pull (2026-12-25, HOME-2-NA).** Owner: "did you go back in time and refit
     everything for all items in terms of their fairs? if you haven't can you do that and push the live process fair fit for everything
     on the website". 331's redraw had the cut but 290's smoothing; the pull (332) and its going on without news (336) counted from
     12-25 on.
     - The Fair tab's lines: level_store.fairs once more (FAIR_LINES 2), each quarter hour since the first sale by fair_formula.line up to
       the redraw, the refresh's own points after it. The Variants tab's: variants.smoothed from the first point on by the one rule
       (290's share and the start times gone). Every kept fair where the rule's own history leaves it now (sales_fair.refit, once).
     - The bid lines stay as they are: they go by the lower of the two medians, not by the smoothed fair, and 331 drew them by it.
     tests/test_fair_smoothing.py, test_buy_level.py, test_fair_cut.py.
338. **The store's slots: equipment and stars, NX, Use, Etc (2026-12-26, HOME-2-NA).** Owner: "Ok let's change the order of what items get
     listed. It's still equipments and stars first, then it's nx, then it's use and etc"; then "Storage can only hold equip etc and
     use. Not nx. So you need to not withdrawal use or etc item if your not going to list them or deposit them".
     - store.list_order: the NX (the ones held in the most copies first: 288) go from last (317) to second; within each kind the dearest
       first, as before (326). The order shown in the store is as it was.
     - Storage: each NX item the store would list takes a slot (storage_policy.nx_slots) before the Use tab's and the Etc come out. The
       rest of a stack we hold, and a swap for a dearer scroll, only when that item is among the next 18 listed (listed_next); until now
       they came out whether or not a slot was left. Storing a tab over 20 down to 15 is as before: it makes room for buys.
     Runs on each trader from its next start. tests/test_store_plan.py, tests/test_storage.py, tests/test_etc_trading.py.
339. **The Gear tab is off (2026-12-27, HOME-2-NA).** Owner: "you can hide the gear tab now and defunct that. we can keep the code if I want
     it later but I don't want it shown or use computaitons anymore". Its link is hidden on every page (data-retired, as Deviation's),
     /gear and /api/gear answer 404, and no set is worked out (central_server.GEAR_ON = False). gear.py, review/gear.html and the test
     stay; back on: GEAR_ON = True and the links un-hidden. Replaces 335. tests/test_gear.py.
340. **The ring, the scepter and GFA 60% bought at 0.95 x the smoothed blend (2026-12-27, HOME-2-NA).** Owner: "lets set ink name gfa and
     scepter bid from .9 to .95x push and deploy". pricing.HOLD_BID and HOLD_BIDS, 0.90 since 325; the Work Gloves copy 1082000 stays
     0.97 (298). Where and how as 323. tests/test_hold_list_buy.py, pricing self-check.
341. **The minimap is never toggled once it is in the bottom right (2026-12-27, Mini-5).** Owner: "in the brown background fm rooms, the
     minimap is being toggled. with m press ... functionally all scrapers after making sure minimap is in the bottom right shouldn't toggle
     the minimap ever". Why: the brown rock rooms (7-12, 17-20) draw a sun emblem in the full header, which the Entrance's emblem picture
     doesn't match; their full state was told by the header's band only, which the rocks behind it leave at a spread of 37-43 (limit 45)
     and every fade darkens: read "compact", and set_minimap pressed M (10 of 56 such looks on mini-5 :11). Now:
     - The sun is a header emblem too (templates/minimap_header_icon_sun.png): all 56 read full, faded ones as well.
     - (pinned) Once the panel has been seen in the bottom right in its full state (room_mover.MINIMAP_PLACED), M is never pressed: the
       panel open counts whatever a look reads; not seen, set_minimap answers False. A new game client (login.restart_client) sets the
       panel up again, M allowed until it is in place.
     Runs on each pinned display (scrapers and traders) from its next start. tests/test_minimap_pinned.py.
342. **A new display's VPN: the PC's sign-ins passed round, never a new one (2026-12-27, Mini-5).** Owner: "you don't need any new
     mysterium VPN. there is 2 per mini-pc which the 2 active displays use"; "the set up is there is 3 scrapers. and 2 is active at any
     one point in time. so you shift the 2 mysterium VPN across displays ... put that in the code so next set up you don't ask me this
     same stupid question again". Now:
     - linux/new_display.sh (borrow_sign_in): a new display's tunnel with no sign-in takes the one of a stopped display on the PC (not a
       held one), then joins that display's group in the shift_follow timer (add_to_shift_group: 11+12 -> 11+12+13). The owner's
       browser approval only when no stopped display holds one.
     - linux/shift_follow.sh: a display starting its shift may take the sign-in of a down display the server names no shift for yet (the
       new one, before central_server.MINI_ROTATIONS lists it), as it did from one resting.
     Built so: mini-5 :13, machine mini-5-14 (mini-5's empty third slot, mini-5.6's), :12's sign-in borrowed. tests/test_display_walls.py.
343. **All 4 held items bought at 0.97 x the smoothed blend (2026-12-27, HOME-2-NA).** Owner: "update the buy discount from .95 to .97
     and .97* fair blend is what is the bid level for all 4 held items. push and deploy and update trader with it". The ring, the
     scepter and GFA 60% from 0.95 (340, that morning) to 0.97, as the Work Gloves copy (0.97 since 298): pricing.HOLD_BID, HOLD_BIDS.
     Where and how as 323: the server at once, each display from its next start. tests/test_hold_list_buy.py, pricing self-check.
344. **The ring and the scepter bought at the whole smoothed blend, GFA 60% at 0.95 x (2026-12-28, HOME-2-NA).** Owner, shown that the
     cheapest ring and scepter offers of the last 6 h stood at 98.8% and 102.2% of fair: "what i want is to increase the bid to 100x fair
     blend for those two items and decrease it to .95x for gfa" (taken as 1.00 x, 100%). The ring and the scepter from 0.97 (343) to 1.00,
     GFA 60% from 0.97 to 0.95, the Work Gloves copy stays at 0.97: pricing.HOLD_BID, HOLD_BIDS. Where and how as 323: the server at
     once, each display from its next start. tests/test_hold_list_buy.py, pricing self-check.
345. **Four fixes from the review of the whole code (2026-12-28, HOME-1).** Owner, shown them: "1. game age display I thought we have 16 hour
     shifts now. 2. ok sounds good I like this 3. ok sounds good 4. ok sounds good".
     - The game restarted after 16 h of play, not 12 (client_refresh.REFRESH_H; 12 since 2026-10-15): a Mini's whole shift, so never in the
       middle of one. Displays :10 to :19 couldn't tell their game's age (only the display's first digit was read, game_io/linux._host_pid):
       on the Minis no restart ever came, on HOME-1 some came for nothing.
     - A changed item list (a game update) never makes the server work out every sale again (central_server.replace_reference): the reads
       from then on follow it, the sales before stay. Only MARKET_SALES_REBUILD=1 does.
     - The PCs tab, opened after a while, shows its old picture with its true age and gets the new one within seconds (review/pcs.html).
     - A trader's sales log with a broken line: only that line is lost, not every sale of the open store written again
       (store_policy.record_packet_sales).
     The server at once, each display from its next start. tests/test_client_refresh.py, test_server_integrity.py, test_packet_buy.py.
346. **The bigger cuts from the review of the whole code (2026-12-28, HOME-1).** Owner, shown what they were (the Windows and Mac code, the
     retired swaps between our own accounts, the old price model, old copies on the server): "do all the bigger cuts". The code as it
     was: commit bc4414e.
     - Every PC is Linux: game_io/win.py and mac.py, account_recover.py, their setup files and every branch for them gone. What the game
       under Wine needs of the Mac's stays (`_mac` pictures and font shapes, account_recover_mac.py).
     - Swaps of stock and mesos between our accounts: money_swap.py, trade.py, the server's /api/money* and its swap plans gone. The
       record of who was scraping when (money.db, activity) stays.
     - The prices of before 2026-12-06: research/lean/fair.py, equip.py, fairmodel.py and every way to publish them from a PC gone.
     - Switched-off features stay as they were (Sales and Quotes, Gear, the setup patrol, Scalp and Backtest, ...).
347. **The GPU's 1 ms switching between programs off on the Minis (2026-12-28, Mini-2-NA).** Owner, after two hours of it on Mini-2 (8.5
     hangs an hour with two games, 13 and 16 on the two evenings before) and told that it doesn't end the hangs: "No i like the fix we
     have. Make it permanent and and update our repo for mini pc for this gpu hang fix". linux/i915-timeslice.service sets it at every
     boot: on Mini-2 now, on another Mini by linux/NEW_PC_SETUP.md part 1, step 5 (its own Claude or the owner; not rolled out to the
     running ones). A Mini doesn't take the 5 s timeout beside it. The numbers: linux/MULTI_DISPLAY_PERFORMANCE.md, "Mini-2's GPU hangs".
     The full comparison that evening, noon to 8 PM with the same two displays: 79 hangs, against 105 and 132.
348. **All 4 held items back at 0.97 x the smoothed blend (2026-12-28, HOME-2-NA).** Owner, told why a ring at 8.4M (98.5% of its blend)
     was not bought (the scraper that read it had started before 344's deploy and still decided by 0.97 x), and offered a way for running
     scrapers to take a new share without a restart: "no its fine, in this case, lets revert the bid to be .97x for all 4 held items".
     The ring and the scepter from 1.00 (344), GFA 60% from 0.95, the Work Gloves copy as it was: pricing.HOLD_BID, HOLD_BIDS. The shares
     still come with the code: the server at once, each display from its next start. tests/test_hold_list_buy.py, pricing self-check.
349. **The Fair tab's equipment item is its most-sold copy (2026-12-28, HOME-2-NA).** Owner, on a Bardiche whose green bid line stood over
     its blue fair line: "How can you have the bid line above fair line. The fair line collapsed first. And we bought so many above
     fair?? Investigate and propose fix", then "Yes" to the proposal. The green line was the most-sold copy's; the blue one every copy's
     sales, each at what the copy most sold until then would have cost, so it jumped whenever that was another copy (366 of 865 items
     over 25% off their most-sold copy's fair). No bid or store price went by it: of 935 pieces sold since 12-15 none was bought over what
     it was judged worth, and none of 6,207 bids stood over its own copy's fair. Now the row, the chart, the boxes and our buys are that
     copy's own, the Variants tab's numbers, its name beside the item's; another copy the most sold: all of it is that one's. No ±1σ band
     for equipment. The server and the page alone (central_server.fair_items, fair_item_copy; variants.fair_rows, fair_chart).
     tests/test_fair_copy.py, test_never_sold.py.
350. **The scepter, the ring and GFA 60% at 0.95 x the smoothed blend, the Work Gloves copy kept at 0.97 (2026-12-29, HOME-2-NA).** Owner,
     after the discounts the three held Work Gloves were bought at: "Ok let's set the cs in gfa Held items discount rate to .95 now. We
     will keep wg at .97" (the Buyers tab's short names: CS the Soft Chocolate Fondue Scepter, IN the Ink-and-Wash ring, GFA the 60%
     scroll). All three from 0.97 (348): pricing.HOLD_BID, HOLD_BIDS. A lower share counts at once: the server refuses an order over it.
     tests/test_hold_list_buy.py, pricing self-check.
351. **The Ink-and-Wash ring at 0.925 x the smoothed blend (2026-12-29, HOME-2-NA).** Owner: "Let's set bid factor to be .925 for IN
     push and deploy". The ring 1112223 from 0.95 (350, that morning): pricing.HOLD_BIDS. The scepter and GFA 60% stay at 0.95, the
     Work Gloves copy at 0.97. A lower share counts at once: the server refuses an order over it. tests/test_hold_list_buy.py,
     pricing self-check.
352. **The 4 held items' own blends, all four bought at 0.90 x them; a fast history pull (2026-12-29, HOME-2-NA).** Owner: "it is pretty
     clear the the fair of ink name leans a low vs choco scepter ... from the one nx discount factor. And also work gloves and gfa ... So can you
     recalc specifically for my 4 held items what their most optimal fair blend should be", then "implement those new fair blend metrics for our
     4 held items. And set the bid rate to be .925x for all 4", then before the deploy "make it .9x for all the 4 items on new fair formula".
     - The last 28 days' sales stood over the fair by 3.0% (ring), 1.6% (scepter), 0.3% (GFA 60%) and 7.0% (the gloves copy): the premium
       of all NX and all equipment is too high for them. fair_formula.OWN, premium and quotes a sale: ring 1.06 / 10, scepter 1.075 / 2, GFA
       1.04 / 160, gloves 1.025 / 7 (were 1.10, 1.10, 1.04, 1.09, each 20). Rolling cross-validation of C and premium, live -> own: 5.18 -> 4.70%,
       4.36 -> 4.08%, 2.50 -> 2.38%, 7.99 -> 4.71%, on 389, 59, 5,186 and 13 sales: the scepter's and the gloves' are rough.
       Medians' half and N's half-life: no gain that holds, left alone. research/bt/item_fit.py.
     - Every fair of theirs by it: the refresh, the buyers' table ("own" in the copy's group, so any PC on this code follows the server), both
       tabs' lines from now on (no backfill). The first refresh puts them at the new blend at once. The chance's N stays 20 quotes a sale.
     - pricing.HOLD_BID 0.90, HOLD_BIDS empty (350, 351 were 0.95 / 0.925 / 0.95 / 0.97 on the old blends).
     - GET /api/history?key=: an item's or copy's every sale and quote from the packed by-item rows (level_store.past); /api/rows took ten
       minutes for three items, walking every shop read.
     tests/test_fair_smoothing.py, test_fair_cut.py, test_hold_list_buy.py, test_buy_level.py.
353. **Work Gloves MATK 8 (WDEF 6, CR 2, 0 slots): its sales and offers over 2.5M left out (2026-12-29, HOME-1-NA).** Owner: "people are using
     it to scam and fake as if it is a 8 atk work glove", then "Ignore offers and sales above 2.5mil and rewire the fit for it".
     - Its fair stood at 10.3M: most of its offers are at 11-14M, beside the WATK 8 glove's 14-16M. Its sales are 543,210, 10,000 and 640,000,
       its honest offers 500,000-900,000. fair_formula.PRICE_MAX takes an equipment group's key now, as it took an item's id. Its fair: about
       640,000-680,000. Premium and quotes a sale stay equipment's (1.09, 20): three sales fit nothing.
     - The refresh takes the dearer offers it had kept out once, and its fair is at the new blend at once. No backfill of its past line.
     - Not built, on 335,000 equipment sales (miss of the next sale, by mesos, rolling nine tests; live 20.97%): offers counting half as much
       21.38%, sales alone 24.83%, the blend never over 1.5 x the lower 21.52%. Each quote 1/5 of a sale 20.47%, but worse on our own 984
       resold copies (17.1 against 16.6%). Leaving out sales whose copy is back on sale within a day at or under its price: no change (20.96%).
     - The Stolen Fence ACC 16 (paid 2.0M; its 4M and 10M sales look faked, the same copy back on sale within the hour): left to the timed cuts
       (owner: "let the listing logic naturally bring it's fair to what it's suppose to be").
     tests/test_sales_fair.py; the self-checks of fair_formula.py and buy_level.py.
354. **The 4 held items' bid sets itself: one rule for all of them (2026-12-29, HOME-2-NA).** Owner, after a day of replays: "I want there to be
     some sort of simple formulation we can use to derive the discount rate for each of the 4 items that updates by itself. And maybe just one
     toggolable number for me to decide", "i only want one generalized simple formulation for bid logic for taker", then "Yes build it out. I
     want this 1 point per buy 100 offers version deployed and implemented". In place of 0.90 x the blend (352):
     - bid = rate x the lower of the blend and its 2-day average; rate = 0.90 + how far the 2-day average is under the 10-day one (as a share of
       it), less 1 point (0.01) for each buy, 1 point back every 100 new offers; from 0.80 to 1.00. At 0.80 x the blend or less always
       bought ("anytime ever any item is .8x for our held list we buy"), and such a buy takes no point. pricing.held_bid; the owner's one
       number: pricing.HELD_OFFERS (100).
     - A new offer: a seller's (a copy's: its serial's) not read in the 3 days before; ours are none. A buy: an order bought, a stack one buy.
       The buys of before the rule counted for its first hour and a half; then the owner: "Let's reset all the points right now": what we
       bought before 2026-12-29 13:47 CST takes none (level_store.HELD_FROM; they were 9.0 ring, 1.8 scepter, 10.2 GFA, 1.7 gloves).
     - Worked out after each refresh (level_store.held_rule, buy_level.held_numbers, in the lines' own process) from the item's last 20 days
       and its points before them, kept in buy_level.db and only added to (at first its whole history each time, 13 s, the longer the
       more: owner, "the most memory efficient and cpu efficient and fastest way"), into held_rule.json; the server adds what was bought or ordered since at every order (central_server.held_live), so two
       cheap ones at once don't both go at the first one's bid. The scrapers get the numbers with the feed (its meta "held"). The
       trader takes the server's word and only checks the top, the blend itself. Without numbers, or older than a day: 0.80.
     - Replay, 40 days to 12-29, every offer won: ring 28, scepter 17, GFA 70, gloves 6; 125.9M a week, 87.5% of the fair's own two-week
       average, against 248.1M a week the stores really earned the last 3 weeks. The built code gives the replay's rate and points exactly.
       Tried and left: no drop after a buy (582M a week, 2,134M the last), a lower top (loses the bottoms' buys), 1 in N of what qualifies,
       a share of the offers with a half-life ("not an intuitive way"), a rule of the gloves' own (refused), the offers at their
       30% point in place of the median (refused).
     - The green line stays the formula's (307); the note beside it says what we really pay and the points our buys took.
     - The Buyers tab (owner: "check the buyer tab accurate reflects the new fair we have for held items as well. If not fix"): its Held table had
       it; a held item's Trades and Refused rows show its own fair of then and the profit on that (buyers.held_fair), where they showed the
       usual rule's (a ring bought at 9.8M, fair 11.09M: "fair 8,100,000, profit -1,943,001"). The order's stored profit, which picks the next
       trip's room and the races, stays the usual rule's.
     tests/test_hold_list_buy.py, test_buy_level.py; the self-checks of pricing.py and buy_level.py.
355. **A held item's buy takes 3 points off its bid, a point back for every N / 8 of its offers (2026-12-29, HOME-2-NA).** Owner, on 354's 1 point and
     100 new offers: "i think it's ridiculous that wg for example hasn't recovered by now. Or should we do it based on say offer N", and after five
     rounds of plots: "let's push and deploy n/8 with 3 points dip. And update the code with that. Then have the current dip count reset".
     - pricing.HELD_BUY 3.0, HELD_BACK 8. N: the item's offers (every shop opening's first read), each counting half as much a day later, as the
       fair counts them (fair_formula.add_n); so a buy is back in 12 to 14 hours on every item, where 100 new offers took GFA 4.5 hours
       and the gloves 9.6 days. The rest of the rule as in 354. No more telling a new offer from one seen before.
     - Reset: what we bought before 2026-12-29 14:19 CST takes nothing off (level_store.HELD_FROM).
     - Replay, 40 days to 12-29, every offer won (bought ring / scepter / GFA / gloves; a week; most in 7 days; paid against the fair's two-week
       average): 1 point per 100 offers 28 / 17 / 70 / 6, 126M, 312M, 87.5%; 1 per 50 34 / 21 / 96 / 6, 155M, 415M, 88.2%; 1 per N/2 157M, 439M, 88.6%;
       1 per N/4 192M, 597M, 88.8%; 2.5 with N/4 20 / 20 / 42 / 7, 126M, 288M, 88.6%; 5 with N/8 17 / 17 / 39 / 6, 105M, 246M, 87.9%; 3 with N/8
       23 / 23 / 44 / 7, 140M, 361M, 88.4%, cheaper than a flat rate on 25 of 34 other items. The traders held 353M. The built code gives
       the replay's points.
     tests/test_hold_list_buy.py, test_buy_level.py; the self-checks of pricing.py and buy_level.py.
356. **No screenshots of a map change's fade while the packets work, on trial on Mini-2 (2026-12-30, Mini-2-NA).** Owner, on the list of a scraper's
     screenshots (each one is a chance of a GPU hang there): "lets do 1 3 and 4", "i don't want you to necessarily taken them out forever for good.
     because if packet style doesn't work anymore you do need to do screenshot and OCR logic. so its more like for packet style we just don't do it".
     - 1: leaving a room, the fade and the Entrance awaited (~27 screenshots a room of ~86); 3 and 4: entering one, the dark and the picture back
       (~8 each). About half of all.
     - room_mover.PACKET_FADES (config.local.json "packet_fades", off by default): the client's "enter portal", the server's set field, then the client's
       first move message on the new map, sent by itself ~1.24 s after it (none missing in 5,200 changes; the picture whole 0.1 s later in 41 of 41,
       one game on the PC). Up is pressed again only till "enter portal" is out.
     - The recording not fresh, a game update's numbers not known, or no such message: the screenshots as before, nothing removed.
     - Other PCs only after Mini-2's hangs, missed doors and rooms an hour are compared, on the owner's word.
     tests/test_late_room_map.py.
357. **The Buyers tab: profit at the fair, and a Not Traded section (2026-12-30, HOME-2-NA).** Owner: "I want the buyers tab now to show profit as what
     we think profit is if we actually listed at fair blend instead of fair floor. so factoring in the round down, the 3%, etc."; "another section
     which we will call Not Traded and it will have all the trades the market does that is at least 80% from fair floor and 20k profit. this will
     include all items, variants, effectively anything", "everything that does end up on the trades section can't end up here"; "if we also see any
     offers or sales and can't price it, or don't have a fair and a bid line for it, then we also add it to that section. so I can again have the
     entire market's true information to make sure our logic is good".
     - Profit in Trades, Refused, the bought and missed sums and the market edge: at the blend kept with each order (buyers.shown_profit); a new
       column Fair beside Fair Floor. Only shown: the buy rule, the trips' order and the races go by the floor as before.
     - Not Traded (untraded.py): an offer or sale at 0.80 x its fair floor or less (the floor as in Trades, before the hour's cut under another seller's
       offer) whose whole offer brings 20,000 or more at the blend; and every one of something never seen sold by another seller, whatever its
       price, at its offers' own fair if it has one. The not-traded list, NX that can't be resold and time-limited items too; only our own stores'
       offers not. Refused orders are in it as well: they aren't in Trades.
     - "Why not": the server's own rules asked at that moment. "we'd buy, no order": nothing was against it and no order of it came.
     - A day of real reads (12-29): 272,543 different offers, 12,707 rows: 10,815 never sold, 932 can't be resold, 511 under the minimum profit, 225 over
       our bid, 157 on the not-traded list.
     tests/test_untraded.py, test_buyers_tab.py.
358. **Not Traded cut down: every sale, and the bargain offers we could resell (2026-12-30, HOME-2-NA).** Owner, of 357's section: "its way too bloated
     right now. What I want is: 1. every sale 2. every offer that again is .8x fair floor or lower AND at least 20k profit. AND is not
     untradable or time limited"; "push and deploy when done so I can see it".
     - Sales: every one the server counts (the sales table, the fair's own: each once, never a buy of ours, 10 to 20 minutes after the read), whatever
       its price or item, untradable and never-sold-before ones too; by the fair and rules of when it was read. Not our own stores' (Realized).
     - Offers: at 0.80 x the fair floor or less, the whole offer 20,000 or more at the blend, not NX that can't be traded again, not time-limited. What was
       never seen sold has no floor: its offers are out (10,815 of 357's 12,707 rows a day).
     - What is in Trades stays out, sale or offer. The buttons: All, Sales, Offers (the reasons' buttons gone; the column sorts).
     - The day to 12-30 03:15: 8,360 sales and 846 offers.
     tests/test_untraded.py.
359. **Not Traded: one rule for sales and offers, 0.9 x the fair floor and 20,000 (2026-12-30, HOME-2-NA).** Owner, on 358: "can you also filter all sales
     by at least 20k min profit. and also for the offers make it at least .9x fair floor instead of .8x. and the same filter for sales. then redeploy".
     - Both: at most untraded.UNDER 0.90 x the fair floor, at least LEAST 20,000 at the blend (a sale: for the units sold), not untradable or
       time-limited. What was never seen sold has no floor: out, its sale too.
     - The day to 12-30 03:15: 181 sales and 1,270 offers (358: 8,360 and 846).
     tests/test_untraded.py.
360. **Not Traded: sales only, the last 24 hours at once (2026-12-30, HOME-2-NA).** Owner: "can you actually just remove all the offers entirely and show me
     just sales. and can you make sure I can see the last 24 hours. run it doesn't go that far back".
     - 359's rule, for sales alone; the offers, their column and the buttons gone.
     - The 24 hours before the server first ran it: each sale by its item's or copy's saved buy-level line as it stood just before the read (its floor the
       price the bid was worked out on, its fair, our bid), not by the fair of now, which that very sale has moved; without a line (never
       bought: arrows) by the fair of now. From then on judged as read.
     - A time-limited sale judged by 358's rule had come into 359's list: the held judgements now go with a change of the rule too (untraded.SHAPE).
     tests/test_untraded.py.
361. **Not Traded: 0.85 x the fair floor, 40,000 (2026-12-30, HOME-2-NA).** Owner: "ok make it sold at .85x fair floor or less and 40k or more profit at
     fair". untraded.UNDER 0.85, LEAST 40,000 (360: 0.90 and 20,000); the last 24 hours filled again by it. tests/test_untraded.py.
     - An Emerald Earrings sale of the hours filled in from the saved lines said "we'd buy, no order" (owner: "is there a fundemtnal bug we need to fix"): a line
       is any copy's, while the one offered is priced without its own earlier sales and its seller's; this very pair was one of the two sales the line
       stood on, so our bid for it was 63,347, not 104,526, and the scraper rightly said nothing. Such a row now asks the rule for its own copy
       (central_server._copy_said_no). What is judged as it is read always did.
362. **Minimum profit of equipment and of stars and bullets 60,000, not 80,000 (2026-12-30, HOME-2-NA).** Owner: "ok so lets reduce the equipments and
     stars min profit from 80k to 60k. and I'm assuming this profit is calculated from fair blend sale price or fair floor which is it".
     - pricing.KINDS min_profit, a unit (a set of stars or bullets). It is worked out at the fair floor (step 3's list price, never over the lower of the two
       medians), rounded as the store does, less the fee: not at the blend. The other kinds as they were: NX 10,000, scrolls, Use and Etc 20,000.
     - It decides the bid of a copy sure to sell under a list price of about 353,000 now (471,000 before); over that 0.80 x the price does.
     - The server judges by it from the deploy on; a scraper reports what brings 60,000 to 80,000, and a trader goes for it, from its next start.
     tests/test_pricing.py, test_sales_fair.py, test_buyer_rules.py; the self-checks of pricing.py and equip_feed.py.
363. **Not Traded off (2026-12-30, HOME-2-NA).** Owner: "now you can hide the not traded section going forward. if I need it again I'll ask you to bring it
     back but for now I don't want to see it anymore or have it updated on buyers tab". central_server.UNTRADED_ON False: nothing judged or kept, no section
     on the page. On the owner's word True (a server deploy): it comes back by 361's rule with the last 24 hours at once. Trades' profit at the fair and
     its Fair column stay (357). tests/test_untraded.py.
364. **Sold only with the owner's OK from a fair of 10M on, not 5M (2027-01-02, HOME-2-NA).** Owner: "change it so instead of anything 5m or more we hold for
     my assessment, up it to 10mil". trade_items.SELL_OK_FAIR; all else of 324 as it was: the check is the fair at the buy, the higher of the two, and the OK
     tools/ok_to_sell.py's. What was got at 5M to 10M waits no more, without an OK (none was waiting: the last, a Blue Sauna Robe LUK 16 got at 5,036,696,
     released the same hour by the owner's word).
     Where: the page at the server's deploy; a trader's store and storage at its next start onto this code. tests/test_store_plan.py, test_buyers_tab.py.
