# Gold chart: reads parquet files only, never writes to them
import glob, json, os, re, sys, threading, time, warnings
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
import numpy as np, pandas as pd
import live, strat, news, pivots, market, lib, trade, digest, econ
warnings.filterwarnings('ignore')
ROOT = os.environ.get('GOLD_DATA', '/opt/Gold-Market-AI-LAB/data/parquet')
CACHE = os.environ.get('CACHE_DIRECTORY') or os.environ.get('GOLD_CACHE', '/tmp/goldchart')
HERE = os.path.dirname(os.path.abspath(__file__)); GOLD = 'xauusd'
SYMS = sorted(os.path.basename(d)[:-4] for d in glob.glob(ROOT + '/*_bid') if glob.glob(d + '/*.parquet'))
START = {'usdzar': 2005}          # earlier years of usdzar are broken
DAY = 86400; LOCK = {s: threading.Lock() for s in SYMS}; READY = set(); ERR = {}

def files(s):
    F = sorted(glob.glob('%s/%s_bid/*.parquet' % (ROOT, s))); out = []
    for f in F:
        m = re.search(r'(20\d\d)', os.path.basename(f))
        if not m or int(m[1]) >= START.get(s, 0): out.append((int(m[1]) if m else 0, f))
    return out
def read(f):
    d = pd.read_parquet(f).reset_index(); low = {str(c).lower(): c for c in d.columns}
    T = next((low[x] for x in ('timestamp', 'time', 'datetime', 'ts', 'date', 'open_time', 'timestamp_utc') if x in low), None) or next(c for c in d.columns if re.search('time|date|index', str(c), re.I))
    pre = next(p for p in ('', 'bid_', 'mid_') if p + 'close' in low); s = d[T]
    if pd.api.types.is_numeric_dtype(s):
        v = float(s.dropna().iloc[0]); t = (s.astype('float64') / (1 if v < 1e11 else 1e3 if v < 1e14 else 1e6 if v < 1e17 else 1e9)).to_numpy()
    else: t = pd.to_datetime(s, utc=True).dt.tz_localize(None).astype('datetime64[ns]').astype('int64').to_numpy() / 1e9
    a = np.column_stack([d[low[pre + x]].to_numpy('float64') for x in ('open', 'high', 'low', 'close')])
    ok = np.isfinite(t) & (a > 0).all(1); t = t[ok].astype('int64'); a = a[ok]; k = np.argsort(t, kind='stable'); return t[k], a[k]
def group(t, a, tf):
    if tf > DAY: s, _, b, _, _ = live.cut(t, a, 'W' if tf == 604800 else 'M'); return s + 7200, b
    key = (t + 7200) // DAY if tf == DAY else t // tf      # trading day starts 22:00 UTC
    i = np.flatnonzero(np.r_[True, key[1:] != key[:-1]]); j = np.r_[i[1:], len(t)] - 1
    return key[i] * tf, np.column_stack([a[i, 0], np.maximum.reduceat(a[:, 1], i), np.minimum.reduceat(a[:, 2], i), a[j, 3]])
def base(s):                       # 5-minute bars, cached
    p = '%s/%s_5m.npz' % (CACHE, s); F = files(s); stamp = '|'.join('%s%d' % (f, os.path.getmtime(f)) for _, f in F)
    with LOCK[s]:
        if os.path.exists(p):
            try:
                z = np.load(p)
                if str(z['stamp']) == stamp: return z['t'], z['a'].astype('float64')
            except Exception: pass
        q = [group(*read(f), 300) for _, f in F]; t = np.concatenate([x[0] for x in q]); a = np.concatenate([x[1] for x in q])
        t, i = np.unique(t, return_index=True); a = a[i]; os.makedirs(CACHE, exist_ok=True)
        np.savez(p + '.tmp.npz', t=t, a=a.astype('float32'), stamp=stamp); os.replace(p + '.tmp.npz', p); return t, a
@lru_cache(24)
def barsv(s, tf, ver):
    t, a = base(s)
    if s in live.EXTRA: x, y = group(*live.EXTRA[s], 300); w = x > t[-1]; t, a = np.concatenate([t, x[w]]), np.concatenate([a, y[w]])
    return (t, a) if tf == 300 else group(t, a, tf)
