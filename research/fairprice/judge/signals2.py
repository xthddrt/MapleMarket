exec(open('signals.py').read().split("RUNS = {")[0])
import pickle
RUNS = {'B1': 'B1_median20', 'B2': 'B2_spec_blend', 'EWMA': 'robust_ewma_v2_flow', 'KAL': 'kalman_smooth_q0.1_qb_kseg',
        'HIER': 'hier2_smoothest', 'CQ': 'cq_v4_outcomes_book_mix', 'KS': 'KS_v2', 'KSv0': 'KS_v0_noNXdrift'}
rows = []
for short, name in RUNS.items():
    P = pd.read_pickle(os.path.join(H, 'outputs', name, 'predictions.pkl'))
    G = grid.merge(P, on=['key', 't'], how='left')[['key', 'k', 'fair_log10', 'sigma_log10']]
    x = q.merge(G, left_on=['key', 'gk'], right_on=['key', 'k'], how='inner')
    x = x[np.isfinite(x.fair_log10)].copy()
    x['z'] = (x.lp - x.fair_log10) / x.sigma_log10
    for lab, sg in (('z<=-1.5', x[x.z <= -1.5]), ('z<=-1.5 first6h', x[(x.z <= -1.5) & (x.t < T_START + .25)]),
                    ('z<=-1.5 last6h', x[(x.z <= -1.5) & (x.t >= T_START + .25)]),
                    ('z<=-1.5 NX', x[(x.z <= -1.5) & (x.segment == 'Cash/NX')]),
                    ('z>=+1.5 NX (sell side)', x[(x.z >= 1.5) & (x.segment == 'Cash/NX')]),
                    ('all asks', x)):
        y = sg.dropna(subset=['fut_all'])
        fe = y.fut_all - y.fair_log10                       # fair error at the signal (future median sale - fair)
        claimed = y.fair_log10 - y.lp; real = y.fut_all - y.lp
        rows.append(dict(model=short, set=lab, n=len(sg), n_fut=len(y), fair_err_med=fe.median(), fair_err_mean=fe.mean(),
                         fair_err_mad=(fe - fe.median()).abs().median(),
                         realised_over_claimed=np.median(real / claimed) if lab != 'all asks' else np.nan,
                         real_ge_1sig=((real) >= y.sigma_log10).mean(),
                         sold=sg.sold[sg.resolved].mean()))
R = pd.DataFrame(rows)
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30)
print(R.round(3).to_string(index=False)); R.to_csv(os.path.join(J, 'signals_fairerr.csv'), index=False)
