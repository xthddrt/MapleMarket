"""The smoothness judge's probes (judge/probe.py, unmodified) for the audited fair_v2; output in audit/probe."""
import sys
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice/judge')
sys.path.insert(0, '/Users/sallyliu/MapleMarket/research/fairprice')
import probe
probe.OUT = '/Users/sallyliu/MapleMarket/research/fairprice/audit/probe'
from fair_v2 import FairModel
probe.MODELS['V2audit'] = lambda: FairModel()
probe.run(sys.argv[1])
