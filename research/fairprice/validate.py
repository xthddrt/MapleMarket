"""Pre-test validation for fair_v2 (graft selection and tuning). Never touches the test window.

Fold B (primary):   fit on events known before Tc - 0.5, score [Tc - 0.5, Tc)        Tc = T_END - 0.5
Fold A (secondary): fit on events known before Tc - 1.0, score [Tc - 1.0, Tc - 0.5)
The folds, their queries, the scoring, the noise metrics, the step probe (+0.1 log10 = +26 % on 12 busy
non-NX keys from fold start + 4 h; the absorbed share of the step at +1/2/4/6/8 h) and the paired bootstrap
are harness/folds.py, shared with work_v3/validate_v3.py (code review 4.3). Since then both probe copies are
prepared with the fold's t_known_max (this file's own copy left it unset on the shifted copy).

    $PY validate.py '{"tau_out_h": 0.5}' [name]       # one configuration, both folds -> logs/validate.jsonl
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'harness'))
import folds as FO  # noqa: E402  (the shared fold / probe / paired code, also used by work_v3/validate_v3.py)
from data import load_events  # noqa: E402
from fair_v2 import FairModel  # noqa: E402

LOG = os.path.join(HERE, 'work', 'validate.jsonl')
FOLDS = FO.FOLDS
_F = FO.Folds(load_events)
paired = FO.paired


def events():
    """{'ev': the full events, 'B' / 'A': truncated at each fold's end} (kept for older callers)."""
    return {'ev': _F.events(), **{f: _F.events(f) for f in FOLDS}}


def fold_queries(f):
    return _F.queries(f)


def score(kw, f='B', model=None, probe=True):
    """fair_v2 (or `model`) on fold f; the step probe only, as FAIR_V2.md reports it."""
    return FO.score(lambda: model if model is not None else FairModel(**kw), _F, f,
                    probes=('step',) if probe else ())


_REF = {}


def reference(f):
    """The ungrafted base configuration of fair_v2 on fold f (for paired differences)."""
    if f not in _REF:
        _REF[f] = score(BASE, f, probe=False)[1]
    return _REF[f]


# HIER-faithful starting point (the judges' consensus winner, hier2_smoothest, re-implemented in fair_v2):
# market-wide 3 h seen share, 30-minute book ticks with a hard 6 h window, no state variance in sigma,
# an index for every group. Grafts are tested one at a time against it.
HIER = {'lam_mode': 'market', 'lam_hl_h': 3.0, 'book_mode': 'tick', 'age_cap_h': 6.0, 'rate_h': 0,
        'state_var': False, 'idx_groups': ['Cash/NX', 'Etc', 'Use', 'Equip', 'Setup'], 'ad_h': 0.0,
        'tau_out_h': 0.0, 'tau_sig_h': 0.0, 'cal_target': 0.683}
BASE = HIER


def run(kw, name=None, folds=('B', 'A'), log=True, probe=True):
    out = []
    for f in folds:
        r, Sv = score(kw, f, probe=probe)
        d, lo, hi = paired(Sv, reference(f))
        r.update(vs_base=d, vs_base_lo=lo, vs_base_hi=hi, name=name or json.dumps(kw), kw=kw)
        out.append(r)
        if log:
            os.makedirs(os.path.dirname(LOG), exist_ok=True)
            with open(LOG, 'a') as fh:
                fh.write(json.dumps(r, default=float) + '\n')
    return out


def fmt(r):
    keys = ['fold', 'medAE_pct', 'meanAE', 'bias_mean', 'cov1', 'cov2', 'IS80', 'pit_maxdev', 'medAE_seen',
            'medAE_sofs', 'nx_blocks', 'step_p99', 'tv12', 'jumps12', 'max_step', 'sig_jumps12', 'moves1h12',
            'excessTV', 'step1h', 'step2h', 'step4h', 'step6h', 'step8h', 'vs_base', 'vs_base_lo', 'vs_base_hi', 'sec']
    return ' '.join(f'{k}={r[k]:.4g}' if isinstance(r.get(k), float) else f'{k}={r.get(k)}' for k in keys if k in r)


if __name__ == '__main__':
    kw = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}
    name = sys.argv[2] if len(sys.argv) > 2 else None
    for r in run(kw, name):
        print(name or kw, fmt(r))
