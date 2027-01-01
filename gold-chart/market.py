# Market overview: performance, oscillators, trend, volatility, currency strength, correlation and risk mood for every symbol
import threading, time
import numpy as np, pandas as pd
import live
G = {}; DAY = 86400; SNAP = {}; WANT = [0]; LK = threading.Lock(); C = {}
GRP = {'metal': ['xauusd', 'xagusd', 'xptcmdusd', 'xpdcmdusd', 'coppercmdusd', 'gldususd', 'gdxususd'], 'fx': ['eurusd', 'gbpusd', 'usdjpy', 'usdchf', 'usdcad', 'audusd', 'nzdusd', 'usdcnh', 'usdzar', 'dollaridxusd', 'eurjpy', 'gbpjpy', 'audjpy', 'chfjpy', 'eurgbp', 'eurchf'], 'idx': ['usa500idxusd', 'usatechidxusd', 'usa30idxusd', 'deuidxeur', 'fraidxeur', 'gbridxgbp', 'eusidxeur', 'jpnidxjpy', 'hkgidxhkd', 'chiidxusd', 'volidxusd', 'ustbondtrusd'], 'oil': ['brentcmdusd', 'lightcmdusd', 'gascmdusd'], 'coin': ['btcusd', 'ethusd']}
WIN = {'1h': 3600, '4h': 14400, '1D': DAY, '1W': 7 * DAY, '1M': 30 * DAY, '3M': 91 * DAY, '6M': 182 * DAY, '1Y': 365 * DAY}; TFS = {'15m': 900, '1h': 3600, '4h': 14400, 'D': DAY, 'W': 0}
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
def rate(o):                        # how many usual indicators point up or down; +1 up, -1 down
    m = [1 if e else -1 for e in o['ema'] if e is not None]; q = [(-1 if o[k] >= hi else 1 if o[k] <= lo else 0) for k, lo, hi in (('rsi', 30, 70), ('k', 20, 80), ('cci', -100, 100), ('wr', -80, -20)) if o.get(k) is not None]; v = m + q
    return {'ma': [m.count(1), m.count(-1)], 'os': [q.count(1), q.count(-1), q.count(0)], 's': r(100 * sum(v) / len(v), 0) if v else None}
def symbol(s):
    WANT[0] = time.time()
    if s not in SNAP: raise ValueError('این نماد هنوز آماده نیست؛ کمی بعد دوباره بزن')
    p, t, w = perf(s); d, D = bars(s, 'D'); h, H = bars(s, '1h'); R = []
    for n, k in (('روز', 1), ('هفته', 5), ('ماه', 21), ('۳ ماه', 63), ('یک سال', 260)): z = D[-k:]; hi, lo = float(z[:, 1].max()), float(z[:, 2].min()); R.append([n, float('%.7g' % lo), float('%.7g' % hi), r(100 * (p - lo) / (hi - lo), 0) if hi > lo else 50])
    vh = 100 * (H[:, 1] - H[:, 2]) / H[:, 3]; hr = (h % DAY) // 3600; dt = pd.to_datetime(d, unit='s'); vd = 100 * (D[:, 1] - D[:, 2]) / D[:, 3]; wd = np.asarray(dt.weekday); q = d > d[-1] - 2 * 365 * DAY
    M = pd.Series(D[:, 3], index=dt).resample('MS').last(); pr = 100 * M.pct_change(); pr = pr.iloc[1:-1]; mo = {int(k): [r(v.mean()), r((v > 0).mean()), len(v)] for k, v in pr.groupby(pr.index.month)}
    T = {k: osc(bars(s, k)[1]) for k in TFS}; return {'s': s, 'p': float('%.7g' % p), 't': t, 'w': w, 'range': R, 'tf': T, 'rate': {k: rate(o) for k, o in T.items()}, 'vh': [r(vh[hr == k].mean(), 3) if (hr == k).sum() > 20 else None for k in range(24)], 'vd': [r(vd[q & (wd == k)].mean()) if (q & (wd == k)).sum() > 20 else None for k in range(7)], 'mo': mo, 'y0': int(dt[0].year)}
def corr(s, n):
    WANT[0] = time.time()
    if s not in SNAP or n not in (30, 90, 250): raise ValueError('bad input')
    f = lambda x: (lambda q: pd.Series(np.log(q[1][-400:, 3]), index=q[0][-400:]))(bars(x, 'D')); b = f(s); o = []
    for x in SNAP:
        if x == s: continue
        m = pd.concat([b, f(x)], axis=1, join='inner').iloc[-n - 1:].diff().dropna()
        if len(m) >= n * .7: o.append([x, r(m.iloc[:, 0].corr(m.iloc[:, 1]))])
    return sorted((v for v in o if v[1] is not None), key=lambda v: -v[1])

