"""Load NX box (gachapon) rates into market.db, for pricing NX items by how hard they are to get.

Source: data/nx_box_rates.txt, copied from Nexon's official rate posts (URLs kept per box).

Tables:
    nx_boxes       one row per box: price per draw (cheapest bundle) and its currency
    nx_box_items   one row per possible draw: rate, how rare it is within its pool, and the
                   expected cost of getting that one item by opening boxes (cost per draw / rate)
View:
    sales_nx       every sale of a box item, with its box, rate, rarity and expected cost, and
                   mesos paid per unit of box currency (an NX:meso data point per sale)

    python build_nx_boxes.py
"""
import os
import re
import sqlite3
import statistics

ROOT = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(ROOT, "data", "nx_box_rates.txt")
DB_PATH = os.path.join(ROOT, "market.db")


def parse(path):
    """[(box dict, [(pool, item_name, rate_percent)])]"""
    boxes = []
    pool = None
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if not line or line.startswith("#"):
            continue
        if line.startswith("== "):
            name, url, prices = line[3:].split(" | ")
            offers = [re.fullmatch(r"(\d+) for (\d+) (.+)", p.strip()).groups() for p in prices.split(",")]
            currencies = {c for _, _, c in offers}
            assert len(currencies) == 1, line
            per_draw = min(int(p) / int(n) for n, p, _ in offers)
            single = next((int(p) for n, p, _ in offers if n == "1"), None)
            bulk = [(int(n), int(p)) for n, p, _ in offers if n != "1"]
            boxes.append(({"box_name": name, "url": url, "currency": currencies.pop(), "price_1": single,
                           "bulk_count": bulk[0][0] if bulk else None, "bulk_price": bulk[0][1] if bulk else None,
                           "cost_per_draw": per_draw}, []))
        elif line.startswith("-- "):
            pool = line[3:]
        else:
            item, rate = line.split("\t")
            boxes[-1][1].append((pool, item, float(rate.rstrip("%"))))
    return boxes


def build(db):
    db.executescript("""
        DROP VIEW IF EXISTS sales_nx;
        DROP TABLE IF EXISTS nx_box_items;
        DROP TABLE IF EXISTS nx_boxes;
        CREATE TABLE nx_boxes (
            box_name TEXT PRIMARY KEY,
            box_item_id INTEGER,      -- the box itself in game_items, when it is an item
            url TEXT,                 -- where the rates came from
            currency TEXT,            -- NX, or e.g. Aurora Stamps
            price_1 INTEGER,          -- price of one draw
            bulk_count INTEGER,       -- bulk offer, e.g. 11 for 35,000 NX
            bulk_price INTEGER,
            cost_per_draw REAL        -- cheapest price per draw
        );
        CREATE TABLE nx_box_items (
            box_name TEXT REFERENCES nx_boxes(box_name),
            pool TEXT,                -- which list it draws from (e.g. Male Hair Styles; All)
            item_name TEXT,
            item_id INTEGER,          -- game_items.item_id
            rate REAL,                -- percent chance per draw
            rarity_rank INTEGER,      -- 1 = rarest in its pool (equal rates share a rank)
            rate_vs_median REAL,      -- rate / the pool's median rate: below 1 = rarer than a typical draw
            pool_size INTEGER,
            expected_cost REAL,       -- box currency spent on average to draw this item: cost_per_draw / rate
            currency TEXT
        );
        CREATE INDEX idx_nx_box_items_name ON nx_box_items(item_name);
    """)
    for box, draws in parse(SOURCE):
        row = db.execute("SELECT item_id FROM game_items WHERE name = ? ORDER BY is_cash DESC",
                         (box["box_name"],)).fetchone()
        db.execute("INSERT INTO nx_boxes VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                   (box["box_name"], row[0] if row else None, box["url"], box["currency"], box["price_1"],
                    box["bulk_count"], box["bulk_price"], box["cost_per_draw"]))
        for pool in dict.fromkeys(p for p, _, _ in draws):
            rates = [r for p, _, r in draws if p == pool]
            ranks = {r: i for i, r in enumerate(sorted(set(rates)), 1)}
            median = statistics.median(rates)
            for p, item, rate in draws:
                if p != pool:
                    continue
                row = db.execute("SELECT item_id FROM game_items WHERE name = ? ORDER BY is_cash DESC",
                                 (item,)).fetchone()
                db.execute("INSERT INTO nx_box_items VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                           (box["box_name"], pool, item, row[0] if row else None, rate, ranks[rate],
                            rate / median, len(rates), box["cost_per_draw"] / (rate / 100), box["currency"]))
    db.executescript("""
        CREATE VIEW sales_nx AS
            SELECT s.*, b.box_name, b.pool, b.rate, b.rarity_rank, b.pool_size, b.rate_vs_median,
                   b.currency AS box_currency, x.cost_per_draw, b.expected_cost,
                   1.0 * s.mesos / s.quantity AS mesos_each,
                   1.0 * s.mesos / s.quantity / b.expected_cost AS mesos_per_box_currency
            FROM sales s
            JOIN nx_box_items b ON b.item_name = s.item_name
            JOIN nx_boxes x ON x.box_name = b.box_name;
    """)
    db.commit()


def main():
    db = sqlite3.connect(DB_PATH)
    build(db)
    for name, currency, per_draw, n, total in db.execute(
            "SELECT b.box_name, b.currency, b.cost_per_draw, COUNT(*), SUM(i.rate) FROM nx_boxes b "
            "JOIN nx_box_items i USING (box_name) GROUP BY b.box_name ORDER BY b.rowid"):
        print(f"{name:<34} {per_draw:>8,.0f} {currency:<14} per draw  {n:>3} draws  rates sum {total:.2f}%")
    missing = db.execute("SELECT box_name, item_name FROM nx_box_items WHERE item_id IS NULL").fetchall()
    print("draws not found in the game data:", missing or "none")
    n, items = db.execute("SELECT COUNT(*), COUNT(DISTINCT item_name) FROM sales_nx").fetchone()
    print(f"sales of box items: {n} ({items} different items)")


if __name__ == "__main__":
    main()
