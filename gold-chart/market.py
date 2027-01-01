# Market overview: performance, oscillators, trend, volatility, currency strength, correlation and risk mood for every symbol
import threading, time
import numpy as np, pandas as pd
import live
G = {}; DAY = 86400; SNAP = {}; WANT = [0]; LK = threading.Lock(); C = {}
GRP = {'metal': ['xauusd', 'xagusd', 'xptcmdusd', 'xpdcmdusd', 'coppercmdusd', 'gldususd', 'gdxususd'], 'fx': ['eurusd', 'gbpusd', 'usdjpy', 'usdchf', 'usdcad', 'audusd', 'nzdusd', 'usdcnh', 'usdzar', 'dollaridxusd', 'eurjpy', 'gbpjpy', 'audjpy', 'chfjpy', 'eurgbp', 'eurchf'], 'idx': ['usa500idxusd', 'usatechidxusd', 'usa30idxusd', 'deuidxeur', 'fraidxeur', 'gbridxgbp', 'eusidxeur', 'jpnidxjpy', 'hkgidxhkd', 'chiidxusd', 'volidxusd', 'ustbondtrusd'], 'oil': ['brentcmdusd', 'lightcmdusd', 'gascmdusd'], 'coin': ['btcusd', 'ethusd']}
WIN = {'1h': 3600, '4h': 14400, '1D': DAY, '1W': 7 * DAY, '1M': 30 * DAY, '3M': 91 * DAY, '1Y': 365 * DAY}; TFS = {'15m': 900, '1h': 3600, '4h': 14400, 'D': DAY, 'W': 0}
LEG = {'EUR': ('eurusd', 1), 'GBP': ('gbpusd', 1), 'AUD': ('audusd', 1), 'NZD': ('nzdusd', 1), 'JPY': ('usdjpy', -1), 'CHF': ('usdchf', -1), 'CAD': ('usdcad', -1)}
def wk(s): return s not in ('btcusd', 'ethusd')
def snap(s, t, a):                  # keep only what these pages need in memory
    h, H = G['group'](t, a, 3600); k = int(np.searchsorted(h, h[-1] - 500 * DAY)); m = int(np.searchsorted(t, t[-1] - 30 * DAY)); cutp = live.span(h[k], 'D', wk(s))[1] if k else 0
    D = live.cut(h, H, 'D', wk(s)); w = D[0] < cutp; i = int(np.searchsorted(h, cutp)); SNAP[s] = {'m': (t[m:].copy(), a[m:].copy()), 'h': (h[i:].copy(), H[i:].copy()), 'd': (D[0][w].copy(), D[2][w].copy())}
def five(s):
    t, a = SNAP[s]['m']
    if s in live.EXTRA: x, y = G['group'](*live.EXTRA[s], 300); w = x > t[-1]; t, a = np.concatenate([t, x[w]]), np.concatenate([a, y[w]])
    return live.tip(t, a, 300) if s == 'xauusd' else (t, a)
def bars(s, tf):
    t, a = five(s)
    if tf == '15m': return G['group'](t, a, 900)
    h, H = SNAP[s]['h']; n = t >= h[-1] // 3600 * 3600; x, y = G['group'](t[n], a[n], 3600); k = h < x[0] if len(x) else np.ones(len(h), bool); h, H = np.concatenate([h[k], x]), np.concatenate([H[k], y])
    if tf == '1h': return h, H
    if tf == '4h': return G['group'](h, H, 14400)
    D = live.cut(h, H, 'D', wk(s)); d, A = np.concatenate([SNAP[s]['d'][0], D[0]]), np.concatenate([SNAP[s]['d'][1], D[2]])
    if tf == 'D': return d + 7200, A
    W = live.cut(d, A, 'W', wk(s)); return W[0] + 7200, W[2]