def bars(s, tf): return barsv(s, tf, live.VER.get(s, 0))
def rk(): return len(READY), sum(live.VER.values())
@lru_cache(6)
def year(f, m): return read(f)
def window(s, tf, to, n, fwd):
    if tf == 60:
        F = files(s); y = time.gmtime(max(0, min(to, 4e9))).tm_year; k = [i for i, (Y, _) in enumerate(F) if Y <= y]; k = k[-1] if k else 0
        q = [year(f, os.path.getmtime(f)) for _, f in F[max(0, k - (not fwd)):k + 1 + bool(fwd)]]; t = np.concatenate([x[0] for x in q]); a = np.concatenate([x[1] for x in q])
        if s in live.EXTRA: x, b = live.EXTRA[s]; w = x > t[-1]; t, a = np.concatenate([t, x[w]]), np.concatenate([a, b[w]])
    else: t, a = bars(s, tf)
    if s == GOLD and (fwd or to > t[-1]): t, a = live.tip(t, a, tf)
    i = int(np.searchsorted(t, to, 'right' if fwd else 'left')); w = slice(i, i + n) if fwd else slice(max(0, i - n), i)
    return {'t': t[w].tolist(), **{k: [float('%.7g' % v) for v in a[w, x]] for x, k in enumerate('ohlc')}}

