import sys
B='/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_bottleneck'
sys.path.insert(0,B)
exec(open(B+'/s18_haircut.py').read().split('MUs=[400')[0])
for extra in [0,1]:
    tab,best=pd.read_pickle(B+f'/s18_{extra}.pkl')
    for name,cands in [('ROI floor only (MU=0)',[(0,k) for k in [0.2,0.3,0.4,0.5,0.6,0.7,0.8,1.0]]),('slot floor only (k=0)',[(a,0) for a in [600,800,1000,1200,1500,2000]]),
                       ('one fraction of fair (p<=f*F)',None)]:
        res=[]
        if cands is None:
            for f in [0.45,0.5,0.55,0.6,0.65,0.7]:
                acc=(p<=f*x.fair.values)&(m0>0)
                res.append((f,min(evaluate(acc,1e6,extra,SPEEDS[s],3)[0]/best[('expected',s)] for s in ['tue','feed_pooled','wkend'])))
        else:
            for a,b in cands:
                res.append(((a,b),min(evaluate(rule(a,b,SPEEDS[s]),1e6,extra,SPEEDS[s],3)[0]/best[('expected',s)] for s in ['tue','feed_pooled','wkend'])))
        bb=max(res,key=lambda z:z[1]); print('extra',extra,name,'best',bb[0],'worst share',round(bb[1],3))
