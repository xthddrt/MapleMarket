"""The traded set: buy_ids restricted (scrolls 2040000-2049999; NX minus untradable labels)."""
import sqlite3, json, sys, os
sys.path.insert(0, '/Users/sallyliu/MapleMarket')
import trade_items
S = os.path.dirname(os.path.abspath(__file__))
DB = '/Users/sallyliu/MapleMarket/central/research.db'
def traded():
    db = sqlite3.connect(f'file:{DB}?mode=ro', uri=True)
    ids = trade_items.buy_ids(db)
    lab = json.load(open(os.path.join(S, 'nx_trade.json')))['labels']
    untr = {int(k) for k, v in lab.items() if v.get('untradable')}
    scrolls = {i for i, k in ids.items() if k == 'stat scroll' and 2040000 <= i <= 2049999}
    nx = {i for i, k in ids.items() if k == 'NX'} - untr
    other = {i: k for i, k in ids.items() if i not in scrolls and i not in nx}
    return scrolls, nx, untr, other
if __name__ == '__main__':
    s, n, u, o = traded()
    print(len(s), 'scrolls;', len(n), 'NX tradable-or-unknown;', len(u), 'untradable labels', sorted(u))
    print('other in buy_ids:', len(o), list(o.items())[:10])
