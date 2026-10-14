"""The traded set (owner's data rule 2026-10-13 22:05): buy_ids scrolls (2040000-2049999) + buy_ids NX minus untradable."""
import sqlite3, json, sys, os
sys.path.insert(0, '/Users/sallyliu/MapleMarket')
import trade_items
S = os.path.dirname(os.path.abspath(__file__))
DB = '/Users/sallyliu/MapleMarket/central/research.db'
def traded():
    db = sqlite3.connect(f'file:{DB}?mode=ro', uri=True)
    ids = trade_items.buy_ids(db)
    lab = json.load(open(os.path.join(S, 'nx_trade.json')))['labels']
    unt = {int(k) for k, v in lab.items() if v.get('untradable')}
    sc = {i for i, k in ids.items() if k == 'stat scroll' and 2040000 <= i <= 2049999}
    nx = {i for i, k in ids.items() if k == 'NX' and i not in unt}
    return sc, nx, unt
if __name__ == '__main__':
    sc, nx, unt = traded()
    lab = json.load(open(os.path.join(S, 'nx_trade.json')))['labels']
    print('scrolls', len(sc), 'nx', len(nx), 'untradable', len(unt), [lab[str(u)]['name'] for u in unt])
    json.dump({'scrolls': sorted(sc), 'nx': sorted(nx), 'untradable': sorted(unt)}, open(os.path.join(S, 'traded.json'), 'w'))
