# Live gold price, intraday bars, pivot levels and alerts
import csv, glob, json, os, re, secrets, shutil, subprocess, tempfile, threading, time, urllib.error, urllib.parse, urllib.request
import numpy as np, pandas as pd
G = {}; DAY = 86400; SPOT = []; EXTRA, VER, LERR = {}, {}, {}; LOG, ALERTS = [], []; LK = threading.Lock()
LIVE = ['xauusd', 'eurusd', 'usdjpy', 'xagusd']; URL = 'https://xaus.com/api/v1/spot'
NM = ['S3', 'S2', 'S1', 'P', 'R1', 'R2', 'R3']
def iso(s): return pd.Timestamp(s).timestamp()
def poll():
    j = json.loads(G['get'](URL)); p = float(j['spot_usd_oz']); t = iso(j['price_as_of'])
    if not 100 < p < 100000: raise ValueError('price')
    last = SPOT[-1] if SPOT else None
    if last and abs(p / last[1] - 1) > .05 and time.time() - last[0] < 600: raise ValueError('jump')
    if time.time() - t < 300 and (not last or t > last[0]): SPOT.append((t, p)); del SPOT[:-20000]; return True
def intraday(s):                    # minutes after the last stored day, from the same source as the stored data
    t = G['market'].SNAP[s]['m'][0]; day = time.strftime('%Y-%m-%d', time.gmtime(t[-1] + 300)); work = tempfile.mkdtemp(dir=G['CACHE'])
    try:
        subprocess.run(['dukascopy-node', '-i', s, '-from', day, '-t', 'm1', '-p', 'bid', '-f', 'csv', '-v', '-bs', '5', '-bp', '1000', '-dir', work], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=240, check=True)
        f = glob.glob(work + '/*.csv'); R = list(csv.DictReader(open(f[0]))) if f else []
    finally: shutil.rmtree(work, ignore_errors=True)
    if not R: return
    tt = np.array([int(float(r['timestamp']) // 1000) if re.fullmatch(r'[\d.]+', r['timestamp']) else int(iso(r['timestamp'])) for r in R]); a = np.array([[float(r[k]) for k in ('open', 'high', 'low', 'close')] for r in R]); w = (tt >= t[-1] + 300) & (a > 0).all(1) & (tt < time.time() - 60)
    if w.any(): EXTRA[s] = (tt[w], a[w]); VER[s] = VER.get(s, 0) + 1
def tip(t, a, tf):                  # put the live price on the end of the bars
    n = EXTRA['xauusd'][0][-1] + 60 if 'xauusd' in EXTRA else 0; n = max(n, t[-1] if len(t) else 0); S = [x for x in list(SPOT) if x[0] >= n]
    if not S: return t, a
    x = np.array(S); g, b = G['group'](x[:, 0].astype('int64'), np.repeat(x[:, 1:], 4, 1), tf)
    if len(t) and g[0] == t[-1]: a = a.copy(); a[-1, 1] = max(a[-1, 1], b[0, 1]); a[-1, 2] = min(a[-1, 2], b[0, 2]); a[-1, 3] = b[0, 3]; g, b = g[1:], b[1:]
    return np.concatenate([t, g]), np.concatenate([a, b])
def price(): return SPOT[-1] if SPOT and time.time() - SPOT[-1][0] < 600 else None
KINDS = ('classic', 'fib', 'cam', 'wood'); SEC = {'15m': 900, '30m': 1800, '1h': 3600, '4h': 14400}; PERS = (*SEC, 'D', 'W', 'M', 'Y')
KN = {'classic': 'فلور (کلاسیک)', 'fib': 'فیبوناچی', 'cam': 'کاماریلا', 'wood': 'وودی', 'demark': 'دیمارک'}; PN = {'15m': '۱۵ دقیقه', '30m': '۳۰ دقیقه', '1h': '۱ ساعته', '4h': '۴ ساعته', 'D': 'روزانه', 'W': 'هفتگی', 'M': 'ماهانه', 'Y': 'سالانه'}
def levels(h, l, c, kind='classic'):  # S3 S2 S1 P R1 R2 R3, from the finished period before
    p = (h + l + 2 * c) / 4 if kind == 'wood' else (h + l + c) / 3; r = h - l
    if kind == 'fib': return np.array([p - r, p - .618 * r, p - .382 * r, p, p + .382 * r, p + .618 * r, p + r])
    if kind == 'cam': return np.array([c - r * 1.1 / 4, c - r * 1.1 / 6, c - r * 1.1 / 12, p, c + r * 1.1 / 12, c + r * 1.1 / 6, c + r * 1.1 / 4])
    return np.array([l - 2 * (h - p), p - r, 2 * p - h, p, 2 * p - l, p + r, h + 2 * (p - l)])
def span(t, per, wk=True):                   # start and end of the period that holds each moment; a day starts at 22:00 UTC
    t = np.asarray(t, 'int64')
    if per in SEC: s = t // SEC[per] * SEC[per]; return s, s + SEC[per]
    d = (t + 7200) // DAY; wd = (d + 3) % 7; d = np.where((wd >= 5) & wk, d + 7 - wd, d)          # the weekend belongs to Monday
    if per == 'D': return d * DAY - 7200, (d + 1) * DAY - 7200
    if per == 'W': w = (d + 3) // 7 * 7 - 3; return w * DAY - 7200, (w + 7) * DAY - 7200
    m = d.astype('datetime64[D]').astype('datetime64[%s]' % per); f = lambda x: x.astype('datetime64[D]').astype('int64') * DAY - 7200; return f(m), f(m + 1)
def cut(t, a, per, wk=True):                 # bars of one period size
    s, e = span(t, per, wk); i = np.flatnonzero(np.r_[True, s[1:] != s[:-1]]); j = np.r_[i[1:], len(t)]
    return s[i], e[i], np.column_stack([a[i, 0], np.maximum.reduceat(a[:, 1], i), np.minimum.reduceat(a[:, 2], i), a[j - 1, 3]]), i, j
def series(per, to=4e9):
    if per in SEC: t, a = tip(*G['bars']('xauusd', 300), 300); k = int(np.searchsorted(t, to)); w = slice(max(0, k - 400 * SEC[per] // 300 - 600), k + 1); t, a = t[w], a[w]
    else: t, a = tip(*G['bars']('xauusd', 3600), 3600); t, a = (t, a) if per != 'D' else (t[-60000:], a[-60000:]) if to > t[-1] else (t, a)
    return cut(t, a, per)[:3]
def today(kind='classic', per='D', now=None):  # levels of the period that is open now
    s, e, a = series(per, now + 2 * DAY if now else 4e9); c, ce = (int(v) for v in span(int(now or time.time()), per)); i = int(np.searchsorted(s, c)) - 1
    if i < 0: raise ValueError('برای این تاریخ دیتا ندارم')
    return c, ce, levels(*a[i, 1:4], kind), int(s[i])
def pivots(kind, per, to, n=400):
    s, e, a = series(per, to); k = int(np.searchsorted(s, to)); out = [[int(s[j]), int(e[j])] + [round(float(v), 2) for v in levels(*a[j - 1, 1:4], kind)] for j in range(max(1, k - n), min(len(s), k + 1))]
    c, ce, L, src = today(kind, per); L = [round(float(v), 2) for v in L]
    if to > time.time() and (not out or c > out[-1][0]): out.append([c, ce] + L)
    return {'d': out, 'now': {'day': c, 'end': ce, 'src': src, 'L': L}}
def allpiv(kind, at=0):                   # every period side by side, and the levels closest to the price
    o = {}
    at = at if 0 < at < time.time() - DAY else 0; B, A = tip(*G['bars']('xauusd', 300), 300); stop = at + DAY / 2 if at else 4e9
    for per in PERS:
        c, e, L, _ = today(kind, per, at or None); i, j = np.searchsorted(B, [c, e]); z = A[i:j]; o[per] = {'day': c, 'end': e, 'L': [round(float(v), 2) for v in L], 'hit': [bool(len(z) and z[:, 2].min() <= v <= z[:, 1].max()) for v in L]}      # levels the price has touched in that period
    p = None if at else price(); q = p[1] if p else float(A[max(0, int(np.searchsorted(B, stop)) - 1), 3]); Z = sorted((v, per, n) for per in ('D', 'W', 'M', 'Y') for n, v in zip(NM, o[per]['L']))
    return {'p': round(q, 2), 'live': bool(p), 'at': at, 'per': o, 'up': [z for z in Z if z[0] > q][:5], 'dn': [z for z in Z if z[0] <= q][:-6:-1]}
BAN, BOT, CODE = set(), [''], ['']
SUBS = {}                           # people who started the bot; they get alerts only after the owner says yes
def bot(m, **a):
    with urllib.request.urlopen(urllib.request.Request('https://api.telegram.org/bot%s/%s' % (os.environ['TG_TOKEN'], m), urllib.parse.urlencode(a).encode()), timeout=45) as f: return json.loads(f.read()).get('result')
def tg(text, everyone=False):
    chat = os.environ.get('TG_CHAT')
    if not os.environ.get('TG_TOKEN') or not chat: return False
    if everyone:
        for k, v in list(SUBS.items()):
            if v['ok']:
                try: bot('sendMessage', chat_id=k, text=text)
                except urllib.error.HTTPError as e:
                    if e.code == 403: SUBS.pop(k, None)      # they blocked the bot
                except Exception: pass
    try: bot('sendMessage', chat_id=chat, text=text); LERR.pop('telegram', None); return True
    except Exception as e: LERR['telegram'] = type(e).__name__; return False
def who(c): return re.sub(r'[\x00-\x1f\u202a-\u202e\u2066-\u2069]', '', ' '.join(str(c.get(z) or '') for z in ('first_name', 'last_name'))).strip()[:40] + (' @' + c['username'] if c.get('username') else '')
def joinlink(): return 'https://t.me/%s?start=%s' % (BOT[0], CODE[0]) if BOT[0] and CODE[0] else ''
def people():
    off = 0
    if not CODE[0]: CODE[0] = secrets.token_hex(6); store()
    while True:
        if not os.environ.get('TG_TOKEN') or not os.environ.get('TG_CHAT'): return
        try:
            if not BOT[0]: BOT[0] = (bot('getMe') or {}).get('username', '')
            for u in bot('getUpdates', offset=off, timeout=25) or []:
                off = u['update_id'] + 1; m = u.get('message') or {}; c = m.get('chat') or {}; k = str(c.get('id', '')); x = str(m.get('text', '')).strip().lower()
                if c.get('type') != 'private' or not k or k == os.environ['TG_CHAT']: continue
                if x.startswith('/stop'):
                    if SUBS.pop(k, None): store(); bot('sendMessage', chat_id=k, text='قطع شد. دیگر پیامی نمی‌آید.')
                elif x == '/start ' + CODE[0] and k not in BAN and len(SUBS) < 50 and not SUBS.get(k, {}).get('ok'):      # came from the button on the public page
                    n = who(c); SUBS[k] = {'n': n or k, 'ok': True}; store(); bot('sendMessage', chat_id=k, text='وصل شد. از این به بعد هشدارهای طلا برایت می‌آید. این‌ها خبر و سطح قیمت است، نه پیشنهاد خرید و فروش. برای قطع کردن /stop را بزن.'); tg('%s به هشدارهای طلا وصل شد. اگر نمی‌خواهی، در صفحهٔ «هشدار» قطعش کن.' % SUBS[k]['n'])
                elif k not in SUBS and len(SUBS) < 50:
                    n = who(c); SUBS[k] = {'n': n or k, 'ok': False}; store()
                    bot('sendMessage', chat_id=k, text='درخواستت ثبت شد. اگر صاحب ربات تأیید کند، هشدارهای طلا برایت می‌آید. برای انصراف /stop را بزن.'); tg('%s می‌خواهد هشدارهای طلا را بگیرد. برای تأیید، صفحهٔ «هشدار» برنامه را باز کن.' % SUBS[k]['n'])
        except Exception as e: LERR['bot'] = type(e).__name__; time.sleep(30)
        else: LERR.pop('bot', None); time.sleep(1)
def person(j):
    k = str(j.get('id'))
    if k not in SUBS: raise ValueError('این شخص دیگر در فهرست نیست')
    if j.get('ok'):
        SUBS[k]['ok'] = True; BAN.discard(k)
        try: bot('sendMessage', chat_id=k, text='تأیید شدی. از این به بعد هشدارهای طلا برایت می‌آید. برای قطع کردن /stop را بزن.')
        except Exception: pass
    else: SUBS.pop(k); BAN.add(k)          # the public button no longer lets them in by itself
    store()
def fire(text): LOG.insert(0, {'t': int(time.time()), 'x': text, 'tg': tg(text, True)}); del LOG[60:]; store()
def store(): G['save']('alerts', {'a': ALERTS, 'log': LOG, 'subs': SUBS, 'ban': sorted(BAN), 'code': CODE[0]})
def rsi(c, n=14):
    d = pd.Series(c).diff(); f = lambda s: s.ewm(alpha=1 / n, adjust=False, min_periods=n).mean(); u, v = f(d.clip(lower=0)), f(-d.clip(upper=0)); return (100 * u / (u + v)).to_numpy()
MEM = {}
def check():
    now = time.time(); p = price(); K = {x['k'] for x in ALERTS}
    if p and 'p' in MEM:
        a, b = MEM['p'], p[1]; lo, hi = min(a, b), max(a, b)
        for x in list(ALERTS):
            if (x['k'] == 'above' and b >= x['v']) or (x['k'] == 'below' and b <= x['v']): ALERTS.remove(x); fire('طلا %s %.2f رفت%s. قیمت الان: %.2f' % ('بالای' if x['k'] == 'above' else 'زیر', x['v'], ' (' + x['n'] + ')' if x.get('n') else '', b))
        for x in [x for x in ALERTS if x['k'] == 'pivot' and a != b]:
            kind, per = x.get('kind', 'classic'), x.get('per', 'D'); d, L = G['pivots'].gold(kind, per); m = MEM.setdefault('hit%s%s' % (kind, per), [0, set()])
            if m[0] != d: m[0] = d; m[1] = set()
            q = [(n, v) for n, v in L if lo < v <= hi and n not in m[1]]; m[1] |= {n for n, _ in q}
            if q: fire('طلا به %s پیوت %s %s رسید، %s. قیمت الان: %.2f' % (' و '.join('%s (%.2f)' % z for z in q), KN[kind], PN[per], 'از پایین' if b > a else 'از بالا', b))      # one message even when several levels are crossed at once
    if p: MEM['p'] = p[1]
    h = int(now // 3600)
    if 'rsi' in K and p and MEM.get('h') != h:
        t, a = tip(*G['bars']('xauusd', 3600), 3600); w = t + 3600 <= now; r = rsi(a[w][-400:, 3])
        if len(r) > 2 and MEM.get('h') is not None:
            if r[-1] < 30 <= r[-2]: fire('RSI یک‌ساعتهٔ طلا رفت زیر ۳۰ (%.0f). قیمت: %.2f' % (r[-1], a[w][-1, 3]))
            if r[-1] > 70 >= r[-2]: fire('RSI یک‌ساعتهٔ طلا رفت بالای ۷۰ (%.0f). قیمت: %.2f' % (r[-1], a[w][-1, 3]))
        MEM['h'] = h
    G['news'].alerts(K, fire)
    if 'pvsend' in K: G['pivots'].auto()
    if 'news' in K:
        S = MEM.setdefault('news', set())
        for k, v in list(G['CAL'].items()):
            if v['i'] == 'High' and v['c'] == 'USD' and 0 < v['t'] - now <= 900 and k not in S: S.add(k); fire('%d دقیقه تا خبر مهم آمریکا: %s%s' % (round((v['t'] - now) / 60), G['news'].calfa(v['x']) or v['x'], '، پیش‌بینی ' + v['f'] if v['f'] else ''))
def edit(j):
    with LK:
        k = j.get('k')
        if j.get('del') is not None: ALERTS[:] = [x for x in ALERTS if x['id'] != j['del']]
        elif k == 'test': return tg('سلام! هشدارهای طلا وصل است.')
        elif k == 'person': person(j); return True
        elif k == 'say':
            if not tg(str(j.get('x', ''))[:3500] or '-'): raise ValueError('تلگرام وصل نیست')
            return True
        elif k == 'sendpv': G['pivots'].send(j); return True
        elif k in ('above', 'below', 'pivot', 'pvsend', 'rsi', 'news', 'brk', 'report') and len(ALERTS) < 50:
            x = {'id': int(time.time() * 1000), 'k': k}
            if k in ('above', 'below'):
                x['v'] = float(j['v']); x['n'] = re.sub(r'[^\w\s()‌]', '', str(j.get('n', '')))[:50]; p = price() or (0, MEM.get('p') or G['bars']('xauusd', 300)[1][-1, 3])
                if not p[1] * .3 < x['v'] < p[1] * 3: raise ValueError('قیمت درست نیست')
                if (k == 'above') == (x['v'] <= p[1]): raise ValueError('قیمت همین الان از این عدد رد شده است')
            elif k in ('pivot', 'pvsend'):
                if j.get('kind') not in (G['pivots'].METH + ['all'] * (k == 'pvsend')) or j.get('per') not in PERS: raise ValueError('bad input')
                x.update(kind=j['kind'], per=j['per'], **({'last': int(span(int(time.time()), j['per'])[0])} if k == 'pvsend' else {}))
                if any(a['k'] == k and (a.get('kind', 'classic'), a.get('per', 'D')) == (x['kind'], x['per']) for a in ALERTS): return True
            elif any(a['k'] == k for a in ALERTS): return True
            ALERTS.append(x)
        else: raise ValueError('bad input')
        store(); return True
def pubstate(): p = price(); return {'p': p and [int(p[0]), p[1]], 'last': SPOT[-1] if SPOT else None, 'join': joinlink()}
def state(): p = price(); return {'join': joinlink(), 'p': p and [int(p[0]), p[1]], 'last': SPOT[-1] if SPOT else None, 'a': ALERTS, 'log': LOG[:30], 'subs': [[k, v['n'], v['ok']] for k, v in SUBS.items()], 'tg': bool(os.environ.get('TG_TOKEN') and os.environ.get('TG_CHAT')), 'err': LERR, 'extra': {s: int(v[0][-1]) for s, v in EXTRA.items()}}
def load():
    try: j = json.load(open(G['STATE'] + '/alerts.json')); ALERTS.extend(j['a']); LOG.extend(j['log']); SUBS.update(j.get('subs', {})); BAN.update(j.get('ban', [])); CODE[0] = j.get('code', '')
    except Exception: pass
def loop():
    while True:
        try: poll(); LERR.pop('spot', None)
        except Exception as e: LERR['spot'] = '%s: %s' % (type(e).__name__, str(e)[:80])
        try: check(); LERR.pop('check', None)
        except Exception as e: LERR['check'] = '%s: %s' % (type(e).__name__, str(e)[:80])
        time.sleep(20)
def loop2():
    while True:
        t0 = time.time(); idle = t0 - G['market'].WANT[0] >= 1800
        for s in LIVE + [x for x in G['SYMS'] if x not in LIVE]:
            M = G['market']
            if s in G['READY'] and (s in LIVE or time.time() - M.WANT[0] < 1800):      # the other symbols only while the market page is in use
                try: intraday(s); LERR.pop('intraday', None)
                except Exception as e: LERR['intraday'] = '%s: %s' % (type(e).__name__, str(e)[:80])
        while time.time() - t0 < (600 if len(G['READY']) >= 4 else 20) and not (idle and G['market'].WANT[0] > t0): time.sleep(5)      # start at once when the page is opened