@lru_cache(150)
def rets(s, tf):                   # % change per bar and its size relative to the usual size before it
    t, a = bars(s, tf); r = np.full(len(t), np.nan); r[1:] = 100 * np.diff(np.log(a[:, 3])); d = np.r_[0, np.diff(t)]
    r[(d > 4 * DAY) if tf == DAY else (d != tf)] = np.nan
    r = pd.Series(r, index=t); n = 100 if tf == DAY else 500; return r, r / r.rolling(n, min_periods=n // 2).std().shift(1)
@lru_cache(150)
def pair(s, tf):
    g, _ = rets(GOLD, tf); nx = g.shift(-1); r, z = rets(s, tf); d = pd.DataFrame({'g': g, 'nx': nx, 'r': r, 'z': z}, index=g.index); return d[d.g.notna() & d.r.notna()]
def stat(d):
    x, y = d.g, d.nx.dropna(); f = lambda v: round(float(v), 4) if len(d) and np.isfinite(v) else 0
    return {'n': len(d), 'now': f(x.mean()), 'nowUp': f((x > 0).mean()), 'next': f(y.mean()), 'nextUp': f((y > 0).mean())}
@lru_cache(8)
def react(tf, n):
    out = []
    for s in SYMS:
        if s == GOLD or s not in READY: continue
        d = pair(s, tf)
        if len(d) < 200: continue
        rec = d[d.index > d.index[-1] - 3 * 365 * DAY]
        out.append({'s': s, 'c': round(float(d.g.corr(d.r)), 3), 'c3': round(float(rec.g.corr(rec.r)), 3), 'from': int(d.index[0]), 'up': stat(d[d.z > 2]), 'dn': stat(d[d.z < -2])})
    g, _ = rets(GOLD, tf); return {'rows': sorted(out, key=lambda x: -abs(x['c'])), 'baseUp': round(float((g.dropna() > 0).mean()), 4)}
def detail(s, tf):
    d = pair(s, tf); y = pd.to_datetime(d.index, unit='s').year; e = d[d.z.abs() > 2]; e = e[e.index > e.index[-1] - 5 * 365 * DAY] if len(e) else e; e = e.loc[e.z.abs().sort_values(ascending=False).index[:12]]
    return {'years': [[int(k), round(float(v.g.corr(v.r)), 3)] for k, v in d.groupby(y) if len(v) > 60],
            'ev': [[int(i), round(v.r, 3), round(v.g, 3), round(v.nx, 3) if np.isfinite(v.nx) else None] for i, v in e.sort_index(ascending=False).iterrows()]}
@lru_cache(8)
def big(tf, y, n, side=0):
    g, z = rets(GOLD, tf); w = pd.to_datetime(g.index, unit='s').year; q = g[(w == y) if y else np.ones(len(g), bool)].dropna(); q = q[q * side > 0] if side else q; q = q.loc[q.abs().sort_values(ascending=False).index[:30]]; out = []
    nx = g.shift(-1)
    for t, v in q.items():
        o = []
        for s in SYMS:
            if s == GOLD or s not in READY: continue
            r, k = rets(s, tf)
            if t in k.index and np.isfinite(k[t]) and abs(k[t]) > 2: o.append([s, round(float(r[t]), 3), round(float(k[t]), 1)])
        out.append({'t': int(t), 'g': round(float(v), 3), 'nx': round(float(nx[t]), 3) if np.isfinite(nx[t]) else None, 'o': sorted(o, key=lambda x: -abs(x[2]))[:5]})
    return out
@lru_cache(4)
def hours(y):
    g, _ = rets(GOLD, 3600); d = g.dropna(); w = pd.to_datetime(d.index, unit='s'); k = np.asarray(w.year >= y); d = d[k]; h = np.asarray(w.hour)[k]; dg, _ = rets(GOLD, DAY); dg = dg.dropna(); W = pd.to_datetime(dg.index, unit='s'); k = np.asarray(W.year >= y); dg = dg[k]; wd = np.asarray(W.weekday)[k]
    f = lambda v: [len(v), round(float(v.abs().mean()), 4), round(float((v > 0).mean()), 4)]
    return {'h': {int(i): f(d[h == i]) for i in range(24) if (h == i).sum() > 50}, 'd': {int(i): f(dg[wd == i]) for i in range(5) if (wd == i).any()}}

MACRO = os.path.dirname(ROOT.rstrip('/')) + '/macro'
EV = {'NFP': ('PAYEMS', 'diff'), 'CPI': ('CPIAUCSL', 'pct'), 'CORE': ('CPILFESL', 'pct'), 'UNRATE': ('UNRATE', 'last'), 'PCE': ('PCEPILFE', 'pct'), 'PPI': ('PPIACO', 'pct'), 'RETAIL': ('RSAFS', 'pct'), 'CLAIMS': ('ICSA', 'avg'), 'FED': ('DFEDTARU', 'fed')}
def ny(days, hh, mm): return ((pd.DatetimeIndex(days).normalize() + pd.Timedelta(hours=hh, minutes=mm)).tz_localize('America/New_York').tz_convert('UTC').tz_localize(None).astype('datetime64[ns]').astype('int64') // 10**9).to_numpy()
def px(T):                          # gold price known at time T
    t, a = bars(GOLD, 300); T = np.asarray(T, 'int64'); i = np.searchsorted(t, T, 'left') - 1; j = np.clip(i, 0, None); return np.where((i >= 0) & (T - t[j] <= 1800), a[j, 3], np.nan)
def after(T):
    T = np.asarray(T, 'int64'); fri = pd.to_datetime(T, unit='s').weekday == 4; p = px(T); return {k: 100 * (px(T + s) / p - 1) for k, s in (('m5', 300), ('h1', 3600), ('h4', 14400), ('d1', np.where(fri, 3 * DAY, DAY)))}
@lru_cache(20)
def releases(k):                    # publication day, first printed number, what the trend was before it
    sid, how = EV[k]; out = []
    if how == 'fed':
        d = pd.read_parquet('%s/fred/parquet/%s.parquet' % (MACRO, sid)); d['o'] = pd.to_datetime(d.observation_date); d = d.dropna(subset=['value']).sort_values('o'); v = d.value.to_numpy('float64')
        for i in np.flatnonzero(np.diff(v)) + 1:
            q = d.o.iloc[i] - pd.Timedelta(days=1)
            if q.year >= 2013 and (q.year, q.month) != (2020, 3): out.append((q, v[i], v[i - 1]))
    else:
        d = pd.read_parquet('%s/alfred/parquet/%s.parquet' % (MACRO, sid)); o = pd.to_datetime(d.observation_date).to_numpy('datetime64[D]'); a = pd.to_datetime(d.vintage_start.astype(str), errors='coerce').to_numpy('datetime64[D]')
        e = d.vintage_end.astype(str).str[:10]; b = pd.to_datetime(e.where(e < '2200', '2200-01-01'), errors='coerce').to_numpy('datetime64[D]'); val = d.value.to_numpy('float64'); s = np.lexsort((a, o)); o, a, b, val = o[s], a[s], b[s], val[s]; seen = None
        for v in np.unique(a[~np.isnat(a)]):
            w = (a <= v) & (b >= v) & np.isfinite(val); x = o[w]
            if len(x) < 6: continue
            new = seen is not None and x[-1] > seen; seen = x[-1] if seen is None else max(seen, x[-1])
            if not new or (v - x[-1]).astype(int) > (15 if how == 'avg' else 100): continue
            z = val[w][-6:]; m = np.diff(z) if how == 'diff' else 100 * (z[1:] / z[:-1] - 1) if how == 'pct' else z
            out.append((pd.Timestamp(v), m[-1], m[-4:-1].mean() if how in ('diff', 'pct') else m[-2] if how == 'last' else m[-5:-1].mean()))
    q = pd.DataFrame(out, columns=['day', 'x', 'ref']); q['T'] = ny(q.day, *((14, 0) if how == 'fed' else (8, 30))) if len(q) else []
    for c, v in after(q['T'].to_numpy('int64')).items(): q[c] = v
    return q
def events(y):
    y = max(y, 2003); D = pd.bdate_range('%d-01-01' % y, pd.to_datetime(bars(GOLD, 300)[0][-1], unit='s').normalize()); out = []; base_ = {t: after(ny(D, *t)) for t in ((8, 30), (14, 0))}; f = lambda v: round(float(v), 4) if np.isfinite(v) else None
    for k in EV:
        try: q = releases(k)
        except Exception as e: out.append({'k': k, 'err': '%s: %s' % (type(e).__name__, str(e)[:80])}); continue
        q = q[(q.day.dt.year >= y) & q.h1.notna()]; b = base_[(14, 0) if k == 'FED' else (8, 30)]; w = ~np.isin(D.values.astype('datetime64[D]'), q.day.values.astype('datetime64[D]'))
        g = lambda d: {'n': len(d), **{c: f(d[c].mean()) for c in ('m5', 'h1', 'h4', 'd1')}, 'up': f((d.h1 > 0).mean())} if len(d) else {'n': 0}
        out.append({'k': k, 'n': len(q), 'r5': f(q.m5.abs().median() / np.nanmedian(np.abs(b['m5'][w]))) if len(q) else None, 'r1': f(q.h1.abs().median() / np.nanmedian(np.abs(b['h1'][w]))) if len(q) else None, 'hi': g(q[q.x > q.ref + 1e-9]), 'lo': g(q[q.x < q.ref - 1e-9])})
    return sorted(out, key=lambda x: -(x.get('r5') or 0))
def evlist(k, y):
    q = releases(k); q = q[(q.day.dt.year >= y) & q.h1.notna()].iloc[::-1][:60]; f = lambda v: round(float(v), 3) if np.isfinite(v) else None
    return [[int(v['T']), f(v.x), f(v.ref), f(v.m5), f(v.h1), f(v.d1)] for _, v in q.iterrows()]

SIDE = ['eurusd', 'usdjpy', 'xagusd']; HOR = (1, 5, 20)
@lru_cache(8)
def feats(tf, ready):              # state of the market at the close of every gold bar; uses only that bar and earlier ones
    t, a = bars(GOLD, tf); c = pd.Series(a[:, 3]); H, L = pd.Series(a[:, 1]), pd.Series(a[:, 2]); pc = c.shift(1); lc = np.log(c); w = lambda s, n: s.ewm(alpha=1 / n, adjust=False, min_periods=n).mean(); em = lambda s, n: s.ewm(span=n, adjust=False, min_periods=n).mean()
    atr = w(pd.concat([H - L, (H - pc).abs(), (L - pc).abs()], axis=1).max(axis=1), 14); d = c.diff(); up, dn = w(d.clip(lower=0), 14), w(-d.clip(upper=0), 14); rsi = 100 * up / (up + dn).replace(0, np.nan)
    m = em(c, 12) - em(c, 26); mh = (m - em(m, 9)) / atr; sd = c.rolling(20).std(); e50, e200 = em(c, 50), em(c, 200); vol = lc.diff().rolling(100).std(); F = {'rsi': rsi / 15, 'macd': mh * 2, 'bb': (c - c.rolling(20).mean()) / sd.replace(0, np.nan), 'e50': (c - e50) / atr / 3, 'e200': (c - e200) / atr / 6, 'r5': lc.diff(5) / vol / 5 ** .5, 'r20': lc.diff(20) / vol / 20 ** .5, 'atr': np.log(atr / atr.rolling(100).mean()) * 2}
    for s in SIDE:
        if s in READY:
            tt, aa = bars(s, tf); i = np.searchsorted(tt, t, 'right') - 1; j = np.clip(i, 0, None); x = pd.Series(np.where((i >= 0) & (t - tt[j] < 5 * tf), np.log(aa[j, 3]), np.nan)); F[s] = x.diff(5) / x.diff().rolling(100).std().replace(0, np.nan) / 5 ** .5
    X = pd.DataFrame(F).clip(-4, 4); Y = np.column_stack([100 * (lc.shift(-k) - lc) for k in HOR]); return t, X.to_numpy('float32'), list(F), Y, {'rsi': rsi, 'e50': c / e50 - 1, 'e200': c / e200 - 1, 'macd': mh, 'bb': F['bb'], 'atr': 100 * atr / c}
def near(X, ok, i, k, n):          # n most similar earlier bars, at least k bars apart and with a finished outcome
    e = i - k
    if e < 500: return np.array([], int)
    d = ((X[:e] - X[i]) ** 2).sum(1); d[~ok[:e]] = np.inf; out, used = [], set(); m = min(e - 1, n * 25)
    q = np.argpartition(d, m)[:m]
    for j in q[np.argsort(d[q])]:
        b = int(j) // k
        if np.isfinite(d[j]) and not ({b - 1, b, b + 1} & used): used.add(b); out.append(int(j))
        if len(out) == n: break
    return np.array(out, int)
def start(t): return t >= 1199145600                    # 2008 on; earlier minutes are too thin
def similar(tf, to):
    t, X, N, Y, S = feats(tf, rk()); ok = np.isfinite(X).all(1) & start(t); w = np.flatnonzero(ok & (t < to) & (t + tf - 7200 * (tf == DAY) <= time.time()))
    if not len(w): raise ValueError('no data')
    i = int(w[-1]); f = lambda v: round(float(v), 4) if np.isfinite(v) else None; R = []
    for h, k in enumerate(HOR):
        j = near(X, ok, i, k, 100); y = Y[j, h]; b = Y[:max(0, i - k)][ok[:max(0, i - k)], h]
        R.append({'k': k, 'n': len(y), 'up': f((y > 0).mean()) if len(y) else None, 'med': f(np.median(y)) if len(y) else None, 'lo': f(np.percentile(y, 10)) if len(y) else None, 'hi': f(np.percentile(y, 90)) if len(y) else None, 'base': f((b > 0).mean()) if len(b) else None, 'real': f(Y[i, h])})
    j = near(X, ok, i, 5, 12); return {'t': int(t[i]), 'p': f(bars(GOLD, tf)[1][i, 3]), 's': {k: f(v.iloc[i]) for k, v in S.items()}, 'side': [s for s in SIDE if s in N], 'r': R, 'ex': [[int(t[x]), f(Y[x, 1])] for x in j]}
@lru_cache(6)
def exam(tf, ready):               # would this method have been right in the last years, seeing only the past each time?
    t, X, N, Y, S = feats(tf, ready); ok = np.isfinite(X).all(1) & start(t); w = np.flatnonzero(ok & np.isfinite(Y[:, 1]) & (t >= 1577836800)); w = np.unique(w[np.linspace(0, len(w) - 1, min(400, len(w))).astype(int)]) if len(w) else w; hit = base = n = 0
    for i in w:
        j = near(X, ok, int(i), 5, 60)
        if len(j) < 40 or Y[i, 1] == 0: continue
        up = Y[i, 1] > 0; hit += ((Y[j, 1] > 0).mean() > .5) == up; base += up; n += 1
    return {'n': n, 'hit': round(hit / n, 4) if n else None, 'base': round(base / n, 4) if n else None}

STATE = os.environ.get('STATE_DIRECTORY') or CACHE; NEWS, CAL, NERR = {}, {}, {}
FEEDS = {'FXStreet': 'https://www.fxstreet.com/rss/news', 'investingLive': 'https://investinglive.com/feed/', 'Investing.com': 'https://www.investing.com/rss/news_11.rss', 'Fed': 'https://www.federalreserve.gov/feeds/press_monetary.xml'}
CALURL = 'https://nfs.faireconomy.media/ff_calendar_thisweek.json'
KEY = re.compile(r'\b(gold|xau|bullion|precious|fed|fomc|powell|cpi|ppi|pce|inflation|payrolls?|nfp|jobless|unemployment|treasury|yields?|us dollar|dxy|rate (cut|hike|decision)s?|tariffs?|war|iran|israel|russia|ukraine|missiles?|sanctions?|central banks?)\b', re.I)
def get(u):
    import urllib.request
    with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'gold-chart/1.0 (personal reader)'}), timeout=25) as f: return f.read(4000000)
