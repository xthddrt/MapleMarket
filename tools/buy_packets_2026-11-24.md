# A player-shop buy, read off the wire (build 2026-11-24, 0x6B04BC71)

Source: client-server `captures/sandbox-8-20261124-231135.jsonl` (display :8). The proxy that wrote it already
decrypts and remaps, so its `message` records were read as they are: `opcode` is the remapped number, `body_hex`
starts with the 2-byte wire opcode. Offsets below count from the body start, wire opcode included; integers are
little-endian; `str` = u16 length + ASCII.

| Trip | Conn | Visit (C 0x181 a2) | Buy (C 0x182) | Leave (C 0x181 a3) |
|---|---|---|---|---|
| 1 dry run, ch 28 room 7, "Lawyers" | 92 | 23:27:56.028 | none | 23:27:57.195 |
| 2 live, same shop, Iron Arrows for Crossbows x1 at 6, screen slot 7 | 92 | 23:28:18.010 | 23:28:19.812 | 23:28:24.576 |
| 3 live (2nd sample), ch 34 room 3, Drake Skull x1 at 50, screen slot 5 | 98 | 23:31:05.369 | 23:31:09.389 | 23:31:17.853 |

## Client -> server, visit to leave

Trip 2 sends exactly three shop messages: visit, buy, leave. Everything else in the window is periodic
(C 0x9c debug_register_report, C 0x428 pong). Trip 1 is the same without the C 0x182. The "Are you sure?" Enter
sends nothing. Only the last Enter, on the quantity box, sends anything: the buy, 50-150 ms before the buyer's trace
logs that Enter.

C 0x181 mini_room_action (wire 0x3b8f on conn 92, 0x7ebc on conn 98: the alias changes per connection):
- visit `8f3b 02000000 f0030000`: +2 u32 action 2, +6 u32 shop object id (1008)
- leave `8f3b 03000000`: +2 u32 action 3

C 0x182 (the buy; unnamed in client-server, its builders are in the same mini-room code range as 0x181), 21 bytes:

```
trip 2: a373 03000000 06 0100 0600000000000000 ccfc8f6b
trip 3: ef42 03000000 04 0100 3200000000000000 5aa4480d
```

| Off | Type | Value | Meaning |
|---|---|---|---|
| +0 | u16 | 0x73a3 / 0x42ef | wire alias, remapped to 0x182 |
| +2 | u32 | 3 | sub-action (buy). The same 4-byte action field as 0x181 |
| +6 | u8 | 6 / 4 | row index in the S 0x578 list, **0-based** (screen slot 7 -> 6, slot 5 -> 4). Not the seller's inventory position (that row's position is 24) |
| +7 | u16 | 1 | quantity in bundles (per_bundle was 1 in both, so bundles vs units is not settled) |
| +9 | u64 | 6 / 50 | the row's price. Both buys were qty 1, so this could be the price per bundle or the total |
| +17 | u32 | 0x6b8ffccc / 0x0d48a45a | unknown. Not CRC32 or CRC-CCITT of the row or the item record, and not a clock |

## Server -> client

The room's own traffic arrives all the time (0x229/0x22a players, 0x239 other signs, 0x29a moves, 0x27f pets,
0xad broadcasts) and is left out here.

