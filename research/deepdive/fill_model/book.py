"""Quote lines (one per shop session x slot) and timed sale events.

A quote line = (session_id, position): price, bundle and item are fixed within a session (sales.py), quantity
can only go down. Its 'certain' alive interval is [q1, q2] = first .. last scan time it was seen unsold.

Sale windows: kind sold/partial carry [sold_after, seen_at]. sold_on_first_sight carry sold_after only when the
seller had an earlier usable scan; otherwise we bound it by the room's previous finished crawl in which no shop
stood at this shop's sign spot that wasn't opened (the shop must have opened after that crawl).
"""
import numpy as np
import pandas as pd

import load

FUNGIBLE = {"Etc", "Use", "Setup", "Cash", "Pet"}


def item_key(df):
    """Item identity: item_id (name when no id). Equipment stats are NOT part of the key here (see the equip check)."""
    k = df["item_id"].astype("string").fillna("name:" + df["item_name"].astype("string"))
    return k


def quote_lines():
    def b():
        o = load.obs()
        o = o.sort_values(["session_id", "position", "t"])
        o["unsold"] = o["sold"] == 0
        g = o.groupby(["session_id", "position"], sort=False)
        first = g.first()
        ql = pd.DataFrame({
            "item_id": first["item_id"], "item_name": first["item_name"], "category": first["category"],
            "stats": first["stats"], "price": first["price"], "bundle_size": first["bundle_size"], "pe": first["pe"],
            "channel": first["channel"], "room": first["room"], "who": first["who"], "seller": first["seller"],
            "t_first": g["t"].min(), "t_last": g["t"].max(), "n_obs": g["t"].size(),
            "qty_first": first["quantity"],
        })
        uo = o[o.unsold]
        gu = uo.groupby(["session_id", "position"])
        ql["q1"] = gu["t"].min()
        ql["q2"] = gu["t"].max()
        ql["qty_q1"] = gu["quantity"].first()
        ql["qty_q2"] = gu["quantity"].last()
        so = o[~o.unsold].groupby(["session_id", "position"])
        ql["t_sold_seen"] = so["t"].min()
        ql = ql.reset_index()
        return ql
    return load._cached("quote_lines", b)


def session_next_seen():
    """For each session: its last scan time, and the seller's next usable scan time after it (any session)."""
    sc = load.scans()
    sc = sc[sc.usable == 1].sort_values(["who", "t"])
    last = sc.groupby("session_id").agg(sess_last=("t", "max"), who=("who", "first")).reset_index()
    return last


def sale_events():
    def b():
        s = load.sales().copy()
        c = load.crawls()
        cs = load.crawl_shops()
        # the sale scan's crawl start
        c_f = c[(c.finished_all == 1) & (c.channel_confirmed.fillna(1) != 0)].sort_values("t0")
        s["sa_src"] = np.where(s.sa.notna(), "sold_after", None)
        need = s[s.sa.isna()].copy()
        sale_crawl_t0 = need.merge(c[["crawl_id", "t0"]], on="crawl_id", how="left")["t0"].values
        need["crawl_t0"] = sale_crawl_t0
        # previous finished crawl of the same room before this sale's crawl
        bounds = []
        crawl_by_room = {k: v for k, v in c_f.groupby(["channel", "room"])}
        cs_by_crawl = {k: v for k, v in cs.groupby("crawl_id")}
        for idx, r in need.iterrows():
            cr = crawl_by_room.get((r.channel, r.room))
            ref = r.crawl_t0 if pd.notna(r.crawl_t0) else r.se
            if cr is None:
                bounds.append((idx, np.nan, "no_prev_crawl"))
                continue
            prev = cr[cr.t0 < ref - 1e-6]
            if prev.empty:
                bounds.append((idx, np.nan, "no_prev_crawl"))
                continue
            p = prev.iloc[-1]
            spots = cs_by_crawl.get(p.crawl_id)
            blocked = False
            if spots is not None and pd.notna(r.sign_x):
                near = spots[(abs(spots.x - r.sign_x) <= 30) & (abs(spots.y - r.sign_y) <= 30)]
                blocked = bool((near.outcome != "logged").any())
            if blocked:
                bounds.append((idx, np.nan, "prev_crawl_spot_unopened"))
            else:
                bounds.append((idx, p.t0, "prev_room_crawl"))
        bd = pd.DataFrame(bounds, columns=["idx", "sa_bound", "sa_src2"]).set_index("idx")
        s.loc[bd.index, "sa"] = bd["sa_bound"]
        s.loc[bd.index, "sa_src"] = bd["sa_src2"]
        s["win_h"] = (s.se - s.sa) * 24
        s["key"] = item_key(s)
        return s
    return load._cached("sale_events", b)


if __name__ == "__main__":
    ql = quote_lines()
    print("quote lines", len(ql))
    ev = sale_events()
    print(ev.groupby(["kind", "sa_src"], dropna=False).win_h.describe(percentiles=[.25, .5, .75, .95]))
