"""agree.py's one pass (research/equip_scrolled/assess_2026-11-28_listed, its file left as it is) on the unified fair:
a copy's list fair and buy fair are unified.Equip's (no demand discount, no cheapest-ask cap, no unsold-copy cap); its
identical sales leave out only the copy itself (N too); every listing to the last reading; rows up to 1.0 x the old
value (filtered at 0.80 x the unified fair after, rows_unified.py); nxn = later identical sales seen; the lots skipped.

    <repo>/.venv-research/bin/python pass_unified.py <eq folder with state.db and events.pkl>
"""
import sys
sys.path.insert(0, "/home/bob/MapleMarket/research/equip_scrolled/assess_2026-11-30_scurve")
import unified as UF
P = "/home/bob/MapleMarket/research/equip_scrolled/assess_2026-11-28_listed/agree.py"; src = open(P).read()
i = src.index("        def our_list(t, seller, ser, ci, sv):"); j = src.index('            return (BR.store_price(pr["sell"], BR.LIST_AT), pr["sell"]) if pr else (None, None)\n')
src = src[:i] + ('        def our_list(t, seller, ser, ci, sv):   # (the unified fair: the copy itself left out)\n'
                 '            f = UE.fair_log(item, c, t, ser)\n'
                 '            return (BR.store_price(10 ** f, BR.LIST_AT), 10 ** f) if f == f else (None, None)\n') + src[j + len('            return (BR.store_price(pr["sell"], BR.LIST_AT), pr["sell"]) if pr else (None, None)\n'):]
for a, b in (("if s2 != seller and ser2 != ser]\n            if len(pr) < 3", "if ser2 != ser]\n            if len(pr) < 3"),
             ("        for t, p, s, ser in G:                                      # the lots: every identical sale", "        for t, p, s, ser in ():                                     # (the lots: not needed here)"),
             ("                if p < x[0]:", "                if False:"),
             ("if t > t_end - 48 * H_: break", "if t > t_end: break"),
             ('copies = pickle.load(open(f"{S}/events.pkl", "rb"))', "copies = UE.copies      # (one copy of the listings in memory)"),
             ("if p > 0.8 * max(parts(P, W, None)[0], raw or 0): continue", "if p > 1.0 * max(parts(P, W, None)[0], raw or 0): continue"),
             ("                sv = stood(t, seller, ser, ci, True)\n", "                sv = None\n"),
             ('"list": our_list(t, seller, ser, ci, sv)[0], "sell": our_list(t, seller, ser, ci, sv)[1], "sv": sv})', '"list": (ol := our_list(t, seller, ser, ci, sv))[0], "sell": ol[1], "sv": sv, "nxn": len(nx)})')):
    assert src.count(a) == 1, a; src = src.replace(a, b)
ns = {"__name__": "agree_unified", "__file__": P}; exec(compile(src, P, "exec"), ns)
ns["one_pass"].__globals__["S"] = sys.argv[1]; ns["one_pass"].__globals__["UE"] = UF.Equip(sys.argv[1] + "/state.db", sys.argv[1] + "/events.pkl")
ns["one_pass"](4)
