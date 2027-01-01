# Economic releases: what came out, compared with the forecast, and what gold did. Actual numbers come from the US Bureau of Labor Statistics
import json, re, threading, time, urllib.request
import numpy as np, pandas as pd
import live
G = {}; DAY = 86400; RES = {}; SNAPS = {}; ERR = {}; Q = []          # RES: event key -> printed number; SNAPS: newest month seen before a release; Q: times of our requests
SID = {'cpi': 'CUSR0000SA0', 'cpin': 'CUUR0000SA0', 'core': 'CUSR0000SA0L1E', 'coren': 'CUUR0000SA0L1E', 'nfp': 'CES0000000001', 'un': 'LNS14000000', 'ahe': 'CES0500000003', 'ppi': 'WPSFD4', 'cppi': 'WPSFD49104', 'jolts': 'JTS000000000000000JOL'}
EVT = [(r'Non-Farm Employment Change', 'nfp', 'd'), (r'Unemployment Rate', 'un', 'v'), (r'Average Hourly Earnings m/m', 'ahe', 'm'), (r'CPI m/m', 'cpi', 'm'), (r'CPI y/y', 'cpin', 'y'), (r'Core CPI m/m', 'core', 'm'), (r'Core CPI y/y', 'coren', 'y'), (r'PPI m/m', 'ppi', 'm'), (r'Core PPI m/m', 'cppi', 'm'), (r'JOLTS Job Openings', 'jolts', 'j')]
def kind(v): return next(((k, h) for p, k, h in EVT if v['c'] == 'USD' and re.fullmatch(p, v['x'], re.I)), None)
def value(D, how):                  # D: {(year, month): number}
    k = max(D); y, m = k; b = (y, m - 1) if m > 1 else (y - 1, 12)
    if how == 'v': return '%.1f%%' % D[k]
    if how == 'j': return '%.2fM' % (D[k] / 1000)
    if how == 'd': return '%.0fK' % (D[k] - D[b])
    return '%.1f%%' % (100 * (D[k] / D[b if how == 'm' else (y - 1, m)] - 1) + 0.)
def fetch():
    Q[:] = [t for t in Q if t > time.time() - DAY]
    if len(Q) >= 22: raise ValueError('limit')        # the free service allows 25 a day
    Q.append(time.time()); y = time.gmtime().tm_year
    b = json.dumps({'seriesid': list(SID.values()), 'startyear': str(y - 2), 'endyear': str(y)}).encode()
    with urllib.request.urlopen(urllib.request.Request('https://api.bls.gov/publicAPI/v1/timeseries/data/', b, {'Content-Type': 'application/json', 'User-Agent': 'Mozilla/5.0'}), timeout=40) as f: j = json.loads(f.read())
    if j.get('status') != 'REQUEST_SUCCEEDED': raise ValueError(str(j.get('message'))[:80])
    o = {}
    for s in j['Results']['series']:
        D = {(int(d['year']), int(d['period'][1:])): float(d['value']) for d in s['data'] if re.fullmatch(r'M(0[1-9]|1[0-2])', d['period']) and re.fullmatch(r'-?[\d.]+', d['value'])}
        if D: o[next(k for k, v in SID.items() if v == s['seriesID'])] = D
    return o
def save(): G['save']('econ', {'res': {k: v for k, v in RES.items() if v['t'] > time.time() - 40 * DAY}, 'snap': {k: list(v) for k, v in SNAPS.items()}})
STEPS = (40, 120, 240, 420, 720, 1500, 3000); DONE = {}
def tick(now):                      # look once before a release to learn the newest month, then a few times after it
    E = [(z, v, *kind(v)) for z, v in list(G['CAL'].items()) if -3600 < v['t'] - now < 1800 and kind(v)]; E = [e for e in E if e[0] not in RES]
    if not E: return
    t = min(e[1]['t'] for e in E); n = sum(now - t >= s for s in STEPS)
    if DONE.get(t, -1) >= n: return
    DONE[t] = n
    if n == 0 and all(e[2] in SNAPS for e in E) and SNAPS.get('at', 0) and now - SNAPS['at'][0] < 7200: return
    D = fetch(); ERR.pop('bls', None)
    if now < t: SNAPS.update({k: max(v) for k, v in D.items()}); SNAPS['at'] = (now, 0); save(); return
    new, got = 0, {}
    for z, v, k, how in E:
        if k not in D: continue
        last = max(D[k]); d = pd.to_datetime(v['t'], unit='s'); old = SNAPS.get(k); fresh = tuple(last) > tuple(old) if old else (d.year - last[0]) * 12 + d.month - last[1] <= (2 if how == 'j' else 1)
        if fresh: RES[z] = {'v': value(D[k], how), 't': int(now)}; new = 1; got[k] = last
    for k, v in got.items(): SNAPS[k] = v      # the next release must bring a newer month than this
    if new: save()
