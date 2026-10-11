import sqlite3, sys
import pandas as pd
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 50); pd.set_option('display.max_rows', 500)
db = sqlite3.connect('file:/Users/sallyliu/MapleMarket/central/research.db?mode=ro', uri=True)
T_END = 2461324.2639930556
def q(sql, *a):
    return pd.read_sql_query(sql, db, params=a)
if __name__ == '__main__':
    print(q(sys.argv[1]).to_string())
