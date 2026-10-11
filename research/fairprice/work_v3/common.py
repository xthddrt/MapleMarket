"""The harness on item-keyed events (key = item_id; stat buckets merged), for fair_v3 and like-for-like
re-scores of fair_v2 / B0 / B1 / B2. Same universe and the same metric code as harness/evaluate.py; the
queries (>= 10 non-fat-finger sales of the item known before t) and outputs live under work_v3/.

    $PY work_v3/common.py fair_v3 [--audit-n 100] [--kwargs '{...}'] [--name X]
    $PY work_v3/common.py B0 | B1 | B2 | fair_v2
    $PY work_v3/common.py --compare

Caches (work_v3/cache[_<MM_TAG>]/events_item.pkl, queries_item.pkl, under MM_WORK/work_v3 when MM_WORK is set)
are stamped with the snapshot's fingerprint (harness data.cached) and rebuilt when it differs; outputs go to
work_v3/outputs[_<MM_TAG>] (code review 1.8 / 2.3).
"""
import argparse
import json
import os
import pickle
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FP = os.path.dirname(HERE)
sys.path.insert(0, FP)
sys.path.insert(0, os.path.join(FP, 'harness'))
import evaluate as E  # noqa: E402
import data  # noqa: E402
from data import load_events, Events, T_CUTOFF  # noqa: E402
import mm_paths  # noqa: E402  (data.py put research/ on sys.path)

_SUFFIX = '_' + mm_paths.TAG if mm_paths.TAG else ''
CACHE = os.path.join(mm_paths.work_dir(HERE, 'work_v3'), 'cache' + _SUFFIX)
EV_CACHE = os.path.join(CACHE, 'events_item.pkl')
EV_VERSION = 'item_events v2 / ' + data.EVENTS_VERSION     # (v2: t_known_max kept, fat-finger per item)
E.QCACHE = os.path.join(CACHE, 'queries_item.pkl')
E.QVERSION = 'queries_item v1 / ' + EV_VERSION
E.OUT = os.path.join(mm_paths.work_dir(HERE, 'work_v3'), 'outputs' + _SUFFIX)
BASE = ['B0_owner_mean_std', 'B1_median20', 'B2_spec_blend']
_EV = {}


def _build_item_ev():
    from fair_v3 import item_events
    ev = item_events(load_events(index=False))
    return ev.sales, ev.quotes, ev.keys


def _pickle_load(path):
    with open(path, 'rb') as f:
        return pickle.load(f)


def _pickle_dump(obj, path):
    with open(path, 'wb') as f:
        pickle.dump(obj, f, protocol=pickle.HIGHEST_PROTOCOL)


def item_ev():
    """The item-keyed events (cached, stamped; rebuilt from the harness events when the snapshot differs)."""
    if 'ev' not in _EV:
        s, q, k = data.cached(EV_CACHE, EV_VERSION, _build_item_ev, load=_pickle_load, dump=_pickle_dump)
        data.check_window(s, q)
        _EV['ev'] = Events(s, q, k)
    return _EV['ev']


def make(which, kw=None):
    kw = kw or {}
    if which == 'fair_v3':
        from fair_v3 import FairModel
        return FairModel(**kw)
    if which == 'fair_v2':
        from fair_v2 import FairModel
        return FairModel(**kw)
    from baselines import B0OwnerMeanStd, B1Median20, B2SpecBlend
    return {'B0': B0OwnerMeanStd, 'B1': B1Median20, 'B2': B2SpecBlend}[which](**kw)


def run(f, name, audit_n=100, baselines=BASE):
    ev = item_ev()
    Q = E.build_queries(ev)
    E.check_window(ev, Q)
    t0 = time.time()
    f.fit(ev.truncate(T_CUTOFF), T_CUTOFF)
    f.prepare(ev)
    tfit = time.time() - t0
    P, rt = E.run_forecaster(f, ev, Q['flat'], verbose=False)
    audit = E.causality_audit(f, ev, Q, P, n=audit_n) if audit_n else None
    R, md = E.evaluate(name, P, ev, Q, dist=getattr(f, 'dist', 'lognormal'), audit=audit, runtime=round(rt, 1),
                       baselines=baselines)
    print(f'{name}: fit+prepare {tfit:.1f} s, predict {rt:.1f} s'
          + (f", audit {audit['n_fail']}/{audit['n_checked']}, refit {audit['n_refit_fail']}/{audit['n_refit']}"
             f" ({audit['seconds']} s)" if audit else ''))
    return R, md


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('which', nargs='?')
    ap.add_argument('--kwargs', default='{}')
    ap.add_argument('--name')
    ap.add_argument('--audit-n', type=int, default=100)
    ap.add_argument('--compare', action='store_true')
    ap.add_argument('--rescore')
    a = ap.parse_args()
    if a.which:
        names = {'B0': 'B0_owner_mean_std', 'B1': 'B1_median20', 'B2': 'B2_spec_blend'}
        nm = a.name or names.get(a.which, a.which)
        run(make(a.which, json.loads(a.kwargs)), nm, audit_n=a.audit_n,
            baselines=[] if a.which in names else BASE)
    if a.rescore:
        ev = item_ev()
        E.load_events = lambda: ev
        E.rescore(a.rescore)
    if a.compare:
        E.compare()
