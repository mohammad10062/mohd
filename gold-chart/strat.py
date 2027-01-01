# Tests simple strategies on past gold prices, with spread costs
from functools import lru_cache
import numpy as np, pandas as pd
import live
G = {}; DAY = 86400
SPREAD = {2008: 5.27, 2009: 4.87, 2010: 4.17, 2011: 2.75, 2012: 2.16, 2013: 2.37, 2014: 2.23, 2015: 2.61, 2016: 2.42, 2017: 1.89, 2018: 1.83, 2019: 2.12, 2020: 2.16, 2021: 1.96, 2022: 2.01, 2023: 1.70, 2024: 1.58, 2025: 1.73, 2026: 1.44}   # median spread measured in the stored ticks, in 0.01%
ALL = ['pv_bounce', 'pv_break', 'pv_cross', 'donch', 'cross', 'rsi', 'bb']
def one(o, h, l, c, E, T, S, limit):  # one long trade inside a day; when a bar touches both, the stop counts
    hit = l <= E if limit else h >= E
    if (o[0] <= E) if limit else (o[0] >= E): return None
    i = int(hit.argmax())
    if not hit[i]: return None
    f = min(o[i], E) if limit else max(o[i], E)
    if l[i] <= S: return i, f, min(S, f)
    st, tg = l[i + 1:] <= S, h[i + 1:] >= T; a = int(st.argmax()) if st.any() else 10**9; b = int(tg.argmax()) if tg.any() else 10**9
    if a <= b and a < 10**9: return i, f, min(S, o[i + 1 + a])
    return i, f, T if b < 10**9 else c[-1]
@lru_cache(1)
def prep(ver):
    t, a = G['bars']('xauusd', 300); k = (t + 7200) // DAY; i = np.flatnonzero(np.r_[True, k[1:] != k[:-1]]); j = np.r_[i[1:], len(t)]; d, D = G['bars']('xauusd', DAY); e = pd.Series(D[:, 3]).ewm(span=50, adjust=False).mean().to_numpy(); out = []
    for n in range(60, min(len(i), len(d))):
        if t[i[n]] >= 1199145600 and j[n] - i[n] >= 100 and D[n - 1, 1] > D[n - 1, 2]: out.append((t[i[n]:j[n]], a[i[n]:j[n]], D[n - 1, 1:4], 1 if D[n - 1, 3] > e[n - 1] else -1))
    return out
def pivot(name, kind, trend, shift=None):
    R = []; X = prep(0); z = np.random.default_rng(shift).uniform(-.5, .5, len(X)) if shift is not None else np.zeros(len(X))
    for (t, a, hlc, up), q in zip(X, z):
        L = live.levels(*hlc, kind) + q * (hlc[0] - hlc[1]); S3, S2, S1, P, R1, R2, R3 = L; o, h, l, c = a.T
        for s in (1, -1):
            if trend and s != up: continue
            if name == 'pv_bounce': E, T, S, lim = (S1, P, S2, True) if s > 0 else (R1, P, R2, True)
            elif name == 'pv_break': E, T, S, lim = (R1, R2, P, False) if s > 0 else (S1, S2, P, False)
            else: E, T, S, lim = (P, R1, S1, False) if s > 0 else (P, S1, R1, False)
            if s * (T - E) <= 0 or s * (E - S) <= 0: continue      # Camarilla levels can sit on the wrong side of P
            r = one(o, h, l, c, E, T, S, lim) if s > 0 else one(-o, -l, -h, -c, -E, -T, -S, lim)
            if r: i, f, x = r; R.append((int(t[i]), s, 100 * (x - f) / abs(f)))
    return R