On visit, about 40-80 ms after it (both trips):
- **S 0x577 mini_room_result, action 2** (2027 B). +2 u32 action 2, +6 u32 result 0 (entered; non-zero = refused,
  10-byte body, nothing follows), +10 u32 room_type 3, +14 u32 object_id (= the visit's), +18 str title, then u32
  state 2, u32 owner character id, u32 owner ACCOUNT number (packet_shop's `seller_id`), str owner name, u32 permit
  (5140002 Pink), u32 capacity (18), u32 visitor-slot count 4 + slots (slot 0 = owner; ours was slot 1), u16 rows +
  rows. Here: title 18..48, state +49, owner char +53, owner acct +57, name +61, permit +70, capacity +74.
- **S 0x578 shop_item_list** (1148 B). +2 u32 kind (0 = full list), +6 u16 count (18), rows from +8. Each row is i16
  tab, i16 seller position, u32 bundles (0 = sold out), u32 per_bundle, u64 price, u8 1, then the item: u8 kind,
  u32 item_id, u8 cash [+u64], u64 expiry, i32 -1, u8 1, and for a bundle u16 qty, name13, u16 attr, u8, [u64
  serial for 207/233], u32. An arrows row is 62 bytes, and index 6 starts at +404 (bundles at +408).
- S 0x239 shop_in_field for the same shop (its sign again; 53 B).
- Trip 1 only: S 0x576 action 0 (member list, 1170 B) and then action 3 slot 2: another visitor came in and left.

After the buy (trip 2; trip 3 is the same shape and timing):

| +ms | Message | Body | Meaning |
|---|---|---|---|
| +51 | S 0x7e own_stat_changed (19 B) | `7e00 00 00 01 00000400 3881000000000000 00 00` | +2 u8 unlock, +3 u8, +4 u8, +5 u32 mask 0x40000 (bit 18 = mesos), **+9 u64 mesos after = 33,080** (33,086 before: 6 spent). Trip 3: 33,030 (-50) |
| +51 | S 0x72 inventory_operation (54 B) | `7200 01 00 01000000 00 00 02 0100 02 ca721f00 00 008005bb46e61702 ffffffff 01 0100 ...` | +2 u8 exclusive_request **1** (the unlock for our request), +3 u8 0, +4 i32 op count 1, +8 u8 0. Op: +9 u8 type 0 (add a new slot), +10 u8 inventory 2 (Use; 4 = Etc in trip 3), +11 u16 slot 1, +13 u8 kind 2, **+14 u32 item 2061002**, +18 u8 cash 0, +19 u64 expiry (permanent), +27 i32 -1, +31 u8 1, **+32 u16 qty 1**, +34 name13, +47 u16 attr, +49 u8, +50 u32 |
| +151 | S 0x578 shop_item_list (1148 B) | kind 0, the full list again | one byte differs: +408, row 6's bundles 800 -> 799 (trip 3: row 4, 200 -> 199) |
| +151 | S 0x579 (10 B; old S 0x57c, unnamed) | `7905 03000000 00000000` | +2 u32 3, +6 u32 0. Likely the buy result (3 like the C 0x182 sub-action, 0 = OK). Seen twice, both identical: inferred |

The mesos value before the buy is also in the channel-entry S 0x1a5 set_field: u64 at +347 in all three set_fields
of this character, both before (33,086) and after (33,080). That is a character-data offset and may move. A safer
source is the last S 0x7e with bit 18.

On leave (both trips): S 0x576 mini_room_member action 3 (`7605 03000000 01000000 02000000`: +6 u32 slot 1 = ours,
+10 u32 reason 2 = left), then the S 0x239 24-byte "no shop" record for our own character (3 copies), then
S 0x577 action 3 (`7705 03000000 00000000`: +6 u32 code 0 = window closed).

## Read-only use

(a) **Right shop.** Check S 0x577 action 2 with result 0: its object_id equals the clicked sign's (0x229 `shop_id`
and the C 0x181 visit's +6), and it gives the exact title, owner name and owner account. packet_shop already
parses this (`parse_header`, `opens`). OCR is not needed to confirm the shop.

(b) **Order's row.** In the S 0x578 that follows, the row index i with item_id, price and bundles > 0. Row index =
screen slot - 1 in both buys, so the list order is the display order. bundles x per_bundle is what is left, and
bundles = 0 is sold out. The row to double-click is i (scroll position = i minus the rows shown above it).

(c) **Bought, and how many.** After the final Enter, check four messages in order:
1. Our C 0x182, with +6 = i and +7 = n: the client really sent the buy, for that row and that quantity.
2. S 0x7e with mask bit 18: the new mesos total. Cost = before - after.
3. S 0x72 with exclusive_request 1 and an op for the item id. Type 0 means a new slot, and qty is that slot's
   count. When it stacks onto a stack we already hold, the op is probably type 1 with the new total. Not seen:
   held_before was 0 both times.
4. The next S 0x578 for row i: bundles dropped by n. This is also true when someone else buys, so it is not proof on
   its own. 1+2+3 are ours only.

All of these arrived within 150 ms of the buy, compared with the 1.4 s "bought seen" and the 5.7 s mesos OCR
check in the trace.

(d) **Failures.** Seen: sold-out rows (bundles 0; three in Lawyers' list), and visit refusals (S 0x577 action 2,
result != 0, 10 B; codes 0x12 / 0x1d appear in client-server's scraper data). None of the following was seen. If a
buy is refused (sold out meanwhile, price changed, or the seller is gone), the likely signs are: no S 0x7e mesos and
no S 0x72 add, a non-zero second u32 in S 0x579 or an S 0x577 action 0 code (client-server: "non-zero shows the
message for that code"), and possibly an empty S 0x72 with exclusive_request 1. If we lack mesos or inventory room,
the client probably refuses locally, so no C 0x182 is sent at all: "no C 0x182 within ~1 s of the last Enter" =
not sent. All of this needs a recorded failure to confirm.

## Against packet_shop.py / packet_numbers.py

- The numbers it uses are right for this build: S 0x577 header (action 2, close = action 3), S 0x578 list, and
  C 0x181 actions 2 and 3 with the object id at +6. parse_header and parse_items parse all four lists here exactly.
- **packet_proxy keeps only the set's numbers.** The buyer's own recordings therefore lack C 0x182, S 0x7e, S 0x72,
  S 0x579 and S 0x576. To use them, add them to the 2026-11-24 set, e.g. client `shop_buy: 0x182` and server
  `own_stat_changed: 0x7E`, `inventory_operation: 0x72`, `shop_buy_result: 0x579`, `mini_room_member: 0x576`.
  LINE_KEYS then picks them up.
- `Feed._take` only takes an S 0x578 right after an S 0x577 action 2 (`pending`). The post-buy list, and any change
  while we are inside (another buyer), is dropped. Track the last list per open shop to fix this.
- `parse_items` ignores the list kind at +2: kind 1 (client-server: an update or sales log, never recorded) would be
  misread or refused. It also reads tab/position as unsigned (they are i16), which does no harm.
- The docstrings still use the 2026-11-18 numbers ("0x578, action 2" for the header, "0x579" for the list).
- `seller_id` is the seller's account number, not a character id (client-server marks it secret).