def r(v, n=2): return round(float(v), n) if v is not None and np.isfinite(v) else None
def osc(a):                         # last values of the usual indicators
    a = a[-1200:]; h, l, c = (pd.Series(a[:, k]) for k in (1, 2, 3)); n = len(c); o = {'rsi': r(live.rsi(a[:, 3])[-1], 0) if n > 15 else None}; hh, ll = h.rolling(14).max(), l.rolling(14).min(); k = 100 * (c - ll) / (hh - ll).replace(0, np.nan); o['k'] = r(k.rolling(3).mean().iloc[-1], 0); o['wr'] = r(k.iloc[-1] - 100, 0); tp = (h + l + c) / 3; m = tp.rolling(20).mean(); z = tp.iloc[-20:]; o['cci'] = r((tp.iloc[-1] - m.iloc[-1]) / (.015 * (z - z.mean()).abs().mean() or np.nan), 0)
    w = lambda s: s.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean(); pc = c.shift(1); atr = w(pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)); u, d = h.diff(), -l.diff(); pi, mi = 100 * w(u.where((u > d) & (u > 0), 0.)) / atr, 100 * w(d.where((d > u) & (d > 0), 0.)) / atr; o['adx'] = r(w(100 * (pi - mi).abs() / (pi + mi).replace(0, np.nan)).iloc[-1], 0); o['atr'] = r(100 * atr.iloc[-1] / c.iloc[-1], 2)
    E = [c.ewm(span=p, adjust=False).mean().iloc[-1] if n > p else None for p in (10, 20, 50, 100, 200)]; o['ema'] = [None if e is None else int(c.iloc[-1] > e) for e in E]; q = [e for e in o['ema'] if e is not None]; o['tr'] = r(200 * np.mean(q) - 100, 0) if len(q) > 2 else None; return o
def at(t, c, x): i = int(np.searchsorted(t, x, 'right')) - 1; return c[i] if i >= 0 and x - t[i] < 6 * DAY else np.nan
def perf(s, now=None):
    t, a = five(s); h, H = bars(s, '1h'); d, D = bars(s, 'D'); end = now or t[-1] + 300; p = at(t + 300, a[:, 3], end); o = {}
    for k, w in WIN.items(): q = at(t + 300, a[:, 3], end - w) if w <= 14400 else at(h + 3600, H[:, 3], end - w); o[k] = r(100 * (p / q - 1))
    y = int(pd.Timestamp(pd.to_datetime(end, unit='s').year, 1, 1).timestamp()); i = int(np.searchsorted(d, y)) - 1; o['YTD'] = r(100 * (p / D[i, 3] - 1)) if i >= 0 else None; return p, int(end), o
