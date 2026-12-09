"""New items since the data began (2026-11-10): each item's sales with the fair just before each (the server's Fair tab
history, rebuilt with today's formula), its first sale (the new-NX cut's clock), and its launch kind."""
import json, os, math, glob, bisect, datetime as dt
from collections import defaultdict

H = os.path.dirname(os.path.abspath(__file__))
HOUR, DAY = 3_600_000, 86_400_000
CST = dt.timezone(dt.timedelta(hours=-6))

feed = json.load(open(f'{H}/feed_web/items.json'))
FIRST_MS = 1794286858000                     # the data's first sale (fair_web meta first_ms)
items = {r['key']: r for r in feed['items']}
boxes = json.load(open(f'{H}/nx_boxes.json'))   # (the NX crates and their pieces, from the Cash Shop data)
box_of = {}
for b in boxes:
    if b.get('item_id'):
        box_of.setdefault(str(b['item_id']), (b['box'], b['sold_from']))


def hist(key):
    f, s = [], []
    p = f'{H}/fair_web/hist/{key}.jsonl'
    if not os.path.exists(p):
        return f, s
    for line in open(p):
        d = json.loads(line)
        f += d.get('f', []); s += d.get('s', [])
    f.sort(key=lambda x: x[0]); s.sort(key=lambda x: x[0])
    return f, s


def fair_at(fpts, ts, t):
    """The fair as of t: the newest line point at or before t (None before the first)."""
    i = bisect.bisect_right(ts, t) - 1
    return fpts[i][1] if i >= 0 else None


def is_nx(r):
    return r.get('kind') == 'NX piece' and r.get('group', 'NX') == 'NX'


def cut_share(h):
    return 1 - 0.5 * 0.5 ** (h / 12.0)


def when(ms):
    return dt.datetime.fromtimestamp(ms / 1000, CST).strftime('%m-%d %H:%M')


def load():
    out = {}
    for key, r in items.items():
        if not r.get('first_seen_ms'):
            continue
        f, s = hist(key)
        if not s:
            continue
        first = s[0][0]
        b = box_of.get(key)
        launch = None
        if b and b[1] and is_nx(r):
            lm = dt.datetime.fromisoformat(b[1]).replace(tzinfo=CST).timestamp() * 1000
            if lm > FIRST_MS + 3 * DAY and first - lm < 3 * DAY:
                launch = b[0]
        out[key] = dict(name=r['name'], nx=is_nx(r), kind=r.get('kind'), group=r.get('group'), first=first,
                        fs=r['first_seen_ms'], box=b[0] if b else None, launch=launch, f=f, ft=[x[0] for x in f], s=s,
                        fair_now=r.get('fair'), n_sales=r.get('n_sales'))
    return out
