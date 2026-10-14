import json, os, sys, sqlite3
import numpy as np, pandas as pd
ROOT='/Users/sallyliu/MapleMarket'
sys.path.insert(0, ROOT); sys.path.insert(0, ROOT+'/research/optimize')
HERE=os.path.dirname(os.path.abspath(__file__))
P1='/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule'
buy=json.load(open(f'{HERE}/buy_ids.json'))
nxl=json.load(open(f'{HERE}/nx_trade.json'))['labels']
UNTR={k for k,v in nxl.items() if v['untradable']}
SCROLLS={k for k,v in buy.items() if v=='stat scroll' and 2040000<=int(k)<=2049999}
NX={k for k,v in buy.items() if v=='NX'} - UNTR
TRADED=SCROLLS|NX
def jd2ts(t): return pd.to_datetime((np.asarray(t)-2440587.5)*86400, unit='s', utc=True)
def deals(traded=True):
    d=pd.read_pickle(f'{P1}/ops_measure/deals_mapped.pkl')
    d['key']=d.key.astype(str)
    d['traded']=d.key.isin(TRADED)
    return d[d.traded].copy() if traded else d
def readings(traded=True):
    r=pd.read_pickle(f'{ROOT}/research/optimize/mesos_filter_out/readings.pkl')
    r['key']=r.key.astype(str)
    return r[r.key.isin(TRADED)].copy() if traded else r
def crawls(): return pd.read_pickle(f'{P1}/ops_measure/crawls.pkl')
def feed_params():
    return json.load(open(f'{ROOT}/central/mesos_filter_params.json'))