def items(src, raw):
    import xml.etree.ElementTree as E, html
    from email.utils import parsedate_to_datetime as pd_
    from datetime import datetime, timezone
    if b'<!ENTITY' in raw: raise ValueError('entity')
    for i in E.fromstring(raw).iter('item'):
        T, L, D = ((i.findtext(k) or '').strip() for k in ('title', 'link', 'pubDate')); T = html.unescape(T)[:250]
        try: d = pd_(D)
        except Exception:
            try: d = datetime.strptime(D, '%Y-%m-%d %H:%M:%S')
            except ValueError: continue
        t = int((d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp())
        if T and L.startswith(('https://', 'http://')): yield L, {'t': t, 'x': T, 's': src, 'l': L, 'k': int(src == 'Fed' or bool(KEY.search(T)))}
def cal(raw):
    from datetime import datetime
    for e in json.loads(raw):
        t = int(datetime.fromisoformat(e['date']).timestamp()); yield '%d|%s|%s' % (t, e['country'], e['title']), {'t': t, 'x': str(e['title'])[:120], 'c': str(e['country']), 'i': str(e['impact']), 'f': str(e.get('forecast') or ''), 'p': str(e.get('previous') or '')}
def save(n, d):
    os.makedirs(STATE, exist_ok=True); p = '%s/%s.json' % (STATE, n); open(p + '.tmp', 'w').close(); os.chmod(p + '.tmp', 0o600); open(p + '.tmp', 'w').write(json.dumps(d, ensure_ascii=False)); os.replace(p + '.tmp', p)
def newsloop():
    for n, d in (('news', NEWS), ('calendar', CAL)):
        try: d.update(json.load(open('%s/%s.json' % (STATE, n))))
        except Exception: pass
    k = 0
    while True:
        for s, u in FEEDS.items():
            try:
                for l, v in items(s, get(u)):
                    if l not in NEWS or NEWS[l]['x'] != v['x']: NEWS[l] = v
                NERR.pop(s, None)
            except Exception as e: NERR[s] = '%s: %s' % (type(e).__name__, str(e)[:80])
        if k % 12 == 0:
            try: CAL.update(cal(get(CALURL))); NERR.pop('calendar', None); save('calendar', CAL)
            except Exception as e: NERR['calendar'] = '%s: %s' % (type(e).__name__, str(e)[:80])
        for x in sorted(NEWS, key=lambda x: NEWS[x]['t'])[:-60000]: del NEWS[x]
        save('news', NEWS); k += 1; time.sleep(300)

def pk(q):
    k, p = q.get('kind', 'classic'), q.get('per', 'D')
    if k not in live.KINDS or p not in live.PERS: raise ValueError('bad input')
    return k, p
def trim():                         # give freed memory back to the system
    import ctypes, gc
    gc.collect()
    try: import pyarrow; pyarrow.default_memory_pool().release_unused()
    except Exception: pass
    try: ctypes.CDLL('libc.so.6').malloc_trim(0)
    except Exception: pass
def warm():
    for s in [GOLD] + [x for x in SYMS if x != GOLD]:
        try: market.snap(s, *base(s)); READY.add(s); trim()
        except Exception as e: ERR[s] = '%s: %s' % (type(e).__name__, str(e)[:100]); print('KHATA', s, ERR[s], flush=True)
    print('AMADE', len(READY), flush=True)
GATE = threading.BoundedSemaphore(4)      # visitors share at most four requests at a time
OPEN = {'', 'index.html', 'market.js', 'status', 'bars', 'react', 'detail', 'big', 'hours', 'similar', 'exam', 'ask', 'live', 'pivots', 'allpiv', 'calc', 'strat', 'touch', 'symbol', 'corr', 'market', 'events', 'evlist', 'news', 'mine', 'report', 'lib', 'panels.js', 'trade.js', 'trade', 'sim', 'audit', 'volat', 'digest'}
FILES = {}
class H(BaseHTTPRequestHandler):
    pub, timeout = False, 40
    def log_message(self, *a): pass
    def static(self, name, ct):
        import gzip, hashlib
        f = HERE + '/' + name; m = os.path.getmtime(f)
        if FILES.get(name, (0,))[0] != m: b = gzip.compress(open(f, 'rb').read(), 9); FILES[name] = (m, b, '"%s"' % hashlib.md5(b).hexdigest())
        _, b, tag = FILES[name]; same = self.headers.get('If-None-Match') == tag; self.send_response(304 if same else 200)
        for k, v in (('Content-Type', ct), ('ETag', tag), ('Cache-Control', 'no-cache'), ('Vary', 'Accept-Encoding'), *(() if same else (('Content-Encoding', 'gzip'), ('Content-Length', str(len(b)))))): self.send_header(k, v)
        self.end_headers(); same or self.wfile.write(b)
    def out(self, code, body, ct):
        import gzip
        body = gzip.compress(body, 5); self.send_response(code)
        for k, v in (('Content-Type', ct), ('Content-Encoding', 'gzip'), ('Cache-Control', 'no-store'), ('Content-Length', str(len(body)))): self.send_header(k, v)
        self.end_headers(); self.wfile.write(body)
    def do_POST(self):               # the custom header keeps other websites from sending this
        try:
            if self.headers.get('X-Gold') != '1' or not self.path.endswith(('/mine', '/login') if self.pub else '/alerts'): return self.out(403, b'{"error":"no"}', 'application/json')
            if self.pub:
                j = json.loads(self.rfile.read(min(20000, int(self.headers.get('Content-Length', 0))))); k = self.headers.get('X-Key', '')
                enter = self.path.endswith('/login')
                if not isinstance(j, dict) or not (enter or live.bykey(k)): raise ValueError('اول تلگرامت را وصل کن')
                if not GATE.acquire(timeout=25): raise ValueError('سرور الان شلوغ است؛ کمی بعد دوباره بزن')
                try: return self.out(200, json.dumps(live.login(j, k) if enter else live.mine(k, j)).encode(), 'application/json')
                finally: GATE.release()
            live.edit(json.loads(self.rfile.read(min(20000, int(self.headers.get('Content-Length', 0)))))); self.out(200, json.dumps(live.state()).encode(), 'application/json')
        except Exception as e: self.out(400, json.dumps({'error': str(e)[:150]}).encode(), 'application/json')
    def do_GET(self):
        if not self.pub: return self.page()
        if not GATE.acquire(timeout=25): return self.out(503, '{"error":"سرور الان شلوغ است؛ کمی بعد دوباره بزن"}'.encode(), 'application/json')
        w = market.WANT[0]
        try: self.page()
        finally:
            if market.WANT[0] != w and w < time.time() - 1800: market.WANT[0] = w      # visitors do not start extra downloads
            GATE.release()
    def page(self):
        u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}; p = u.path.rsplit('/', 1)[-1]
        try:
            if p in ('', 'index.html'): return self.static('index.html', 'text/html; charset=utf-8')
            if self.pub and p not in OPEN: return self.out(404, b'{}', 'application/json')
            if p in ('market.js', 'panels.js', 'trade.js'): return self.static(p, 'text/javascript; charset=utf-8')
            if self.pub and p not in ('mine', 'status') and not live.bykey(self.headers.get('X-Key', '')): return self.out(401, '{"error":"اول وارد حسابت شو"}'.encode(), 'application/json')
            if p == 'market': return self.out(200, json.dumps(market.page(q.get('tf', 'D'))).encode(), 'application/json')
            s = q.get('s', GOLD); tf = int(q.get('tf', 3600)); y = int(q.get('y', 0))
            if p == 'mine' and self.pub: return self.out(200, json.dumps(live.mine(self.headers.get('X-Key', ''))).encode(), 'application/json')
            if p == 'live' and self.pub: return self.out(200, json.dumps(live.now()).encode(), 'application/json')
            if s not in SYMS or tf not in (60, 300, 900, 3600, 14400, DAY, *((604800, 2592000) if p == 'bars' else ())): raise ValueError('bad input')
            if p == 'status': r = {'pub': True} if self.pub and not live.bykey(self.headers.get('X-Key', '')) else {'syms': SYMS, 'ready': len(READY), 'err': {} if self.pub else ERR, 'pub': self.pub}
            elif p == 'bars': r = window(s, tf, float(q.get('to', 4e9)), max(1, min(3000, int(q.get('n', 800)))), q.get('fwd') == '1')
            elif p == 'react': r = react(max(3600, tf), len(READY))
            elif p == 'detail': r = detail(s, max(3600, tf))
            elif p == 'big': r = big(max(3600, tf), y, len(READY))
            elif p == 'hours': r = hours(y)
            elif p == 'similar': r = similar(max(3600, tf), float(q.get('to', 4e9)))
            elif p == 'exam': r = exam(max(3600, tf), len(READY))
            elif p == 'ask': r = chat.reply(q.get('q', ''), q.get('p', ''), not self.pub)
            elif p == 'report': r = {'x': news.report()}
            elif p == 'live': r = live.state()
            elif p == 'symbol': r = market.symbol(s)
            elif p == 'corr': r = market.corr(s, int(q.get('n', 90)))
            elif p == 'calc': r = pivots.get(q)
            elif p == 'allpiv': r = live.allpiv(pk(q)[0], float(q.get('at', 0)))
            elif p == 'pivots': r = live.pivots(*pk(q), float(q.get('to', 4e9)))
            elif p == 'strat':
                n, d = q.get('n'), q.get('trend') == '1'
                if n not in strat.ALL: raise ValueError('bad input')
                r = strat.run(n, *(pk(q) if n.startswith('pv_') else ('classic', 'D')), d)
            elif p == 'lib':
                if q.get('f') not in lib.TF: raise ValueError('bad input')
                r = lib.table(q['f'], q.get('trend') == '1')
            elif p == 'digest': k = live.bykey(self.headers.get('X-Key', '')) if self.pub else None; r = {'x': digest.text(digest.check({**q, 'it': q.get('it', '').split(','), 'at': q.get('at', '').split(',')}), live.user(k) if k else live.OWNER) or 'الان چیزی برای نمایش نیست.'}
            elif p == 'volat': r = market.volat(s, *(int(q.get(k, v)) for k, v in (('nh', 30), ('nd', 90), ('nm', 12))), q.get('ses', ''), int(q.get('wd', -1)))
            elif p == 'trade': r = trade.view(live.bykey(self.headers.get('X-Key', '')) if self.pub else None)
            elif p == 'sim': r = trade.sim(q)
            elif p == 'audit': r = trade.audit()
            elif p == 'touch': r = strat.touch(*pk(q))
            elif p == 'events': r = events(y)
            elif p == 'evlist': r = evlist(q['k'], y)
            elif p == 'news':
                a, b = float(q.get('from', 0)), float(q.get('to', 4e9)); L = sorted((v for v in list(NEWS.values()) if a <= v['t'] < b and (v['k'] or q.get('all') == '1')), key=lambda v: -v['t'])[:200]
                now = time.time(); r = {'news': news.withgold(L), 'terr': news.TERR, 'cal': sorted(({**v, 'fa': news.calfa(v['x'])} for v in list(CAL.values()) if now - 43200 < v['t'] < now + 8 * DAY and v['i'] in ('High', 'Medium')), key=lambda v: v['t']), 'err': NERR}
            else: return self.out(404, b'{}', 'application/json')
            self.out(200, json.dumps(r).encode(), 'application/json')
        except (BrokenPipeError, ConnectionResetError, TimeoutError): pass
        except Exception as e: self.out(400, json.dumps({'error': 'این بخش الان جواب نداد' if self.pub and not isinstance(e, ValueError) else '%s: %s' % (type(e).__name__, str(e)[:150])}).encode(), 'application/json')
if __name__ == '__main__':
    import chat; chat.G = live.G = strat.G = news.G = pivots.G = market.G = lib.G = trade.G = digest.G = econ.G = globals(); globals()['chat'] = chat
    live.load()
    if GOLD not in SYMS: sys.exit('xauusd_bid peyda nashod: ' + ROOT)
    threading.Thread(target=warm, daemon=True).start(); [threading.Thread(target=f, daemon=True).start() for f in (newsloop, live.loop, live.loop2, live.people, news.translator, lib.warm, trade.warm, econ.loop)]
    P = type('P', (H,), {'pub': True}); threading.Thread(target=ThreadingHTTPServer(('127.0.0.1', int(os.environ.get('PUBPORT', 8491))), P).serve_forever, daemon=True).start()      # read-only copy for other people
    ThreadingHTTPServer(('127.0.0.1', int(os.environ.get('PORT', 8490))), H).serve_forever()
