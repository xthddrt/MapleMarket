import sys
B='/private/tmp/claude-501/-Users-sallyliu-MapleMarket/95cb11b4-a70b-469e-bcb0-6c01709df96b/scratchpad/wf_buyrule/design_bottleneck'
sys.path.insert(0,B)
exec(open(B+'/s18_haircut.py').read().split('MUs=[400')[0])
mf=feed_params()
cur={Mr:np.array([buy_rule.units_trigger(mf, not n, int(qq), float(f), float(pp), Mr)>0 for n,qq,f,pp in zip(isnx,q,x.fair,p)]) for Mr in [5e5,1e6]}
FIN={0:(600,0.15),1:(500,0.25)}
rows=[]
for extra in [0,1]:
    tab,best=pd.read_pickle(B+f'/s18_{extra}.pkl')
    for world in ['expected','deflated']:
        S15.m[:]=m0-(HC*p if world=='deflated' else 0)
        for spn in ['tue','feed_pooled','wkend']:
            sp=SPEEDS[spn]; bb=best[(world,spn)]
            a,b=FIN[extra]; new=evaluate(rule(a,b,sp),1e6,extra,sp,3)[0]
            c5=evaluate(cur[5e5],1e6,extra,sp,3)[0]; c1=evaluate(cur[1e6],1e6,extra,sp,3)[0]
            rows.append(dict(extra=extra,world=world,speed=spn,best_day=round(24*bb),new_day=round(24*new),cur500k_day=round(24*c5),cur1M_day=round(24*c1),
                             new_vs_cur500k=round(new/c5-1,3),new_vs_cur1M=round(new/c1-1,3)))
    S15.m[:]=m0
R=pd.DataFrame(rows); pd.set_option('display.width',250); print(R.to_string()); R.to_csv(B+'/s19_cmp.csv',index=False)
