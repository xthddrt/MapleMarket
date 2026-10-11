"""Factory: rebuild each selected candidate exactly as it was scored (fit on events truncated at T_CUTOFF)."""
import importlib.util, json, os, sys
H = '/Users/sallyliu/MapleMarket/research/fairprice/harness'
C = '/Users/sallyliu/MapleMarket/research/fairprice/candidates'
sys.path.insert(0, H)
from data import T_CUTOFF  # noqa


def _load(path, cls):
    sys.path.insert(0, os.path.dirname(path))
    spec = importlib.util.spec_from_file_location(os.path.splitext(os.path.basename(path))[0], path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return getattr(m, cls)


SPECS = {
    'B2': (H + '/baselines.py', 'B2SpecBlend', {}),
    'EWMA': (C + '/robust_ewma/model.py', 'RobustEWMA', {}),
    'KAL': (C + '/kalman/kalman.py', 'KalmanFair', dict(q_scale=0.1, fix_p=0.5, pd0_drift=1.6e-5, qd_min=1e-7,
            quote_bias_state=True, kappa_per_segment=True, load_params=C + '/kalman/params_pretest_qb.json', verbose=False)),
    'HIER': (C + '/hierarchical/hier2.py', 'Hier2Smooth', {}),
    'CQ': (C + '/censored_quotes/variants.py', 'CQ_OutcomesBookMix', {}),
    'KS': (C + '/kernel_smoother/kernel_smoother.py', 'KernelSmootherV2', {}),
}
SPECS['LEAK1H'] = (H + '/selftest.py', 'Leaky', {})
SPECS['LEAKVU'] = (H + '/selftest.py', 'LeakyValidUntil', {})
SAVED = {'B2': 'B2_spec_blend', 'EWMA': 'robust_ewma_v2_flow', 'KAL': 'kalman_smooth_q0.1_qb_kseg',
         'HIER': 'hier2_smoothest', 'CQ': 'cq_v4_outcomes_book_mix', 'KS': 'KS_v2'}


def build(name, ev):
    path, cls, kw = SPECS[name]
    f = _load(path, cls)(**kw)
    f.fit(ev.truncate(T_CUTOFF), T_CUTOFF)
    f.prepare(ev)
    return f
