"""Pre-test validation of fair_v3 (item-keyed events). Never touches the test window.

Fold B: fit on events known before Tc - 0.5, score [Tc - 0.5, Tc);  Fold A: fit before Tc - 1.0, score
[Tc - 1.0, Tc - 0.5)  (Tc = T_END - 0.5, the test start). Scored with the harness's metric functions,
plus noise metrics and two probes on 12 busy non-NX items from fold start + 4 h:
  step: all sales and quotes +0.1 log10 (+26 %) from t0;  ramp: +log10(1.3) * min((t - t0)/0.5 d, 1)
  (a linear +30 % over 12 h). Reported: the absorbed share (fair change / true change) at +1/2/4/6/8 h.
The fold, scoring, probe and paired code is harness/folds.py, shared with fairprice/validate.py (code review 4.3).

    $PY work_v3/validate_v3.py '{"alpha": 0.05}' [name]           # fair_v3 configuration, both folds
    $PY work_v3/validate_v3.py --model fair_v2 '{}' fair_v2         # a reference
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common  # noqa: E402  (sets harness paths)
import data  # noqa: E402
import folds as FO  # noqa: E402  (the shared fold / probe / paired code, also used by fairprice/validate.py)

LOG = os.path.join(HERE, 'validate_v3.jsonl')
FOLDS = FO.FOLDS
HRS, STEP, RAMP = FO.HRS, FO.STEP, FO.RAMP
_F = FO.Folds(common.item_ev)
predict_all, noise_metrics, shift_fn, probe, paired = FO.predict_all, FO.noise_metrics, FO.shift_fn, FO.probe, FO.paired


def events(f):
    return _F.events(f)


def fold_queries(f):
    return _F.queries(f)


def score(make, f='B', probes=True):
    return FO.score(make, _F, f, probes=('step', 'ramp') if probes else ())


_REF = {}


def reference(f, which='fair_v2'):
    """The reference model's scored fold sales (cached in work_v3/cache, stamped with the snapshot's fingerprint and
    the fold: rebuilt when either differs)."""
    path = os.path.join(common.CACHE, f'ref_{which}_{f}.pkl')
    if (which, f) not in _REF:
        what = f'ref {which} fold {f} {FOLDS[f][0]!r} {FOLDS[f][1]!r} / {common.EV_VERSION}'
        _REF[(which, f)] = data.cached(path, what, lambda: score(lambda: common.make(which), f, probes=False)[1])
    return _REF[(which, f)]


def run(kw, name=None, which='fair_v3', folds=('B', 'A'), log=True, probes=True):
    out = []
    for f in folds:
        r, Sv = score(lambda: common.make(which, kw), f, probes=probes)
        for ref in ('fair_v2', 'B2'):
            d, lo, hi = paired(Sv, reference(f, ref))
            r[f'vs_{ref}'], r[f'vs_{ref}_lo'], r[f'vs_{ref}_hi'] = d, lo, hi
        r.update(name=name or json.dumps(kw), model=which, kw=kw)
        out.append(r)
        if log:
            with open(LOG, 'a') as fh:
                fh.write(json.dumps(r, default=float) + '\n')
    return out


KEYS = ['fold', 'medAE_pct', 'meanAE', 'bias_mean', 'cov1', 'cov2', 'IS80', 'mAE_Cash/NX', 'mAE_Equip', 'nx_blocks',
        'step_p99', 'tv12', 'jumps12', 'max_step', 'sig_jumps12', 'moves1h12', 'excessTV', 'step2h', 'step6h',
        'ramp2h', 'ramp6h', 'vs_fair_v2', 'vs_fair_v2_lo', 'vs_fair_v2_hi', 'vs_B2', 'sec']


def fmt(r):
    return ' '.join(f'{k}={r[k]:.4g}' if isinstance(r.get(k), float) else f'{k}={r.get(k)}' for k in KEYS if k in r)


if __name__ == '__main__':
    args = sys.argv[1:]
    which = 'fair_v3'
    if args and args[0] == '--model':
        which, args = args[1], args[2:]
    kw = json.loads(args[0]) if args else {}
    name = args[1] if len(args) > 1 else None
    for r in run(kw, name, which):
        print(name or kw, fmt(r))