def loop():
    try: j = json.load(open(G['STATE'] + '/econ.json')); RES.update(j['res']); SNAPS.update({k: tuple(v) for k, v in j['snap'].items()})
    except Exception: pass
    while True:
        try: tick(time.time())
        except Exception as e: ERR['bls'] = '%s: %s' % (type(e).__name__, str(e)[:80])
        time.sleep(15)
def numb(s): m = re.match(r'^\s*(-?[\d.]+)\s*([KMB%]?)', s or ''); return float(m[1]) * {'K': 1e3, 'M': 1e6, 'B': 1e9}.get(m[2], 1) if m else None
def react(t, now=None):             # gold from just before the release until now (or until an earlier moment)
    now = now or time.time(); S = [x for x in list(live.SPOT) if t - 300 <= x[0] <= now]; b = [x for x in S if x[0] <= t]; a = [x[1] for x in S if x[0] > t]
    if b and a: p0, p1, hi, lo = b[-1][1], a[-1], max(a), min(a)
    else:
        x, A = live.tip(*G['bars']('xauusd', 300), 300); i = int(np.searchsorted(x, t)) - 1; k = int(np.searchsorted(x, now))
        if i < 0 or t - x[i] > 1200 or k <= i + 1: return None
        p0, p1, hi, lo = A[i, 3], A[k - 1, 3], A[i + 1:k, 1].max(), A[i + 1:k, 2].min()
    return float(p0), float(p1), float(max(hi, p0)), float(min(lo, p0))
STOP = set('m/m y/y q/q flash prelim final core us u.s. index rate change report the of and'.split())
def heads(v):                       # headlines about this release, written after it
    w = {x for x in re.findall(r'[a-z]{3,}', v['x'].lower())} - STOP; al = {'nfp': r'payroll|nfp|jobs report', 'cpi': r'\bcpi\b|inflation', 'cpin': r'\bcpi\b|inflation', 'core': r'\bcpi\b|inflation', 'coren': r'\bcpi\b|inflation', 'ppi': r'\bppi\b|producer price', 'un': r'unemployment|jobless'}.get((kind(v) or ('',))[0]) or (r'\bfed\b|fomc|rate decision' if re.search('fomc|federal funds', v['x'], re.I) else r'jobless claims' if 'claims' in v['x'].lower() else None)
    f = lambda x: bool(re.search(al, x, re.I)) if al else len(w & set(re.findall(r'[a-z]{3,}', x.lower()))) >= min(2, len(w) or 9)
    return sorted((n for n in list(G['NEWS'].values()) if v['t'] <= n['t'] <= v['t'] + 5400 and f(n['x'])), key=lambda n: n['t'])[:2]
CN = {'USD': 'آمریکا', 'EUR': 'اروپا', 'GBP': 'انگلیس', 'JPY': 'ژاپن', 'CNY': 'چین', 'CHF': 'سوئیس', 'CAD': 'کانادا', 'AUD': 'استرالیا', 'NZD': 'نیوزیلند'}
def line(z, v, after=True):
    n = '%s%s (%s)' % ('❗' if v['i'] == 'High' else '', G['news'].calfa(v['x']) or v['x'], CN.get(v['c'], v['c'])); r = RES.get(z); q = (['پیش‌بینی ' + v['f']] if v['f'] else []) + (['قبلی ' + v['p']] if v.get('p') else [])
    if not after: return n + (': ' + '، '.join(q) if q else '')
    if r:
        a, b = numb(r['v']), numb(v['f']); q = ['آمد ' + r['v']] + q; return n + ': ' + '، '.join(q) + ('' if a is None or b is None else ' ← ' + ('بالاتر از پیش‌بینی' if a > b else 'پایین‌تر از پیش‌بینی' if a < b else 'برابر پیش‌بینی'))
    return n + (': ' + '، '.join(q) if q else '')
