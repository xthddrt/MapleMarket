"""The premise: do the no-order trades come from shops we saw being set up at the room's visit before? (Q/data.json)"""
import json, collections
Q = "/tmp/claude-1000/s/478660907750/scratchpad/q"
D = json.load(open(f"{Q}/data.json"))
deals = D["deals"]
M = lambda x: f"{x / 1e6:6.1f}M"
def table(title, groups):
    print(f"\n{title}\n{'':<44}{'deals':>6}{'missed':>8}{'caught':>8}{'profit':>9}{'missed':>9}{'share of all missed profit':>28}")
    tot_m = sum(d["profit"] for d in deals if d["cls"] == "missed")
    for name, g in groups:
        if not g: continue
        m = [d for d in g if d["cls"] == "missed"]
        print(f"{name:<44}{len(g):>6}{len(m):>8}{1 - len(m) / len(g):>8.0%}{M(sum(d['profit'] for d in g)):>9}{M(sum(d['profit'] for d in m)):>9}"
              f"{sum(d['profit'] for d in m) / tot_m:>20.0%}")
setup = [d for d in deals if d["seen_before"]]
new = [d for d in deals if not d["seen_before"]]
table("deals since 5 PM by what the room's visit before showed", [
    ("all", deals), ("shop listed, not open yet (being set up)", setup), ("shop not there at the visit before", new)])
gap = lambda d: (d["visit_t"] - d["prev_t"]) / 60 if d["prev_t"] else 99
table("... by minutes since the room's visit before", [(f"{a}-{b} min", [d for d in deals if a <= gap(d) < b]) for a, b in
      ((0, 1.5), (1.5, 2.5), (2.5, 3.5), (3.5, 5), (5, 8), (8, 15), (15, 999))])
table("... shops seen being set up: by minutes since the visit before", [(f"{a}-{b} min", [d for d in setup if a <= gap(d) < b]) for a, b in
      ((0, 1.5), (1.5, 2.5), (2.5, 3.5), (3.5, 5), (5, 8), (8, 999))])
table("... shops not there at the visit before: by minutes since it", [(f"{a}-{b} min", [d for d in new if a <= gap(d) < b]) for a, b in
      ((0, 1.5), (1.5, 2.5), (2.5, 3.5), (3.5, 5), (5, 8), (8, 999))])
table("... shops seen being set up: by visits it was seen at, not open", [(f"{n} visit(s)", [d for d in setup if d["n_unread"] == n]) for n in (1, 2, 3)] +
      [("4+ visits", [d for d in setup if d["n_unread"] >= 4])])
since = lambda d: (d["visit_t"] - d["t_first"]) / 60
table("... shops seen being set up: by minutes since the FIRST sighting", [(f"{a}-{b} min", [d for d in setup if a <= since(d) < b]) for a, b in
      ((0, 2), (2, 3), (3, 4), (4, 6), (6, 10), (10, 30), (30, 9999))])
half = D["T0"] + (D["t_end"] - D["T0"]) / 2
table("... by half of the window", [("first half, set up", [d for d in setup if d["t"] < half]), ("first half, not there", [d for d in new if d["t"] < half]),
                                     ("second half, set up", [d for d in setup if d["t"] >= half]), ("second half, not there", [d for d in new if d["t"] >= half])])
g = sorted(gap(d) for d in deals)
print("\nminutes since the room's visit before, deals: 25%% %.1f  median %.1f  75%% %.1f  90%% %.1f" % tuple(g[int(len(g) * q)] for q in (.25, .5, .75, .9)))
print("biggest missed:", [(d["name"][:22], round(d["profit"] / 1e3), d["seen_before"], round(gap(d), 1)) for d in sorted(deals, key=lambda d: -d["profit"] * (d["cls"] == "missed"))[:8]])
