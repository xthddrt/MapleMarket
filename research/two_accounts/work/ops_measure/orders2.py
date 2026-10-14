import pandas as pd, numpy as np, sys
from scipy.stats import beta
D=sys.argv[1]
b=pd.read_pickle(f'{D}/buy_orders.pkl')
real=b[~b.machine.str.endswith('-test') & (b.cat!='cancelled')].copy()
real['day']=real.created.dt.tz_convert('America/Denver').dt.strftime('%m-%d')
print('real orders', len(real))
print(pd.crosstab(real.day, real.cat, margins=True))
print(pd.crosstab(real.claimed_by.fillna('-'), real.cat, margins=True))
look=real[real.cat.isin(['bought','not_seen','row_changed'])]
k=(look.cat=='bought').sum(); n=len(look)
lo,hi=beta.ppf([0.025,0.975],[k,k+1],[n-k+1,n-k])
print(f'p_avail = {k}/{n} = {k/n:.3f}, 95% CI [{lo:.3f},{hi:.3f}]')
# seen->done delay for looked-at orders
look=look.assign(delay_s=(look.done-look.seen).dt.total_seconds())
print('seen->done seconds', look.delay_s.describe().round(1).to_dict())
print(look.groupby('cat').delay_s.median())
# cost & expected profit of bought vs all real
real['cost']=real.price*real.units
print(real.groupby('cat').agg(n=('cost','size'),cost=('cost','sum'),exp_profit=('expected_profit','sum')))
# orders/hour sent by mac on 10-13 by hour
