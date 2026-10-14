import pandas as pd, ast, sys
df = pd.read_csv(sys.argv[1])
df = df[~df.rule.str.contains('cur')].copy()
r = df.rule.map(ast.literal_eval)
df['k'] = r.map(lambda x: x[1]); df['Anx'] = r.map(lambda x: x[2]); df['Asc'] = r.map(lambda x: x[3])
for st, g in df.groupby('setup'):
    print('==', st)
    for asc, h in g.groupby('Asc'):
        print(' A_sc', asc); print((h.pivot(index='k', columns='Anx', values='profit_h') / 1000).round(1).to_string())
