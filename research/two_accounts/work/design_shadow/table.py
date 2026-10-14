"""Highest price paid (fraction of fair, and mesos) under  0.97 x SP(F) - p >= A + k p,  p <= 0.75 F."""
import sys, json
sys.path.insert(0, '/Users/sallyliu/MapleMarket'); import buy_rule as BR
FAIRS = [2000, 5000, 10000, 20000, 50000, 100000, 250000, 500000, 1000000]
def pmax(F, k, A):
    v = (0.97 * BR.store_price(F, 0.94) - A) / (1 + k)
    v = min(v, 0.75 * F)
    return None if v <= 0 else int(v)
def row(k, A):
    out = []
    for F in FAIRS:
        p = pmax(F, k, A)
        out.append('never' if p is None else f'{p / F:.2f} ({p:,})' + ('c' if p == int(0.75 * F) else ''))
    return out
if __name__ == '__main__':
    for spec in json.loads(sys.argv[1]):
        lab, k, A = spec
        print('| ' + lab + ' | ' + ' | '.join(row(k, A)) + ' |')
