# A message the person puts together: chosen contents, sent after every new candle of a chosen size
import time
import numpy as np, pandas as pd
import live
G = {}; DAY = 86400; EVERY = ('15m', '30m', '1h', '4h', 'D', 'W')
IT = {'px': 'قیمت و کندل تازه', 'chgs': 'تغییر طلا', 'gram': 'طلای گرمی', 'mkt': 'دلار، نقره و بورس', 'fx': 'یورو، پوند و ین', 'oil': 'نفت و بیت‌کوین', **{'pv:' + p: 'پیوت ' + live.PN[p] for p in ('15m', '30m', '1h', '4h', 'D', 'W', 'M', 'Y')}, 'near': 'نزدیک‌ترین سطح‌ها', 'rsi': 'RSI', 'tr': 'روند', 'vol': 'نوسان', 'res': 'نتیجهٔ خبرها و واکنش طلا', 'cal': 'خبرهای پیش رو', 'hl': 'تیترهای تازه', 'acc': 'حساب تمرینی'}
TFN = {'15m': '۱۵ دقیقه', '1h': '۱ ساعت', '4h': '۴ ساعت', 'D': 'روزانه'}
SYM = {'mkt': [('شاخص دلار', 'dollaridxusd'), ('نقره', 'xagusd'), ('S&P 500', 'usa500idxusd')], 'fx': [('یورو', 'eurusd'), ('پوند', 'gbpusd'), ('دلار به ین', 'usdjpy')], 'oil': [('نفت برنت', 'brentcmdusd'), ('بیت‌کوین', 'btcusd')]}
def need():                         # symbols that somebody's message shows, so their prices are kept fresh
    A = [x for L in [live.ALERTS] + [v.get('a', []) for v in list(live.SUBS.values()) if v.get('ok')] for x in list(L) if x['k'] == 'digest']; return {s for x in A for i in x['it'] if i in SYM for _, s in SYM[i]}
def check(j):
    it = [i for i in IT if i in (j.get('it') or [])]
    if not it: raise ValueError('دست‌کم یک چیز انتخاب کن')
    if j.get('per') not in EVERY or j.get('kind', 'classic') not in ('classic', 'wood', 'cam', 'fib'): raise ValueError('bad input')
    at = sorted({int(h) for h in j.get('at') or [] if str(h).isdigit() and int(h) < 24})
    if j.get('mode') == 'clock' and not at: raise ValueError('دست‌کم یک ساعت انتخاب کن')
    return {**({'at': at} if j.get('mode') == 'clock' else {}), 'mode': 'clock' if j.get('mode') == 'clock' else 'bar', 'per': j['per'], 'kind': j.get('kind', 'classic'), 'it': it, 'chg': int(bool(j.get('chg', 1)))}
def label(x):
    pv = [live.PN[i[3:]] for i in x['it'] if i[:3] == 'pv:']; L = [IT[i] for i in x['it'] if i[:3] != 'pv:']; L = L[:3] + ['%d چیز دیگر' % (len(L) - 3)] if len(L) > 4 else L; return '%s: %s' % ('هر روز ساعت ' + '، '.join(map(str, x['at'])) if x.get('at') else 'بعد از هر کندل ' + live.PN[x['per']], '، '.join((['پیوت ' + ' و '.join(pv) + ' (' + live.KN[x['kind']].split(' ')[0] + ')'] if pv else []) + L))