def barsim(name, trend):
    tf = {'donch': 14400, 'cross': 14400, 'rsi': 3600, 'bb': 3600}[name]; t, a = G['bars']('xauusd', tf); C = pd.Series(a[:, 3]); H, Lw = pd.Series(a[:, 1]), pd.Series(a[:, 2]); pc = C.shift(1); atr = pd.concat([H - Lw, (H - pc).abs(), (Lw - pc).abs()], axis=1).max(axis=1).ewm(alpha=1 / 14, adjust=False).mean().to_numpy(); em = lambda n: C.ewm(span=n, adjust=False).mean(); stop = 0
    if name == 'donch': el, es, xl, xs = C > H.rolling(20).max().shift(1), C < Lw.rolling(20).min().shift(1), C < Lw.rolling(10).min().shift(1), C > H.rolling(10).max().shift(1)
    elif name == 'cross': u = em(50) > em(200); p = u.shift(1, fill_value=False); el, es, xl, xs = u & ~p, ~u & p, ~u, u
    elif name == 'rsi': r = pd.Series(live.rsi(a[:, 3])); q = r.shift(1); el, es, xl, xs, stop = (r < 30) & (q >= 30), (r > 70) & (q <= 70), r > 50, r < 50, 2
    else: m, sd = C.rolling(20).mean(), C.rolling(20).std(); el, es, xl, xs, stop = C < m - 2 * sd, C > m + 2 * sd, C > m, C < m, 2
    if trend: u = C > em(1200 if tf == 3600 else 300); el, es = el & u, es & ~u
    el, es, xl, xs = (np.asarray(v, bool) for v in (el, es, xl, xs)); pos = 0; R = []; n0 = max(300, int(np.searchsorted(t, 1199145600)))
    for i in range(n0, len(t) - 1):
        if pos:
            x = None
            if stop and i >= e0 and ((pos > 0 and a[i, 2] <= sl) or (pos < 0 and a[i, 1] >= sl)): x = min(sl, a[i, 0]) if pos > 0 else max(sl, a[i, 0])
            elif (xl if pos > 0 else xs)[i]: x = a[i + 1, 0]
            if x is not None: R.append((int(t[e0]), pos, 100 * pos * (x / f - 1))); pos = 0
        if not pos and (el[i] or es[i]): pos = 1 if el[i] else -1; e0 = i + 1; f = a[e0, 0]; sl = f - pos * stop * atr[i]
    return R
def net(R, name): y = pd.to_datetime([r[0] for r in R], unit='s').year; g = np.array([r[2] for r in R]); return y, g, g - np.array([SPREAD.get(v, 1.5) for v in y]) * (.02 if name in ('pv_break', 'pv_cross') else .015)      # stop orders slip more
@lru_cache(64)
def run(name, kind, trend):
    pv = name.startswith('pv_'); R = pivot(name, kind, trend) if pv else barsim(name, trend)
    if len(R) < 30: return {'n': len(R)}
    y, g, r = net(R, name); q = np.cumsum(r); f = lambda v: round(float(v), 4); w, l = r[r > 0].sum(), -r[r < 0].sum(); h1, h2 = r[y < 2018], r[y >= 2018]
    o = {'n': len(r), 'win': f((r > 0).mean()), 'avg': f(r.mean()), 'gross': f(g.sum()), 'tot': f(r.sum()), 'pf': f(w / l) if l else None, 'dd': f((np.maximum.accumulate(np.r_[0, q]) - np.r_[0, q]).max()), 't': f(r.mean() / r.std() * len(r) ** .5), 'h': [f(h1.sum()), f(h2.sum())], 'y': [[int(k), f(r[y == k].sum()), int((y == k).sum())] for k in sorted(set(y))], 'last': [[R[i][0], R[i][1], f(r[i])] for i in range(len(R) - 1, max(-1, len(R) - 11), -1)]}
    if pv: o['fake'] = f(np.mean([net(pivot(name, kind, trend, s), name)[2].mean() for s in (1, 2, 3)]))
    return o
@lru_cache(6)
def touch(kind, y0):                 # how often a day reaches each level
    X = [x for x in prep(0) if pd.Timestamp(int(x[0][0]), unit='s').year >= y0]; n = np.zeros(7); turn = [0, 0, 0, 0]
    for t, a, hlc, up in X:
        L = live.levels(*hlc, kind); hi, lo = a[:, 1].max(), a[:, 2].min(); n += (lo <= L) & (hi >= L)
        for b, (o, h, l, E, P, S) in enumerate(((a[:, 0], a[:, 1], a[:, 2], L[2], L[3], L[1]), (-a[:, 0], -a[:, 2], -a[:, 1], -L[4], -L[3], -L[5]))):
            r = one(o, h, l, np.full(len(o), np.nan), E, P, S, True)
            if r: turn[b * 2] += 1; turn[b * 2 + 1] += r[2] == P
    return {'n': len(X), 'L': [round(float(v), 4) for v in n / max(1, len(X))], 'turn': [int(v) for v in turn]}
