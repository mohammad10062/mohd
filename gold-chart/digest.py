# A message the person puts together: chosen contents, sent after every new candle of a chosen size
import time
import numpy as np, pandas as pd
import live
G = {}; DAY = 86400; EVERY = ('15m', '30m', '1h', '4h', 'D', 'W')
IT = {'px': 'قیمت و کندل تازه', **{'pv:' + p: 'پیوت ' + live.PN[p] for p in ('15m', '30m', '1h', '4h', 'D', 'W', 'M', 'Y')}, 'near': 'نزدیک‌ترین سطح‌ها', 'rsi': 'RSI', 'tr': 'روند', 'vol': 'نوسان', 'mkt': 'دلار، نقره و بورس', 'cal': 'خبرهای پیش رو', 'hl': 'تیترهای تازه', 'acc': 'حساب تمرینی'}
TFN = {'15m': '۱۵ دقیقه', '1h': '۱ ساعت', '4h': '۴ ساعت', 'D': 'روزانه'}
def check(j):
    it = [i for i in IT if i in (j.get('it') or [])]
    if not it: raise ValueError('دست‌کم یک چیز انتخاب کن')
    if j.get('per') not in EVERY or j.get('kind', 'classic') not in ('classic', 'wood', 'cam', 'fib'): raise ValueError('bad input')
    return {'per': j['per'], 'kind': j.get('kind', 'classic'), 'it': it, 'chg': int(bool(j.get('chg', 1)))}
def label(x):
    pv = [live.PN[i[3:]] for i in x['it'] if i[:3] == 'pv:']; L = [IT[i] for i in x['it'] if i[:3] != 'pv:']; return 'با هر کندل %s: %s' % (live.PN[x['per']], '، '.join((['پیوت ' + ' و '.join(pv) + ' (' + live.KN[x['kind']].split(' ')[0] + ')'] if pv else []) + L))
def text(x, u=None, last=None, c=None):      # last: start of the candle at the message before; None shows everything
    it, kind, per = x['it'], x['kind'], x['per']; now = time.time(); p = live.price(); L = []; M = G['market']; sg = lambda v: '%+.2f%%' % v
    pn = p[1] if p else live.MEM.get('p') or float(G['bars']('xauusd', 300)[1][-1, 3]); add = lambda *q: L.extend(['', *q])
    def px():
        s, e, a = live.series(per); w = e <= (c or now) + 60; s, a = s[w], a[w]; o, h, l, z = a[-1]; add('کندل %s: باز %.2f، بسته %.2f (%s)' % (live.PN[per], o, z, sg(100 * (z / o - 1))), 'بالا %.2f، پایین %.2f' % (h, l))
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
    def mkt():
        q = [(n, s) for n, s in (('شاخص دلار', 'dollaridxusd'), ('نقره', 'xagusd'), ('یورو', 'eurusd'), ('S&P 500', 'usa500idxusd')) if s in M.SNAP]; R = []
        for n, s in q:
            pr, t, w = M.perf(s)
            if w.get('1D') is not None: R.append('%s %s%s' % (n, sg(w['1D']), '' if now - t < 7200 else ' (قدیمی)'))
        if R: add('۲۴ ساعت: ' + '، '.join(R))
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
    F = {'px': px, 'near': near, 'rsi': rsi, 'tr': tr, 'vol': vol, 'mkt': mkt, 'cal': cal, 'hl': hl, 'acc': acc}
    for i in it:
        try: pv(i[3:]) if i[:3] == 'pv:' else F[i]()
        except Exception as e: print('DIGEST', i, type(e).__name__, str(e)[:80], flush=True)      # one missing part does not stop the rest
    if not L: return ''
    d = pd.to_datetime(now + 14400, unit='s'); return ('🟡 طلا %.2f%s\n%s، %s دبی' % (pn, '' if p else ' (آخرین قیمت)', G['chat'].fd(now + 14400), d.strftime('%H:%M')) + '\n'.join(['', *L]))[:3900]
def auto(u):
    now = time.time()
    for x in [x for x in u.a if x['k'] == 'digest']:
        c = int(live.span(int(now), x['per'])[0])
        if c > x['last'] and now - c > (60 if x['per'] in live.SEC else 1500) and live.price():      # wait until the new candle really exists
            q, x['last'] = x['last'], c; m = text(x, u, q, c)
            if m: u.fire(m)
            else: live.store()
