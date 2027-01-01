# Tests simple strategies on past gold prices, with spread costs
import time
from functools import lru_cache
import numpy as np, pandas as pd
import live
G = {}; DAY = 86400
SPREAD = {2003: 12.7, 2004: 11.2, 2005: 10.3, 2006: 7.6, 2007: 6.6, 2008: 5.27, 2009: 4.87, 2010: 4.17, 2011: 2.75, 2012: 2.16, 2013: 2.37, 2014: 2.23, 2015: 2.61, 2016: 2.42, 2017: 1.89, 2018: 1.83, 2019: 2.12, 2020: 2.16, 2021: 1.96, 2022: 2.01, 2023: 1.70, 2024: 1.58, 2025: 1.73, 2026: 1.44}   # median spread measured in the stored ticks, in 0.01%; before 2008 it is assumed: the same dollars as in 2008
NEW = 1798761600        # 2027-01-01: the rules were fixed on this day, so later trades are a fair test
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
FROM = {'15m': 2023, '30m': 2023, '1h': 2020}   # short periods need one-minute bars, so only recent years
def prep(per): return prep_(per, int(time.time() // DAY))
@lru_cache(2)
def prep_(per, today):
    y0 = FROM.get(per, 2008); t0 = int(pd.Timestamp(y0, 1, 1).timestamp())
    if per in FROM: q = [G['read'](f) for y, f in G['files']('xauusd') if y >= y0]; t, a = np.concatenate([x[0] for x in q]), np.concatenate([x[1] for x in q]); t, u = np.unique(t, return_index=True); a = a[u]; step = 60
    else: t, a = G['bars']('xauusd', 300); step = 300
    s, e, b, i, j = live.cut(t, a, per); ema = pd.Series(b[:, 3]).ewm(span=50, adjust=False).mean().to_numpy(); n = j - i; full = np.median(n); k = np.arange(1, len(s)); done = e[-1] <= time.time() and e[-1] - t[-1] < (900 if per in live.SEC else 4 * DAY); k = k if done else k[:-1]      # the last period only when it is finished
    k = k[(s[k] >= t0 - 7200) & (n[k] >= .4 * full) & (n[k - 1] >= .4 * full) & (b[k - 1, 1] > b[k - 1, 2]) & ((s[k] == e[k - 1]) | (per not in live.SEC))]
    return {'t': t, 'a': a, 'i': i[k], 'j': j[k], 'hlc': b[k - 1, 1:4].T, 'up': np.where(b[k - 1, 3] > ema[k - 1], 1, -1), 'o': b[k, 0], 'hi': b[k, 1], 'lo': b[k, 2], 'y': pd.to_datetime(s[k] + 7200, unit='s').year, 'y0': y0}
def pivot(name, kind, per, trend, shift=None):
    R = []; X = prep(per); t, a = X['t'], X['a']; H, Lw, C = X['hlc']; V = live.levels(H, Lw, C, kind)
    if shift is not None: V = V + np.random.default_rng(shift).uniform(-.5, .5, len(H)) * (H - Lw)
    S3, S2, S1, P, R1, R2, R3 = V
    for s in (1, -1):
        if name == 'pv_bounce': E, T, S, lim = (S1, P, S2, True) if s > 0 else (R1, P, R2, True)
        elif name == 'pv_break': E, T, S, lim = (R1, R2, P, False) if s > 0 else (S1, S2, P, False)
        else: E, T, S, lim = (P, R1, S1, False) if s > 0 else (P, S1, R1, False)
        w = (s * (T - E) > 0) & (s * (E - S) > 0) & (X['lo'] <= E) & (X['hi'] >= E) & ((X['o'] > E) if lim == (s > 0) else (X['o'] < E))
        if trend: w &= X['up'] == s
        for k in np.flatnonzero(w):
            z = a[X['i'][k]:X['j'][k]]; o, h, l, c = z[:, 0], z[:, 1], z[:, 2], z[:, 3]; r = one(o, h, l, c, E[k], T[k], S[k], lim) if s > 0 else one(-o, -l, -h, -c, -E[k], -T[k], -S[k], lim)
            if r: i, f, x = r; R.append((int(t[X['i'][k] + i]), s, 100 * (x - f) / abs(f), x == s * T[k]))
    R.sort(key=lambda r: r[0]); return R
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
def run(name, kind, per, trend): return run_(name, kind, per, trend, int(time.time() // DAY))
@lru_cache(64)
def run_(name, kind, per, trend, today):
    pv = name.startswith('pv_'); R = pivot(name, kind, per, trend) if pv else barsim(name, trend)
    if len(R) < 5: return {'n': len(R)}
    y, g, r = net(R, name); q = np.cumsum(r); f = lambda v: round(float(v), 4); w, l = r[r > 0].sum(), -r[r < 0].sum(); m = len(r) // 2; h1, h2 = r[:m], r[m:]
    o = {'n': len(r), 'win': f((r > 0).mean()), 'avg': f(r.mean()), 'gross': f(g.sum()), 'tot': f(r.sum()), 'pf': f(w / l) if l else None, 'dd': f((np.maximum.accumulate(np.r_[0, q]) - np.r_[0, q]).max()), 't': f(r.mean() / r.std() * len(r) ** .5), 'h': [f(h1.sum()), f(h2.sum())], 'y': [[int(k), f(r[y == k].sum()), int((y == k).sum())] for k in sorted(set(y))], 'last': [[R[i][0], R[i][1], f(r[i])] for i in range(len(R) - 1, max(-1, len(R) - 11), -1)]}
    o['y0'] = FROM.get(per, 2008) if pv else 2008; w = np.array([x[0] for x in R]) >= NEW; o['new'] = [int(w.sum()), f(r[w].sum())]
    if pv: o['fake'] = f(np.mean([net(pivot(name, kind, per, trend, s), name)[2].mean() for s in ((1,) if len(R) > 15000 else (1, 2, 3))]))
    return o
def touch(kind, per): return touch_(kind, per, int(time.time() // DAY))
@lru_cache(32)
def touch_(kind, per, today):       # how often a period reaches each level, and how often price turns back to P
    X = prep(per); V = live.levels(*X['hlc'], kind); R = pivot('pv_bounce', kind, per, False); b, s = [r for r in R if r[1] > 0], [r for r in R if r[1] < 0]
    return {'n': len(X['o']), 'y0': X['y0'], 'L': [round(float(v), 4) for v in ((X['lo'] <= V) & (X['hi'] >= V)).mean(1)], 'turn': [len(b), sum(bool(r[3]) for r in b), len(s), sum(bool(r[3]) for r in s)]}
