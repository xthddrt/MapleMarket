"""Run the smoothness judge's controlled probes (judge/probe.py, unmodified) for fair_v2; output in work/probe."""
import sys
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/judge')
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice')
import probe
probe.OUT = '/Users/sallyliu/MapleMarket/research/fairprice/work/probe'
from fair_v2 import FairModel
probe.MODELS['V2'] = lambda: FairModel()
probe.MODELS['V2_noguard'] = lambda: FairModel(ad_h=0.0)
probe.MODELS['V2_G0'] = lambda: FairModel(lam_mode='market', lam_hl_h=3.0, state_var=False, idx_groups=('Cash/NX','Etc','Use','Equip','Setup'), ad_h=0.0, tau_out_h=0.0, tau_sig_h=0.0, cal_target=0.683)
probe.run(sys.argv[1])