# ---------- volatility by hour, weekday and month, over any part of the history ----------
SES = {'syd': 'Australia/Sydney', 'tok': 'Asia/Tokyo', 'lon': 'Europe/London', 'ny': 'America/New_York'}; NDH, NDD, NDM = (7, 30, 90, 365, 1825, 0), (30, 90, 365, 1825, 0), (12, 36, 60, 120, 0)
VC = {}
def hist(s):                        # hourly and daily bars of the whole history, remade when new prices arrive
    k = (live.VER.get(s, 0), int(time.time() // DAY)); q = VC.get(s)
    if not q or q[0] != k:
        t, a = G['bars'](s, 3600); D = live.cut(t, a, 'D', wk(s))
        if len(VC) > 3: VC.pop(next(iter(VC)), None)
        q = VC[s] = (k, t, a, D[0] + 7200, D[2])
    t, a, d, A = q[1:]
    if s == 'xauusd':
        n = len(t); t, a = live.tip(t, a, 3600)
        if len(t) > n or not np.array_equal(a[-1], q[2][-1]): w = slice(max(0, n - 60), None); D = live.cut(t[w], a[w], 'D', wk(s)); x = D[0] + 7200; k = d < x[1]; d, A = np.concatenate([d[k], x[1:]]), np.concatenate([A[k], D[2][1:]])
    return t, a, d, A
def volat(s, nh=30, nd=90, nm=12, ses='', wd=-1):
    WANT[0] = time.time()
    if s not in G['READY'] or nh not in NDH or nd not in NDD or nm not in NDM or ses not in ('', *SES) or wd not in range(-1, 7): raise ValueError('bad input')
    t, a, d, D = hist(s); end = int(t[-1]); pc = lambda z: 100 * (z[:, 1] - z[:, 2]) / z[:, 3]; w = t >= (end - nh * DAY if nh else 0); w &= np.arange(len(t)) < len(t) - 1      # the running hour is left out of the averages
    if wd >= 0: w &= ((t + 7200) // DAY + 3) % 7 == wd
    x, b = t[w], a[w]
    if ses: z = pd.to_datetime(x, unit='s', utc=True).tz_convert(SES[ses]); k = np.asarray((z.hour >= 8) & (z.hour < 17) & (z.weekday < 5)); x, b = x[k], b[k]
    v, u, h = pc(b), b[:, 1] - b[:, 2], x % DAY // 3600; few = 1 if nh == 7 or wd >= 0 and nh <= 30 and nh else 3; H = [[r(v[h == k].mean(), 4), float('%.4g' % u[h == k].mean()), int((h == k).sum())] if (h == k).sum() >= few else None for k in range(24)]
    full = np.arange(len(d)) < len(d) - 1; y = pc(D); q = (d >= (end - nd * DAY if nd else 0)) & full; wdn = (d // DAY + 3) % 7; W = [[r(y[q & (wdn == k)].mean(), 3), float('%.4g' % (D[:, 1] - D[:, 2])[q & (wdn == k)].mean()), int((q & (wdn == k)).sum())] if (q & (wdn == k)).sum() >= 3 else None for k in range(7)]
    M = live.cut(d - 7200, D, 'M', wk(s)); mt = pd.to_datetime((M[0] + M[1]) // 2, unit='s'); mv = pc(M[2]); i = np.arange(len(mv)); p = (i < len(mv) - 1) & (i > 0) & (i >= len(mv) - 1 - nm if nm else True); mo = np.asarray(mt.month); MM = [[r(mv[p & (mo == k)].mean(), 2), float('%.4g' % (M[2][:, 1] - M[2][:, 2])[p & (mo == k)].mean()), int((p & (mo == k)).sum())] if (p & (mo == k)).any() else None for k in range(1, 13)]
    c0 = t[-1]; same = (t % DAY // 3600 == c0 % DAY // 3600) & (t >= end - 30 * DAY) & (t < c0); cur = [int(c0 % DAY // 3600), r(pc(a[-1:])[0], 3), float('%.4g' % (a[-1, 1] - a[-1, 2])), r(pc(a[same]).mean(), 3) if same.sum() > 2 else None]
    # how much of a usual day is already used, and how much is usual by this time
    day = live.span(t[t >= end - 100 * DAY], 'D', wk(s))[0]; z = pd.DataFrame(a[t >= end - 100 * DAY], columns=list('ohlc')); z['d'] = day; z['e'] = t[t >= end - 100 * DAY] - day; g = z.groupby('d'); z['r'] = 100 * (g.h.cummax() - g.l.cummin()) / z.c; e = z.e.iloc[-1]; past = z[(z.d < day[-1]) & (z.e <= e)].groupby('d').r.last().tail(60); usual = y[full][-20:].mean(); today = float(y[-1])
    yr = np.asarray(pd.to_datetime(d, unit='s').year); Y = [[int(k), r(y[(yr == k) & full].mean(), 2)] for k in np.unique(yr) if ((yr == k) & full).sum() > 20]
    return {'s': s, 't': end, 'p': float('%.7g' % a[-1, 3]), 'h': H, 'd': W, 'm': MM, 'ha': r(v.mean(), 4) if len(v) else None, 'da': r(y[q].mean(), 3) if q.any() else None, 'ma': r(mv[p].mean(), 2) if p.any() else None, 'cur': cur, 'wd': int(wdn[-1]), 'mn': int(mo[-1]), 'day': [r(today), r(usual), r(past.mean()) if len(past) > 10 else None, float('%.4g' % (D[-1, 1] - D[-1, 2])), float('%.4g' % (D[full][-20:, 1] - D[full][-20:, 2]).mean())], 'y': Y, 'y0': int(yr[0])}