def text(x, u=None, last=None, c=None):      # last: start of the candle at the message before; None shows everything
    it, kind, per = x['it'], x['kind'], 'D' if x.get('at') else x['per']; now = time.time(); p = live.price(); L = []; M = G['market']; sg = lambda v: '%+.2f%%' % v
    pn = p[1] if p else live.MEM.get('p') or float(G['bars']('xauusd', 300)[1][-1, 3]); add = lambda *q: L.extend(['', *q])
    def px():
        s, e, a = live.series(per); w = e <= (c or now) + 60
        if not x.get('at'): s, a = s[w], a[w]
        o, h, l, z = a[-1]; add(('روز جاری: باز %.2f، الان %.2f (%s)' if x.get('at') else 'کندل ' + live.PN[per] + ': باز %.2f، بسته %.2f (%s)') % (o, z, sg(100 * (z / o - 1))), 'بالا %.2f، پایین %.2f' % (h, l))
    def pv(q):
        if last is not None and x['chg'] and int(live.span(int(now), q)[0]) == int(live.span(int(last), q)[0]): return        # this pivot has not changed since the last message
        V = live.today(kind, q)[2]; add('پیوت %s %s: %.2f' % (live.KN[kind].split(' ')[0], live.PN[q], V[3]), '🔴 مقاومت: %.2f / %.2f / %.2f' % tuple(V[4:]), '🟢 حمایت: %.2f / %.2f / %.2f' % tuple(V[2::-1]))
    def near():
        Q = [i[3:] for i in it if i[:3] == 'pv:'] or ['D', 'W', 'M']; Z = sorted((float(v), n, q) for q in Q for n, v in zip(('S3', 'S2', 'S1', 'P', 'R1', 'R2', 'R3'), live.today(kind, q)[2])); f = lambda z: '%.2f (%s %s، %.1f دلار)' % (z[0], z[1], live.PN[z[2]], abs(z[0] - pn)); up, dn = [z for z in Z if z[0] > pn], [z for z in Z if z[0] <= pn]
        add(*(['⬆️ سطح بالا: ' + f(up[0])] if up else []), *(['⬇️ سطح پایین: ' + f(dn[-1])] if dn else []))
    def rsi(): add('RSI: ' + '، '.join('%s %.0f' % (TFN[q], live.rsi(M.bars('xauusd', q)[1][-400:, 3])[-1]) for q in TFN))
    def tr():
        f = lambda s: '—' if s is None else 'بالا' if s >= 20 else 'پایین' if s <= -20 else 'بی‌طرف'
        add('اندیکاتورها: ' + '، '.join('%s %s' % (TFN[q], f(M.rate(M.osc(M.bars('xauusd', q)[1]))['s'])) for q in TFN))
    def vol(): d = M.volat('xauusd')['day']; add('نوسان امروز: %.2f%% از %.2f%% معمول (%.0f٪)' % (d[0], d[1], 100 * d[0] / d[1]))
    def rates(i):
        R = []
        for n, s in SYM[i]:
            if s not in M.SNAP: continue
            pr, t, w = M.perf(s); R.append('%s: %s%s%s' % (n, ('%.5g' % pr) if pr < 1000 else '%.0f' % pr, ' (%s)' % sg(w['1D']) if w.get('1D') is not None else '', '' if now - t < 7200 else ' — آخرین قیمت'))
        if R: add(*R)
    def chgs():
        w = M.perf('xauusd')[2]; add('تغییر طلا: ' + '، '.join('%s %s' % (n, sg(w[q])) for n, q in (('۱ ساعت', '1h'), ('۴ ساعت', '4h'), ('۱ روز', '1D'), ('۱ هفته', '1W'), ('۱ ماه', '1M')) if w.get(q) is not None))
    def gram():                       # the dirham is fixed at 3.6725 to the dollar
        g = pn / 31.1034768; add('هر گرم طلا (ارزش جهانی، بدون اجرت):', *['عیار %d: %.2f دلار، %.2f درهم' % (k, g * k / 24, g * k / 24 * 3.6725) for k in (24, 22, 21, 18)])
    def res():
        E = G['econ'].recent(24 if last is None else max(1, min(72, (now - last) / 3600)))
        if E: add('چه آمد و چه شد:', *E)
    def cal():
        E = sorted((v for v in list(G['CAL'].values()) if 0 < v['t'] - now < DAY and v['c'] == 'USD' and v['i'] in ('High', 'Medium')), key=lambda v: v['t'])[:5]
        if E: add('خبرهای آمریکا (وقت دبی):', *['%s %s%s' % (pd.to_datetime(v['t'] + 14400, unit='s').strftime('%H:%M'), '❗' if v['i'] == 'High' else '', G['news'].calfa(v['x']) or v['x']) for v in E])
        elif last is None: add('تا ۲۴ ساعت آینده خبر مهم آمریکا نیست.')
    def hl():
        N = sorted((v for v in list(G['NEWS'].values()) if v['k'] and v.get('fa') and v['t'] > (now - 6 * 3600 if last is None else max(last, now - DAY))), key=lambda v: -v['t'])[:4]
        if N: add('تیترها:', *['• ' + v['fa'] for v in N])
    def acc():
        if u is None: return
        A = G['trade'].view(u.k); op = sum(z['pl'] for z in A['pos']); add('حساب تمرینی: %.2f دلار (%+.2f از شروع)، %d معاملهٔ باز%s' % (A['eq'], A['eq'] - A['start'], len(A['pos']), ' %+.2f' % op if A['pos'] else ''))
    F = {'px': px, 'near': near, 'rsi': rsi, 'tr': tr, 'vol': vol, 'chgs': chgs, 'gram': gram, 'res': res, 'mkt': lambda: rates('mkt'), 'fx': lambda: rates('fx'), 'oil': lambda: rates('oil'), 'cal': cal, 'hl': hl, 'acc': acc}
    for i in it:
        try: pv(i[3:]) if i[:3] == 'pv:' else F[i]()
        except Exception as e: print('DIGEST', i, type(e).__name__, str(e)[:80], flush=True)      # one missing part does not stop the rest
    if not L: return ''
    d = pd.to_datetime(now + 14400, unit='s'); return ('🟡 طلا %.2f%s\n%s، %s دبی' % (pn, '' if p else ' (آخرین قیمت)', G['chat'].fd(now + 14400), d.strftime('%H:%M')) + '\n'.join(['', *L]))[:3900]
