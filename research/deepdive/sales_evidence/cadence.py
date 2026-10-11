"""Room revisit cadence in the test window, and the observability horizon (a sale after a room's last visit is never seen)."""
import numpy as np, pandas as pd
from q import q, T_END
c = q("""select id, channel, room, julianday(started_at) t, finished_all, channel_confirmed from crawls where started_at is not null""")
c = c.sort_values('t')
T0 = T_END - 0.5
rows = []
for (ch, rm), g in c.groupby(['channel', 'room']):
    t = g.t.values
    tt = t[t >= T0 - 0.25]
    gaps = np.diff(t[t >= T0 - 0.5]) * 24
    rows.append(dict(channel=ch, room=rm, crawls_total=len(t), crawls_test=(t >= T0).sum(), first=t.min(), last_h_before_end=(T_END - t.max()) * 24,
                     med_gap_h=np.median(gaps) if len(gaps) else np.nan, max_gap_h=gaps.max() if len(gaps) else np.nan,
                     before_test=(t < T0).sum()))
r = pd.DataFrame(rows)
print('rooms with any crawl:', len(r), ' rooms with crawls before the test window:', (r.before_test > 0).sum())
print(r[['crawls_test', 'last_h_before_end', 'med_gap_h', 'max_gap_h']].describe(percentiles=[.1, .25, .5, .75, .9]).round(2).to_string())
print('rooms with 0 crawls in test window:', (r.crawls_test == 0).sum())
r.to_csv('room_cadence.csv', index=False)
# share of test-window time each room is "observable": for a sale at time t to be seen, the room must be crawled after t.
grid = np.linspace(T0, T_END, 49)
obs = [(r_last := None) for _ in []]
lasts = T_END - r.last_h_before_end / 24
frac = [(lasts > t).mean() for t in grid]
print('\nshare of rooms visited again after time t (t = hours since test start):')
for h, f in zip((grid - T0) * 24, frac):
    if abs(h - round(h)) < 1e-6: print(f'  {h:4.0f} h: {f:.2f}')
