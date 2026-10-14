import sqlite3, pandas as pd, numpy as np, json, sys
D=sys.argv[1]
c=sqlite3.connect('file:/Users/sallyliu/MapleMarket/central/research.db?mode=ro',uri=True)
inv=pd.read_sql('select * from inventory order by id',c)
fg=pd.read_pickle('/Users/sallyliu/MapleMarket/research/optimize/mesos_filter_out/fair_grid.pkl')
grid=fg['grid']
def fair(item_id, ts):
    k=str(item_id)
    if k not in fg['fair']: return np.nan
    jd=ts.timestamp()/86400+2440587.5
    i=min(max(np.searchsorted(grid,jd)-1,0),len(grid)-1)
    return 10**fg['fair'][k][i]
# median sale price fallback (last 3 days)
sales=pd.read_sql("select item_id, unit_price*1.0/bundle_size p, seen_at from sales where item_id is not null and seen_at>='2026-10-11'",c)
med=sales.groupby('item_id').p.median()
def units(r):
    out={}
    for it in json.loads(r['items']):
        if it.get('item_id') is None: continue
        out[it['item_id']]=out.get(it['item_id'],0)+(it.get('units') or 0)
    return out
pairs=[(1,2),(3,4),(5,7),(8,9),(10,11),(12,13)]
rows=[]
for a,b in pairs:
    ra=inv[inv.id==a].iloc[0]; rb=inv[inv.id==b].iloc[0]
    ta=pd.Timestamp(ra.taken_at); tb=pd.Timestamp(rb.taken_at)
    ua,ub=units(ra),units(rb)
    sold={k:ua[k]-ub.get(k,0) for k in ua if ua[k]-ub.get(k,0)>0}
    gained={k:ub[k]-ua.get(k,0) for k in ub if ub[k]-ua.get(k,0)>0}
    val=0; vmiss=0
    for k,u in sold.items():
        f=fair(k,ta)
        if np.isnan(f): f=med.get(k,np.nan)
        if np.isnan(f): vmiss+=u
        else: val+=u*f*0.94*0.97
    rows.append(dict(sess=f'{a}->{b}',start=ta.strftime('%m-%d %H:%M'),hours=(tb-ta).total_seconds()/3600,units_start=sum(ua.values()),units_sold=sum(sold.values()),proceeds_est=round(val),units_no_price=vmiss,gained=sum(gained.values())))
df=pd.DataFrame(rows); print(df.to_string()); print('Oct 12 sessions total: hours %.2f units %d proceeds_est %.0f -> %.0f/h' % (df.hours.sum(), df.units_sold.sum(), df.proceeds_est.sum(), df.proceeds_est.sum()/df.hours.sum()))