def auto(u):
    now = time.time(); d = time.gmtime(now + 14400)
    for x in [x for x in u.a if x['k'] == 'digest']:
        if x.get('at'):               # fixed hours in Dubai, Monday to Friday
            c = int(now) // 3600 * 3600
            if d.tm_hour in x['at'] and d.tm_wday < 5 and c > x['last'] and now - c < 1800: q, x['last'] = x['last'], c; u.fire(text(x, u, q, c) or 'طلا: چیز تازه‌ای برای فرستادن نبود.')
            continue
        c = int(live.span(int(now), x['per'])[0])
        if c > x['last'] and now - c > (60 if x['per'] in live.SEC else 1500) and live.price():      # wait until the new candle really exists
            q, x['last'] = x['last'], c; m = text(x, u, q, c)
            if m: u.fire(m)
            else: live.store()
# ---------- a test of what the person has set up, made from the prices and news of this moment ----------
def sample(x, u):
    k = x['k']; now = time.time(); p = live.price(); pn = p[1] if p else live.MEM.get('p') or float(G['bars']('xauusd', 300)[1][-1, 3]); q = 'قیمت الان: %.2f' % pn
    if k == 'digest': return text(x, u)
    if k == 'report': return G['news'].report()
    if k == 'pvsend': return G['pivots'].message({'s': 'xauusd', 'per': x['per'], 'kind': x['kind']})
    if k == 'ev':
        E = {}
        for z, v in list(G['CAL'].items()):
            if (v['i'] == 'High' or (v['i'] == 'Medium' and x['imp'] == 'M')) and (x['all'] or v['c'] == 'USD'): E.setdefault(v['t'], []).append((z, v))
        past, nx = [t for t in E if t < now - 300], [t for t in E if t > now]; o = []
        if past and any(m == 'a' or m.isdigit() for m in x['at']): t = max(past); e = min(now, t + 3600); o.append('آخرین خبر این نوع، %s:\n' % pd.to_datetime(t + 14400, unit='s').strftime('%m-%d %H:%M') + G['econ'].text(t, E[t], 60, e).replace('%d دقیقه بعد' % round((e - t) / 60), 'تا ۱ ساعت بعد'))
        if nx: t = min(nx); o.append('خبر بعدی، %s دبی:\n' % pd.to_datetime(t + 14400, unit='s').strftime('%m-%d %H:%M') + '\n'.join(G['econ'].line(z, v, False) for z, v in E[t]))
        return '\n\n'.join(o) or 'در تقویم این هفته خبری از این نوع نیست؛ با خبر بعدی پیام می‌آید.'
    if k == 'brk':
        N = [v for v in list(G['NEWS'].values()) if x.get('sc') == 'all' or (v['k'] if x.get('sc') == 'gold' else v['s'] == 'Fed' or G['news'].HOT.search(v['x']))]; N = sorted(N, key=lambda v: -v['t'])[:5]
        return 'آخرین تیترها:\n' + '\n'.join('• ' + G['news'].name(v) for v in N) if N else 'هنوز تیتری از این نوع نیامده.'
    if k == 'pivot':
        L = [z for z in live.level(x['kind'], x['per'])[1] if not x.get('lv') or z[0] in x['lv']]; n, v = min(L, key=lambda z: abs(z[1] - pn)); return '%s\nمثال: طلا به %s (%.2f) رسید. الان %.1f دلار فاصله دارد. %s' % (live.label(x), n, v, abs(v - pn), q)
    if k == 'rsi': c = live.closes(x.get('tf', '1h'))[1]; return '%s\nRSI الان %.0f است. %s' % (live.label(x), live.rsi(c[-400:])[-1], q)
    if k == 'vola': c = G['market'].volat('xauusd')['cur']; return '%s\nآخرین ساعت: %.1f دلار%s. %s' % (live.label(x), c[2], '، %.1f برابر معمول' % (c[1] / c[3]) if c[3] else '', q)
    if k in ('above', 'below'): return '%s\nالان %.1f دلار فاصله دارد. %s' % (live.label(x), abs(x['v'] - pn), q)
    return '%s\n%s' % (live.label(x), q)
def test(u, X):                     # returns how many messages really went out
    X = [x for x in X if x['k'] not in ('off', 'quiet')]
    if not X: raise ValueError('هشدار روشنی برای امتحان نیست')
    M, short = [], []; live.TICK.clear()
    for x in X:
        try: m = sample(x, u)
        except Exception as e: print('TEST', x['k'], type(e).__name__, str(e)[:80], flush=True); m = '%s\nنمونه ساخته نشد؛ کمی بعد دوباره امتحان کن.' % live.label(x)
        (M if x['k'] in ('digest', 'report', 'pvsend', 'ev', 'brk') else short).append(m or live.label(x))
    if short: M.append('\n\n'.join(short))
    n = sum(bool(u.send(('🧪 آزمایشی %d از %d\n\n%s' % (i + 1, len(M), m))[:4000])) for i, m in enumerate(M))
    if not n: raise ValueError('به تلگرام نرفت. وصل بودن تلگرام را ببین')
    return n
