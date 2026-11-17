"""The scroller's ledger: the option-value tree in closed form (one scroll kind, committed).

  G_k   = (1 - p_k) + p_k g^(a_k)                  what one slot of scroll kind k multiplies the ladder by, on average
  m     = min over kinds of (B - u0 + N c_k) / (G_k^N - 1)      the ladder's level: scrolling a clean copy is a fair bet
  W(E)  = u0 + m (g^E - 1)                         a finished copy with E steps        (E < 0: u0 g^E)
  C(E,L)= max over kinds of u0 + m (g^E G_k^L - 1) - L c_k      scrolling the L open slots
B clean price, u0 plain value, N slots, c_k / p_k / a_k the scroll kind's price / success rate / steps (no Chaos)."""
from sim import *


def family(T, stat):
    """Per row, for the scroll family of `stat` (index into STATS, nan: none): unit (points a Lesser adds) and the
    kinds' price c, rate p, steps a: arrays [n, 4], nan where the kind has no price (Chaos left out)."""
    n = T.n
    unit, c, p, a = np.ones(n), np.full((n, 4), np.nan), np.full((n, 4), np.nan), np.full((n, 4), np.nan)
    cache = {}
    for i in np.where(np.isfinite(stat))[0]:
        k = (T.type[i], int(stat[i]))
        if k not in cache:
            cache[k] = next(((fi, f) for fi, f in enumerate(T.FAMS[k[0]]) if f["stat"] == T.STATS[k[1]]), None)
        if cache[k] is None:
            continue
        fi, f = cache[k]
        unit[i] = f["unit"]
        for ti, (name, rate, pts, sid, chaos) in enumerate(f["tiers"]):
            if not chaos and np.isfinite(T.sp[i, fi, ti]):
                c[i, ti], p[i, ti], a[i, ti] = T.sp[i, fi, ti], rate, pts / f["unit"]
    return unit, c, p, a


def steps(T, stat, unit, g):
    """The copy's points in the family's Lesser steps: its own stat, plus every other stat through its scroll price
    per point against the family's (a cross point adds what that many mesos buy of the family's first step)."""
    ix = np.arange(T.n)
    si = np.where(np.isfinite(stat), stat, 0).astype(int)
    own = T.x[ix, si] / unit
    up = T.ppp[ix, si] * unit
    ratio = np.where(np.isfinite(T.ppp), T.ppp, 0) / np.where(np.isfinite(up) & (up > 0), up, np.inf)[:, None]
    ratio[ix, si] = 0
    g = np.broadcast_to(np.asarray(g, float), (T.n,))[:, None]
    return own + (T.x * np.log1p((g - 1) * ratio) / np.log(g)).sum(1)


def level(B, u0, N, c, p, a, g):
    """(m, G of the kind that sets it, every kind's G)."""
    G = (1 - p) + p * np.broadcast_to(np.asarray(g, float), (len(B),))[:, None] ** a
    mk = (B - u0)[:, None] + N[:, None] * c
    mk = mk / (G ** N[:, None] - 1)
    k = np.nanargmin(np.where(np.isfinite(mk), mk, np.inf), 1)
    ok = np.isfinite(mk).any(1)
    return np.where(ok, mk[np.arange(len(k)), k], np.nan), G


def W(E, u0, m, g):
    return np.where(E >= 0, u0 + m * (g ** np.maximum(E, 0) - 1), u0 * g ** np.minimum(E, 0))


def C(E, L, u0, m, g, G, c):
    """Scrolling every open slot with the best single kind (-inf: no slot or no kind)."""
    v = u0[:, None] + m[:, None] * ((g ** E)[:, None] * G ** L[:, None] - 1) - L[:, None] * c
    v = np.where(np.isfinite(v) & (L[:, None] > 0), v, -np.inf)
    return v.max(1)