def memo(key, f):
    k = (key, sum(live.VER.values()), len(SNAP), int(time.time() // 60))
    with LK:
        if C.get(key, (None,))[0] != k: C[key] = (k, f())
        return C[key][1]
def strength():
    P = {c: s for c, (s, _) in LEG.items() if s in SNAP}
    if len(P) < 4: return None
    end = min(five(s)[0][-1] for s in P.values()) + 300; E = {c: perf(s, end)[2] for c, s in P.items()}; O = {}
    au = perf('xauusd', end)[2] if 'xauusd' in SNAP else {}
    for w in WIN:
        v = {'USD': 0.}
        for c in P:
            if E[c][w] is not None: v[c] = LEG[c][1] * np.log1p(E[c][w] / 100) * 100
        m = sum(v.values()); n = len(v) - 1; O[w] = {'cur': sorted(([c, r((x * (n + 1) - m) / n)] for c, x in v.items()), key=lambda z: -z[1]), 'gold': [] if au.get(w) is None else sorted(([c, r(100 * np.expm1(np.log1p(au[w] / 100) - x / 100))] for c, x in v.items()), key=lambda z: -z[1])}
    return {'t': int(end), 'w': O}
RISK = [('usa500idxusd', 1), ('usatechidxusd', 1), ('audjpy', 1), ('coppercmdusd', 1), ('btcusd', 1), ('volidxusd', -1), ('xauusd', -1), ('usdchf', 1), ('ustbondtrusd', -1)]
def risk():
    o = []
    for s, g in RISK:
        if s not in SNAP: continue
        d, D = bars(s, 'D'); c = np.log(D[-130:, 3]); x = np.diff(c)
        if len(x) < 60: continue
        z = float(np.clip((c[-1] - c[-6]) / (x[:-5].std() * 5 ** .5), -2, 2)) * g; o.append([s, r(100 * (np.exp(c[-1] - c[-6]) - 1)), g, r(z)])
    return {'score': r(50 * np.mean([x[3] for x in o]), 0) if o else None, 'x': sorted(o, key=lambda x: -x[3])}
def table(tf):
    o = []
    for s in list(SNAP):
        try:
            p, t, w = perf(s); d, D = bars(s, 'D'); x, b = (d, D) if tf == 'D' else bars(s, tf); z = osc(b); rg = 100 * (D[:, 1] - D[:, 2]) / D[:, 3]; Y = D[-260:]; hi, lo = Y[:, 1].max(), Y[:, 2].min()
            o.append({'s': s, 'p': float('%.7g' % p), 't': t, 'w': w, **z, 'rg': r(rg[-1]), 'av': r(rg[-21:-1].mean()), 'y': r(100 * (p - lo) / (hi - lo), 0)})
        except Exception as e: o.append({'s': s, 'err': type(e).__name__})
    return o
def page(tf):
    WANT[0] = time.time()
    if tf not in TFS: raise ValueError('bad input')
    return {'grp': GRP, 'rows': memo('t' + tf, lambda: table(tf)), 'str': memo('str', strength), 'risk': memo('risk', risk), 'n': [len(SNAP), len(G['SYMS'])], 'now': int(time.time())}
def symbol(s):
    WANT[0] = time.time()
    if s not in SNAP: raise ValueError('این نماد هنوز آماده نیست؛ کمی بعد دوباره بزن')
    p, t, w = perf(s); d, D = bars(s, 'D'); h, H = bars(s, '1h'); R = []
    for n, k in (('روز', 1), ('هفته', 5), ('ماه', 21), ('۳ ماه', 63), ('یک سال', 260)): z = D[-k:]; hi, lo = float(z[:, 1].max()), float(z[:, 2].min()); R.append([n, float('%.7g' % lo), float('%.7g' % hi), r(100 * (p - lo) / (hi - lo), 0) if hi > lo else 50])
    vh = 100 * (H[:, 1] - H[:, 2]) / H[:, 3]; hr = (h % DAY) // 3600; dt = pd.to_datetime(d, unit='s'); vd = 100 * (D[:, 1] - D[:, 2]) / D[:, 3]; wd = np.asarray(dt.weekday); q = d > d[-1] - 2 * 365 * DAY
    M = pd.Series(D[:, 3], index=dt).resample('MS').last(); pr = 100 * M.pct_change(); pr = pr.iloc[1:-1]; mo = {int(k): [r(v.mean()), r((v > 0).mean()), len(v)] for k, v in pr.groupby(pr.index.month)}
    return {'s': s, 'p': float('%.7g' % p), 't': t, 'w': w, 'range': R, 'tf': {k: osc(bars(s, k)[1]) for k in TFS}, 'vh': [r(vh[hr == k].mean(), 3) if (hr == k).sum() > 20 else None for k in range(24)], 'vd': [r(vd[q & (wd == k)].mean()) if (q & (wd == k)).sum() > 20 else None for k in range(7)], 'mo': mo, 'y0': int(dt[0].year)}
def corr(s, n):
    WANT[0] = time.time()
    if s not in SNAP or n not in (30, 90, 250): raise ValueError('bad input')
    f = lambda x: (lambda q: pd.Series(np.log(q[1][-400:, 3]), index=q[0][-400:]))(bars(x, 'D')); b = f(s); o = []
    for x in SNAP:
        if x == s: continue
        m = pd.concat([b, f(x)], axis=1, join='inner').iloc[-n - 1:].diff().dropna()
        if len(m) >= n * .7: o.append([x, r(m.iloc[:, 0].corr(m.iloc[:, 1]))])
    return sorted((v for v in o if v[1] is not None), key=lambda v: -v[1])
