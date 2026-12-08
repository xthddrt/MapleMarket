"""When to look at a shop seen being set up: the formula. A shop first seen being set up at 0 opens at u with density
f(u) (F: share open by u, measured: setup_timing.py 12-05/06, and the live patrol's visits agree, patrol_live.py); a deal
in it lives L minutes (exponential) from the opening. A look at `a`:
    caught at the look  = integral_0^a f(u) exp(-(a - u) / L) du
    too early           = 1 - F(a)          (not open yet: left to the next full pass, G after the sighting)
    too late            = F(a) - caught     (opened and sold before the look)
All as shares of the shops that open at all (82% of those seen).   python look_time.py [L, default 2.0] [G, default 4.5]"""
import math, sys
L = float(sys.argv[1]) if len(sys.argv) > 1 else 2.0
G = float(sys.argv[2]) if len(sys.argv) > 2 else 4.5
PTS = [(0, 0), (1.3, .16), (2.3, .40), (3.4, .56), (4.8, .64), (5.4, .69), (6.3, .73), (7.8, .78), (10.3, .80), (30, .82)]
def F(a):
    for (x0, y0), (x1, y1) in zip(PTS, PTS[1:]):
        if a <= x1:
            return (y0 + (y1 - y0) * (a - x0) / (x1 - x0)) / .82
    return 1.0
def caught(looks, dt=0.01):                    # a deal read unsold, with looks at these minutes after the sighting
    looks, p, u = sorted(looks), 0.0, 0.0
    while u < looks[-1] - dt / 2:
        m = u + dt / 2
        p += (F(u + dt) - F(u)) * math.exp(-(next(t for t in looks if t >= m) - m) / L)
        u += dt
    return p
full = [G * k for k in range(1, 8)]
base = caught(full)
assert abs(caught([5.0], 0.001) - sum((F(u + .001) - F(u)) * math.exp(-(5 - u - .0005) / L) for u in [i * .001 for i in range(5000)])) < 1e-6
print(f"deal life {L} min, full pass every {G} min; with no extra look a deal in such a shop is read unsold {base:.0%} of the time")
print("look at   open by then   caught at the look   too early (still closed)   too late (sold)   caught in all, with the full passes   gain")
for a in (1, 1.5, 2, 2.5, 3, 3.5, 4):
    c = caught([a]); t = caught([a] + full)
    print(f"{a:>4} min{F(a):>13.0%}{c:>19.0%}{1 - F(a):>24.0%}{F(a) - c:>20.0%}{t:>27.0%}{t - base:>18.0%}")
print("a window (looks spread evenly inside it):")
for lo, hi in ((1, 2), (1.5, 2.5), (1.5, 3), (2, 3), (2.5, 3.5), (3, 4)):
    xs = [lo + (hi - lo) * (i + .5) / 10 for i in range(10)]
    print(f"  {lo} to {hi} min: caught in all {sum(caught([a] + full) for a in xs) / 10:.0%} (gain {sum(caught([a] + full) for a in xs) / 10 - base:+.0%}), "
          f"open at the look {sum(F(a) for a in xs) / 10:.0%}, too late {sum(F(a) - caught([a]) for a in xs) / 10:.0%}")
