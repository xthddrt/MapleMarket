"""The owner's listing table (owner, 2026-10-14: "a list of all items i bought and price i paid for and is being list for
sale price on both desk1 and desk2 ... also add a roi column. and save the format that that is the table format when i
ask for that in future"): per store, every listing of its last opening (its PLAN lines: desk1's from its runner log on
the server, pc_share; desk2's from this PC's newest crawl log that has one), as a markdown table:

    Item | Units | Paid each | Listed at | Fair | Back after fee | Profit if all sell | ROI

Paid each = the average cost per unit (the buy log, swaps at the giver's cost); Back after fee = units x listed price
less the 3% fee; Profit = back - units x paid; ROI = profit / (units x paid). A total row per store, then both together.

    .venv/Scripts/python.exe research/automation/listing_table.py
"""
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
PAT = re.compile(r"^(NX|scroll)\s+(.+?)\s+x(\d+)\s+at\s+([\d,]+) \(fair ([\d,]+), cost ([\d,]+), back ([\d,]+), "
                 r"profit (-?[\d,]+)\)")
HEAD = re.compile(r"PLAN: (\d+) listings, priced at fair x ([\d.]+) \(channel (\d+) room (\d+)\)")
num = lambda s: int(s.replace(",", ""))


def parse(lines):
    """(the plan's header (n, factor, channel, room) or None, its rows) of the LAST plan in lines."""
    start = max((i for i, l in enumerate(lines) if HEAD.search(l)), default=None)
    if start is None:
        return None, []
    head = HEAD.search(lines[start]).groups()
    rows = []
    for l in lines[start + 1:start + 40]:
        m = PAT.match(l.strip())
        if m:
            k, name, u, price, fair, cost, back, prof = m.groups()
            rows.append({"kind": k, "name": name, "units": int(u), "price": num(price), "fair": num(fair),
                         "cost": num(cost), "back": num(back), "profit": num(prof)})
        elif rows and not l.strip().startswith(("NX", "scroll")):
            break
    return head, rows


def desk1():
    import pc_share
    return parse([line for _, _, line in pc_share.log_lines("desk1", 20000)])


def desk2():
    for f in sorted(glob.glob(os.path.join(ROOT, "logs", "crawl_*.log")), key=os.path.getmtime, reverse=True):
        head, rows = parse(open(f, encoding="utf-8", errors="replace").read().splitlines())
        if rows:
            return head, rows
    return None, []


def table(title, head, rows):
    out = [f"**{title}**" + (f": channel {head[2]} room {head[3]}, priced at {head[1]} x fair" if head else ""), "",
           "| Item | Units | Paid each | Listed at | Fair | Back after fee | Profit if all sell | ROI |",
           "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        paid = r["units"] * r["cost"]
        out.append(f"| {'NX: ' if r['kind'] == 'NX' else ''}{r['name']} | {r['units']} | {r['cost']:,} | {r['price']:,} | "
                   f"{r['fair']:,} | {r['back']:,} | {r['profit']:+,} | {r['profit'] / paid:+.0%} |" if paid else "")
    paid = sum(r["units"] * r["cost"] for r in rows)
    back, prof = sum(r["back"] for r in rows), sum(r["profit"] for r in rows)
    out.append(f"| **Total** | **{sum(r['units'] for r in rows)}** | **{paid:,} paid** | | | **{back:,}** | **{prof:+,}** | "
               f"**{prof / paid:+.0%}** |" if paid else "| **Total** | 0 | | | | | | |")
    return "\n".join(out), paid, back, prof


if __name__ == "__main__":
    total = [0, 0, 0]
    for title, (head, rows) in (("Thrifty (desk1)", desk1()), ("AMWF (desk2)", desk2())):
        text, paid, back, prof = table(title, head, rows)
        print(text, "\n")
        total = [total[0] + paid, total[1] + back, total[2] + prof]
    if total[0]:
        print(f"**Both stores:** {total[0]:,} paid, {total[1]:,} back after fees if all sells, {total[2]:+,} profit "
              f"(ROI {total[2] / total[0]:+.0%})")
