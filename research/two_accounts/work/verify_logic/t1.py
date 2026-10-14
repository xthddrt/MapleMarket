import sys,time; sys.dont_write_bytecode=True
sys.path.insert(0,'../evaluate')
from sim import prep, arrivals, simulate
import rules as R
P=prep(); rs=R.all_rules(P['phys']['pooled'])
t=time.time(); arr=arrivals('B',1,0,5); print('arr',time.time()-t, len(arr[0]))
t=time.time(); o=simulate(rs['P2_speed'],1e6,1,'B',P['phys']['B'],seed=0,n_loops=5,arr=arr); print(time.time()-t, o['profit'])
