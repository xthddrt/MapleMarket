import sys,re
K=['fold','meanAE','medAE_pct','bias_mean','IS80','cov1','jumps12','step_p99','max_step','moves1h12','excessTV','sig_jumps12','step2h','step4h','step6h','vs_base','vs_base_lo','vs_base_hi']
for line in sys.stdin:
    d=dict(re.findall(r'(\w+)=(\S+)', line)); n=line.split()[0]
    if 'fold' not in d: print(line[:300]); continue
    print(f'{n:22s}', ' '.join(f'{k[:8]}={d.get(k)}' for k in K))
