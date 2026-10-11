"""How often does one seller have two live readings in the as-of book (both counted in Q / channel_min / queue)?"""
import numpy as np
import pandas as pd
R = '/Users/sallyliu/MapleMarket/'
T_END = 2461324.2639930556; T_START = T_END - 0.5
ev = pd.read_pickle(R + 'research/deepdive/quotes/quote_events.pkl')
scans = ev.drop_duplicates('scan_id')[['scan_id', 'who', 't', 'valid_until', 'channel', 'room', 'session_id', 'outcome', 'next_moved']]
rng = np.random.default_rng(0)
tot_live = 0; tot_dup = 0; same_room = 0; diff_session = 0; n = 300
kinds = []
for t in rng.uniform(T_START, T_END, n):
    live = scans[(scans.t < t) & ~(scans.valid_until <= t) & ((t - scans.t) * 24 <= 3)]
    tot_live += live.who.nunique()
    for w, g in live.groupby('who'):
        if len(g) > 1:
            tot_dup += 1
            g = g.sort_values('t')
            same_room += int(g[['channel', 'room']].drop_duplicates().shape[0] == 1)
            kinds.append(tuple(g.outcome.fillna('NA')))
print(f'live sellers per t: {tot_live/n:.0f}; sellers with 2+ live readings per t: {tot_dup/n:.2f} '
      f'({tot_dup/tot_live:.2%}); of those in the same channel+room: {same_room/max(tot_dup,1):.0%}')
print(pd.Series([k[0] for k in kinds]).value_counts().to_dict())
