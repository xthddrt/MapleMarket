# Steady-state scroll stacks with carry-over: per item a birth-death chain (units arrive at the accepted rate lam, a stack of s
# sells R1 s^g units/day, flat beyond 9). Per unit: slot-hours = (1-pi0)/lam + pi0*L/2 (an emptied slot waits for the next
# swap), capital hours = E[s]/lam + 1.5 L.
import numpy as np
def item_stats(lam, h1, e, L, smax=120):
    g=1-e; R1=24.0/h1                         # units/day a single unit sells at
    mu=lambda s: R1*min(s,9)**g/24.0          # units/hour a stack of s sells
    lam=min(lam, 0.97*mu(9))                  # beyond this the stack only grows: treated as at the limit
    logp=[0.0]
    for s in range(1,smax+1): logp.append(logp[-1]+np.log(lam/mu(s)))
    p=np.exp(np.array(logp)-max(logp)); p/=p.sum()
    pi0=p[0]; Es=(np.arange(len(p))*p).sum()
    slot=(1-pi0)/lam + pi0*L/2
    cap_h=Es/lam + 1.5*L
    return slot, cap_h, Es, pi0