def gold(t, now=None):
    r = react(t, now)
    if not r: return 'قیمت طلای آن لحظه را ندارم.'
    a, b, h, l = r; return 'طلا از %.2f به %.2f (%+.1f دلار، %+.2f%%)؛ بالاترین %.2f، پایین‌ترین %.2f' % (a, b, b - a, 100 * (b / a - 1), h, l)
def text(t, E, m, now):             # E: releases of one moment
    if m != 'a' and m < 0: w = max(1, round((t - now) / 60)); return '\n'.join(['⏰ %s تا خبر:' % ('%d دقیقه' % w if w < 60 else '۱ ساعت'), *(line(z, v, False) for z, v in E)])
    L = ['📊 %s' % ('خبر همین الان منتشر شد:' if m == 0 else 'عدد خبر آمد:' if m == 'a' else 'چه آمد و چه شد، %d دقیقه بعد:' % round((now - t) / 60)), *(line(z, v) for z, v in E)]
    if m == 0: return '\n'.join(L)
    if any(z not in RES for z, _ in E):
        H = {n['l']: n for _, v in E for n in heads(v)}; L += ['• ' + G['news'].name(n) for n in list(H.values())[:3]]
        if not H: L.append('عدد منتشرشده را هنوز ندارم.')
    return '\n'.join(L + ['', gold(t)])
MINS = ('-60', '-30', '-15', '-5', '0', 'a', '5', '15', '30', '60')
def check(j):
    at = [m for m in MINS if m in (j.get('at') or [])]
    if not at: raise ValueError('یک زمان انتخاب کن')
    return {'imp': 'M' if j.get('imp') == 'M' else 'H', 'all': int(bool(j.get('all'))), 'at': at}
def label(x):
    f = {'0': 'لحظهٔ انتشار', 'a': 'به‌محض آمدن عدد'}; b = [m[1:] for m in x['at'] if m[0] == '-']; a = [m for m in x['at'] if m.isdigit() and m != '0']
    return 'خبرهای %s %s: %s' % ('خیلی مهم' if x['imp'] == 'H' else 'مهم و خیلی مهم', 'همهٔ کشورها' if x['all'] else 'آمریکا', '، '.join((['%s دقیقه قبل' % ' و '.join(b)] if b else []) + [f[m] for m in x['at'] if m in f] + (['%s دقیقه بعد' % ' و '.join(a)] if a else [])))
def alerts(u):
    now = time.time(); M = u.mem
    for x in [x for x in u.a if x['k'] == 'ev']:
        E = {}
        for z, v in list(G['CAL'].items()):
            if (v['i'] == 'High' or (v['i'] == 'Medium' and x['imp'] == 'M')) and (x['all'] or v['c'] == 'USD') and -4000 < v['t'] - now < 3700: E.setdefault(v['t'], []).append((z, v))
        for t, L in sorted(E.items()):
            for m in x['at']:
                k = ('ev', t, m, x['id'])
                if m == 'a':
                    q = [(z, v) for z, v in L if z in RES and RES[z]['t'] > now - 300 and M.get(('ev', z, m, x['id'])) is None]
                    for z, _ in q: M['ev', z, m, x['id']] = now
                    if q: u.fire(text(t, q, 'a', now))
                elif M.get(k) is None and 0 <= now - (t + int(m) * 60) < (240 if int(m) >= 0 else min(240, -int(m) * 60 - 1)): M[k] = now; u.fire(text(t, L, int(m), now))
def recent(hours=24):               # results of the last day, for the message people put together
    now = time.time(); E = {}
    for z, v in list(G['CAL'].items()):
        if v['c'] == 'USD' and v['i'] in ('High', 'Medium') and 0 < now - v['t'] < hours * 3600: E.setdefault(v['t'], []).append((z, v))
    o = []
    for t in sorted(E)[-4:]:
        o += [pd.to_datetime(t + 14400, unit='s').strftime('%H:%M ') + line(*E[t][0])] + [line(z, v) for z, v in E[t][1:4]]; r = react(t, min(now, t + 3600))
        if r: o.append('   طلا تا ۱ ساعت بعد: %+.1f دلار (%+.2f%%)' % (r[1] - r[0], 100 * (r[1] / r[0] - 1)))
    return o
