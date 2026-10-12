# Opening our store: the owner's steps (recorded 2026-10-11 night, desk2, account AMWF)

Two recordings of the owner doing it by hand (`tests/record_store_setup_live.py`: frames on every change and around
each click, every click's position and the keys while the game is in front), kept on desk2 in
`captures/store_setup_20261011_225138/` and `captures/store_setup_20261011_225731/` (not in git). Positions below are
in the 1366 x 768 game window, as seen; the automation finds each box and button by its picture, like the buyer.

## 1. A spot (the game decides)
Stand somewhere in a Free Market room and try (step 2). The game refuses a spot too close to another store, a portal
or a ladder with a box **"You can't open a store here"** and an **O K** button (~(780, 410)): click it, walk a step
(left / right arrow, ~1 s), try again. The owner's run: refused 4 times, moving a little each time, accepted the 5th
(between a store and the up-arrow portal, on the bottom floor of room 1). (Owner's rule: not too close to other
players, portals or ladders; the shop-hosting account may walk inside a Free Market room.)

## 2. The store permit
`I` opens the ITEM INVENTORY; its **Cash** tab (~(185, 63)); **double-click the Pink Store Permit** (first row,
~(164, 92)). Refused: step 1's box. Accepted: **"Please enter the name of your store."** with a text box: type the
name (the owner: "NX Scrolls"), then **O K** (~(736, 423)) or Enter. The pink sign with the name appears over the
character, and the store window opens: SOLD ITEMS / OPEN STORE (~(603, 251)) / CLOSE STORE buttons, the item list on
the left (6 rows shown), chat on the right, "a 3% fee will be deducted from sales".

## 3. Each item
- The inventory tab: **Use** for scrolls (~(86, 62)), **Deco** for NX items (~(215, 63)).
- **Click the item** (it follows the cursor), then **click inside the store's item list** (~(460-540, 320-400)).
- A **TO SELL** box (~(570-800, 315-455)):
  - a single piece (NX item; "sell in a bundle" ticked): `# OF BUNDLES TO SELL` 1, `PRICE PER BUNDLE` (empty),
    `# OF ITEMS PER BUNDLE` 1;
  - a stack (scrolls; "sell in a bundle" unticked): `# OF ITEMS TO SELL` (the owner: 3, then 6), `PRICE PER ITEM`,
    `# OF ITEMS PER BUNDLE` greyed.
  Click the count box, type the count, **Tab** to the price, type the price (the owner used the number pad), click
  **O K** (~(725, 441)).
- The row shows "<item> / 1 for <price> mesos" (a stack: its count on the icon).
Prices: the "sell at" column of the stock list (fair, rounded down to ...499 / ...999; owner, 2026-10-11).

## 4. Open
**OPEN STORE** (~(586, 252)) -> **"Are you sure you want to open your store?"** O K (~(737, 419)) -> the store is open
(OPEN STORE greyed). While it's open the character can't move: AMWF (the money account) can't scrape or serve buy
orders then (owner to decide: another account hosts the store, or AMWF pauses buying while it's open).

## Still to see
What a buyer's purchase looks like on our side (SOLD ITEMS, mesos), closing the store (CLOSE STORE) and taking unsold
items back, and restocking or repricing an open store.
