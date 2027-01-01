# Pivot calculator: five methods side by side for any symbol, period or hand-typed prices
import re, time
import numpy as np, pandas as pd
import live
G = {}; DAY = 86400; ROWS = ['R4', 'R3', 'R2', 'R1', 'P', 'S1', 'S2', 'S3', 'S4']; METH = ['classic', 'wood', 'cam', 'demark', 'fib']
NM = {**live.KN, 'classic': 'فلور', 'demark': 'دیمارک'}
def calc(o, h, l, c):
    R = {}; r = h - l
    for k in ('classic', 'wood', 'cam', 'fib'):
        R[k] = dict(zip(['S3', 'S2', 'S1', 'P', 'R1', 'R2', 'R3'], (float(v) for v in live.levels(h, l, c, k))))
    R['cam'].update(R4=c + r * 1.1 / 2, S4=c - r * 1.1 / 2); x = h + 2 * l + c if c < o else 2 * h + l + c if c > o else h + l + 2 * c; R['demark'] = {'R1': x / 2 - l, 'S1': x / 2 - h}; return R
def source(s, per, at=0):            # the finished period that the levels come from
    wk = s not in ('btcusd', 'ethusd'); now = at or time.time(); tf = 300 if per in live.SEC else 3600; t, a = G['bars'](s, tf)
    if s == 'xauusd' and not at: t, a = live.tip(t, a, tf)
    if per in live.SEC or per in 'DW': k = int(np.searchsorted(t, now + 2 * DAY)); w = slice(max(0, k - (20 * DAY // tf if per in live.SEC or per == 'D' else 40 * DAY // tf)), k); t, a = t[w], a[w]
    if not len(t): raise ValueError('برای این تاریخ دیتا ندارم')
    b, e, A, _, _ = live.cut(t, a, per, wk); c, ce = (int(v) for v in live.span(int(now), per, wk)); i = int(np.searchsorted(b, c)) - 1
    if i < 0: raise ValueError('برای این تاریخ دیتا ندارم')
    return {'src': [int(b[i]), int(e[i])], 'cur': [c, ce], 'ohlc': [float(v) for v in A[i]]}
def dec(v): return 2 if v > 500 else 3 if v > 20 else 5
def get(q):
    s, per, at = q.get('s', 'xauusd'), q.get('per', 'D'), float(q.get('at', 0) or 0)
    if s not in G['SYMS'] or per not in live.PERS: raise ValueError('bad input')
    at = at if 0 < at < time.time() - DAY else 0; man = all(q.get(k) not in (None, '') for k in 'ohlc')
    if man:
        o, h, l, c = (float(q[k]) for k in 'ohlc')
        if not (np.isfinite([o, h, l, c]).all() and 0 < l <= min(o, c) <= max(o, c) <= h): raise ValueError('عددها جور نیست: بالاترین باید از همه بزرگ‌تر و پایین‌ترین از همه کوچک‌تر باشد')
        r = {'ohlc': [o, h, l, c]}
    else: r = source(s, per, at)
    d = dec(r['ohlc'][3]); r['L'] = {k: {n: round(v, d) for n, v in x.items()} for k, x in calc(*r['ohlc']).items()}; r['ohlc'] = [round(v, d) for v in r['ohlc']]
    t, a = G['bars'](s, 3600) if at else G['market'].five(s); p = live.price() if s == 'xauusd' and not at else None
    if at: i = max(0, int(np.searchsorted(t, at + DAY / 2)) - 1)
    else: i = len(t) - 1
    return {**r, 's': s, 'per': per, 'at': at, 'man': man, 'd': d, 'p': round(p[1] if p else float(a[i, 3]), d), 'pt': int(p[0] if p else t[i] + (3600 if at else 300)), 'live': bool(p)}
def when(r):
    f = lambda t: G['chat'].fd(t + 14400) + (pd.to_datetime(t + 14400, unit='s').strftime('، %H:%M') if r['per'] in live.SEC else '')
    return 'دستی' if r['man'] else f(r['cur'][0]) if r['per'] in live.SEC or r['per'] == 'D' else '%s تا %s' % (f(r['cur'][0]), f(r['cur'][1] - 14401))
def text(r, kind, name):
    L = ['📌 پیوت %s %s' % (name, '' if r['man'] else live.PN[r['per']]), when(r), '']; d = r['d']
    for k in METH if kind == 'all' else [kind]:
        L += [NM[k] + ':'] + ['%s%s  %.*f' % ('🔴 ' if n[0] == 'R' else '🟢 ' if n[0] == 'S' else '🟡 ', n, d, r['L'][k][n]) for n in ROWS if n in r['L'][k]] + ['']
    L.append('از روی: باز %.*f، بالا %.*f، پایین %.*f، بسته %.*f' % sum(((d, v) for v in r['ohlc']), ()))
    if not r['man']: L.append('%s: %.*f' % ('قیمت الان' if r['live'] else 'آخرین قیمت', d, r['p']))
    return '\n'.join(L)
def send(j):
    k = j.get('kind'); q = {x: j.get(x) for x in ('s', 'per', 'at', 'o', 'h', 'l', 'c') if j.get(x) is not None}
    if k != 'all' and k not in METH: raise ValueError('bad input')
    n = re.sub(r'[^\w\s/()‌&-]', '', str(j.get('name', '')))[:40]
    if not live.tg(text(get(q), k, n or 'طلا')): raise ValueError('به تلگرام نرفت. وصل بودن تلگرام را در صفحهٔ هشدار ببین')
def gold(kind, per): r = source('xauusd', per); L = calc(*r['ohlc'])[kind]; return r['cur'][0], [(n, L[n]) for n in ROWS if n in L]
def auto():                          # send the levels when a new period begins
    for x in [x for x in live.ALERTS if x['k'] == 'pvsend']:
        c, _ = live.span(int(time.time()), x['per']); wait = 60 if x['per'] in live.SEC else 1500
        if int(c) > x['last'] and time.time() - c > wait and (live.price() or x['per'] not in live.SEC):
            x['last'] = int(c); live.fire(text(get({'per': x['per']}), x['kind'], 'طلا'))
