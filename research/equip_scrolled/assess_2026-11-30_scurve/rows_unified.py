"""rows_now.pkl's rows on the unified fair (pass_unified.py's pass): sell = the unified fair, no unsold-copy cap (sv
empty), at or under 0.80 x it, 3+ identical sales; nxn and w (the earlier sales' weights at 4 days) as rows_now.py.

    <repo>/.venv-research/bin/python rows_unified.py <eq folder>        -> <eq folder>/rows_now.pkl
"""
import pickle, sqlite3, sys, numpy as np, pandas as pd
S = sys.argv[1]; D = pickle.load(open(S + "/agree/pass_h4.pkl", "rb"))
R = pd.DataFrame([{"copy": z["copy"], "item": z["copy"][0], "t": z["t"], "p": z["p"], "N": z["x"][1], "R": z["R"], "next_h": z["next_h"], "nxn": z["nxn"], "list": z["list"], "sell": z["sell"], "sv": np.nan,
                   "ident": len(z["sales"]), "w": np.array([w for _, w in z["sales"]])} for z in D["rows"]]).sort_values("t", kind="stable")
for c in ("sell", "list"): R[c] = pd.to_numeric(R[c], errors="coerce")
R = R[R.sell.notna() & (R.sell > 0) & (R.ident >= 3) & (R.p <= 0.8 * R.sell)].reset_index(drop=True)
R["base"] = R.sell * R.N / (R.N + 2); R["cid"] = pd.factorize(R["copy"])[0]
end = sqlite3.connect(f"file:{S}/state.db?mode=ro", uri=True).execute("SELECT max(t) FROM e_sale").fetchone()[0]
old = (end - R.t) / 86400e3 >= 4.0
print(f"rows {len(R):,}, copies {R.cid.nunique():,}; 4+ days old {int(old.sum()):,}; newer with 5 later sales seen {int((~old & (R.nxn >= 5)).sum()):,}; newer still waiting {int((~old & (R.nxn < 5)).sum()):,}")
R.to_pickle(S + "/rows_now.pkl")
