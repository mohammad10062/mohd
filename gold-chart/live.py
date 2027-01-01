# Live gold price, intraday bars, pivot levels and alerts
import csv, glob, hashlib, hmac, json, os, re, secrets, shutil, subprocess, tempfile, threading, time, urllib.error, urllib.parse, urllib.request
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
def tg(text):
    chat = os.environ.get('TG_CHAT')
    if not os.environ.get('TG_TOKEN') or not chat: return False
    try: bot('sendMessage', chat_id=chat, text=text); LERR.pop('telegram', None); return True
    except Exception as e: LERR['telegram'] = type(e).__name__; return False
class User:                         # one person with their own alerts, log and memory
    def __init__(self, a, log, send, own=True): self.a, self.log, self.send, self.own, self.mem = a, log, send, own, {}
    def fire(self, text): self.log.insert(0, {'t': int(time.time()), 'x': text, 'tg': bool(self.send(text))}); del self.log[60 if self.own else 15:]; store()
MEMS, TICK, LAST = {}, {}, {}
def tosub(k, text):
    try: bot('sendMessage', chat_id=k, text=text); return True
    except urllib.error.HTTPError as e:
        if e.code == 403: SUBS.pop(k, None)      # they blocked the bot
    except Exception: pass
    return False
def user(k):
    v = SUBS[k]; u = User(v.setdefault('a', []), v.setdefault('log', []), lambda x: tosub(k, x), False); u.mem = MEMS.setdefault(k, {}); return u
def digest(key): return hashlib.sha256(key.encode()).hexdigest()
def bykey(key):                     # a browser proves who it is with the secret it sent through Telegram
    if not re.fullmatch('[0-9a-f]{32}', key or ''): return None
    d = digest(key); return next((k for k, v in list(SUBS.items()) if v['ok'] and d in v.get('key', [])), None)
def hashpw(p, salt): return hashlib.scrypt(p.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()
FAIL = {}                           # wrong passwords in the last 15 minutes
def tries(n, top):
    q = FAIL.setdefault(n, []); q[:] = [t for t in q if t > time.time() - 900]
    if len(FAIL) > 2000: FAIL.clear()
    if len(q) >= top: raise ValueError('چند بار اشتباه شد. ۱۵ دقیقه صبر کن، یا با دکمهٔ تلگرام وارد شو')
PEND = {}                           # accounts chosen on the page that still wait for Start in Telegram
def newpw(j, k=None, mark=None):
    u, p = str(j.get('u', '')).strip().lower(), str(j.get('p', ''))
    if not re.fullmatch(r'[a-z0-9_.]{3,20}', u): raise ValueError('یوزر باید ۳ تا ۲۰ حرف باشد: فقط حرف انگلیسی، عدد، نقطه یا _')
    if not 8 <= len(p) <= 100: raise ValueError('پسورد باید دست‌کم ۸ حرف باشد')
    if u in p.lower() or len(set(p)) < 4: raise ValueError('این پسورد خیلی ساده است؛ یوزر داخلش نباشد و حرف‌هایش متفاوت باشد')
    for d in [d for d, v in list(PEND.items()) if v['t'] < time.time() - 3600]: PEND.pop(d, None)
    if any(v.get('u') == u for x, v in list(SUBS.items()) if x != k) or any(v['u'] == u for d, v in list(PEND.items()) if d != mark): raise ValueError('این یوزر را کس دیگری گرفته است؛ یکی دیگر بنویس')
    salt = secrets.token_hex(16); return {'u': u, 'salt': salt, 'pw': hashpw(p, salt)}
def register(j, key):               # step one: the name and password; step two is Start in Telegram
    if not re.fullmatch('[0-9a-f]{32}', key or ''): raise ValueError('مرورگرت اجازهٔ ذخیره نمی‌دهد؛ با Chrome یا Safari باز کن')
    if bykey(key): return mine(key, {**j, 'k': 'account'})
    tries('new', 60); d = digest(key); x = newpw(j, mark=d); FAIL['new'].append(time.time())
    if len(PEND) >= 200: raise ValueError('سرور الان شلوغ است؛ کمی بعد دوباره بزن')
    PEND[d] = {**x, 't': time.time()}; return mine(key)
def account(k, j, key):             # choose or change the user name and password of a connected person
    x = newpw(j, k); SUBS[k].update(x, key=[digest(key)])      # other browsers have to sign in again
    store(); tosub(k, 'یوزر و پسورد صفحهٔ طلا ثبت شد. یوزر: %s\nاگر کار تو نبود، در همین ربات /stop را بزن.' % x['u'])
def login(j, key):
    if j.get('new'): return register(j, key)
    u, p = str(j.get('u', '')).strip().lower()[:40], str(j.get('p', ''))[:100]; tries(u, 5); tries('*', 100)
    if not re.fullmatch('[0-9a-f]{32}', key or ''): raise ValueError('مرورگرت اجازهٔ ذخیره نمی‌دهد؛ با Chrome یا Safari باز کن')
    k, v = next(((k, v) for k, v in list(SUBS.items()) if v.get('u') == u and v.get('pw') and v['ok']), (None, {'salt': '00' * 16, 'pw': ''}))
    if not hmac.compare_digest(hashpw(p, v['salt']), v['pw']): FAIL[u].append(time.time()); FAIL['*'].append(time.time()); raise ValueError('یوزر یا پسورد درست نیست. اگر هنوز حساب نداری، «ساختن حساب تازه» را بزن')
    FAIL.pop(u, None); v['key'] = ([x for x in v.get('key', []) if x != digest(key)] + [digest(key)])[-5:]; store(); tosub(k, 'یک ورود تازه به صفحهٔ طلا با یوزر %s انجام شد. اگر تو نبودی، پسوردت را در صفحهٔ «هشدار» عوض کن.' % u); return mine(key)
def first(): return [{'id': 1, 'k': 'pivot', 'kind': 'classic', 'per': 'D'}, {'id': 2, 'k': 'news'}]      # what a new person starts with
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
                me = k == os.environ['TG_CHAT']
                if c.get('type') != 'private' or not k or (me and not x.startswith(('/start ' + CODE[0], '/stop'))): continue
                if x.startswith('/stop'):
                    if SUBS.pop(k, None): store(); bot('sendMessage', chat_id=k, text='قطع شد. دیگر پیامی نمی‌آید.')
                else:
                    z = re.fullmatch('/start ([0-9a-f]{12})(?:-([0-9a-f]{32}))?', x); good = bool(z and z[1] == CODE[0] and k not in BAN); v = SUBS.get(k)
                    if not v and len(SUBS) >= 50: bot('sendMessage', chat_id=k, text='ظرفیت پر است.'); continue
                    new = not v; was = v and v['ok']
                    if new: v = SUBS[k] = {'n': who(c) or k, 'ok': False, 'a': [] if me else first(), 'log': []}      # the owner already gets the alerts of the private page
                    if z and z[1] == CODE[0] and z[2]: v['key'] = (v.get('key', []) + [digest(z[2])])[-5:]      # up to five browsers
                    if good: v['ok'] = True
                    w = PEND.pop(digest(z[2]), None) if good and z[2] else None
                    if w: v.update(u=w['u'], salt=w['salt'], pw=w['pw'])
                    if good and not was: bot('sendMessage', chat_id=k, text='وصل شد.' + (' یوزرت: %s.' % v['u'] if v.get('u') else '') + ' به صفحهٔ طلا برگرد و هشدارهای خودت را انتخاب کن؛ فقط همان‌ها برایت می‌آید.' + ('' if me else ' فعلاً پیوت روزانه و ۱۵ دقیقه قبل از خبر مهم روشن است.') + ' این‌ها خبر و سطح قیمت است، نه پیشنهاد خرید و فروش. برای قطع کردن /stop را بزن.'); me or tg('%s به ربات وصل شد و هشدارهای خودش را می‌گیرد. اگر نمی‌خواهی، در صفحهٔ «هشدار» قطعش کن.' % v['n'])
                    elif good and z[2]: bot('sendMessage', chat_id=k, text='این مرورگر هم وصل شد. هشدارهایت همان‌هاست.' + (' یوزرت: %s' % v['u'] if v.get('u') else ''))
                    elif new: bot('sendMessage', chat_id=k, text='درخواستت ثبت شد. اگر صاحب ربات تأیید کند، هشدارهای طلا برایت می‌آید. برای انصراف /stop را بزن.'); tg('%s می‌خواهد به ربات وصل شود. برای تأیید، صفحهٔ «هشدار» برنامه را باز کن.' % v['n'])
                    store()
        except Exception as e: LERR['bot'] = type(e).__name__; time.sleep(30)
        else: LERR.pop('bot', None); time.sleep(1)
def person(j):
    k = str(j.get('id'))
    if k not in SUBS: raise ValueError('این شخص دیگر در فهرست نیست')
    if j.get('ok'):
        SUBS[k]['ok'] = True; BAN.discard(k)
        try: bot('sendMessage', chat_id=k, text='تأیید شدی. پیوت روزانه و ۱۵ دقیقه قبل از خبر مهم برایت می‌آید. برای انتخاب هشدارهای خودت، در صفحهٔ طلا «وصل کردن تلگرام من» را بزن. برای قطع کردن /stop.')
        except Exception: pass
    else: SUBS.pop(k); BAN.add(k)          # the public button no longer lets them in by itself
    store()
LS = threading.Lock()
def store():
    with LS: G['save']('alerts', {'a': list(ALERTS), 'log': list(LOG), 'subs': {k: dict(v) for k, v in list(SUBS.items())}, 'ban': sorted(BAN), 'code': CODE[0]})
OWNER = User(ALERTS, LOG, lambda x: tg(x))
def rsi(c, n=14):
    d = pd.Series(c).diff(); f = lambda s: s.ewm(alpha=1 / n, adjust=False, min_periods=n).mean(); u, v = f(d.clip(lower=0)), f(-d.clip(upper=0)); return (100 * u / (u + v)).to_numpy()
MEM = {}
def check():
    now = time.time(); p = price(); TICK.clear(); U = [OWNER] + [user(k) for k, v in list(SUBS.items()) if v['ok']]; ev = []; h = int(now // 3600)
    if p and MEM.get('h') != h:
        t, a = tip(*G['bars']('xauusd', 3600), 3600); w = t + 3600 <= now; r = rsi(a[w][-400:, 3])
        if len(r) > 2 and MEM.get('h') is not None:
            if r[-1] < 30 <= r[-2]: ev.append('RSI یک‌ساعتهٔ طلا رفت زیر ۳۰ (%.0f). قیمت: %.2f' % (r[-1], a[w][-1, 3]))
            if r[-1] > 70 >= r[-2]: ev.append('RSI یک‌ساعتهٔ طلا رفت بالای ۷۰ (%.0f). قیمت: %.2f' % (r[-1], a[w][-1, 3]))
        MEM['h'] = h
    for u in U:
        try: checkone(u, now, p, ev)
        except Exception as e: LERR['user'] = '%s: %s' % (type(e).__name__, str(e)[:80])
    if p: MEM['p'] = p[1]
def level(kind, per):
    if (kind, per) not in TICK: TICK[kind, per] = G['pivots'].gold(kind, per)
    return TICK[kind, per]
def checkone(u, now, p, ev):
    K = {x['k'] for x in u.a}; fire = u.fire
    if p and 'p' in MEM:
        a, b = MEM['p'], p[1]; lo, hi = min(a, b), max(a, b)
        for x in list(u.a):
            if (x['k'] == 'above' and b >= x['v']) or (x['k'] == 'below' and b <= x['v']): u.a.remove(x); fire('طلا %s %.2f رفت%s. قیمت الان: %.2f' % ('بالای' if x['k'] == 'above' else 'زیر', x['v'], ' (' + x['n'] + ')' if x.get('n') else '', b))
        for x in [x for x in u.a if x['k'] == 'pivot' and a != b]:
            kind, per = x.get('kind', 'classic'), x.get('per', 'D'); d, L = level(kind, per); m = u.mem.setdefault('hit%s%s' % (kind, per), [0, set()])
            if m[0] != d: m[0] = d; m[1] = set()
            q = [(n, v) for n, v in L if lo < v <= hi and n not in m[1]]; m[1] |= {n for n, _ in q}
            if q: fire('طلا به %s پیوت %s %s رسید، %s. قیمت الان: %.2f' % (' و '.join('%s (%.2f)' % z for z in q), KN[kind], PN[per], 'از پایین' if b > a else 'از بالا', b))      # one message even when several levels are crossed at once
    if 'rsi' in K: [fire(x) for x in ev]
    G['news'].alerts(K, u)
    if 'pvsend' in K: G['pivots'].auto(u)
    if 'news' in K:
        S = u.mem.setdefault('news', set())
        for k, v in list(G['CAL'].items()):
            if v['i'] == 'High' and v['c'] == 'USD' and 0 < v['t'] - now <= 900 and k not in S: S.add(k); fire('%d دقیقه تا خبر مهم آمریکا: %s%s' % (round((v['t'] - now) / 60), G['news'].calfa(v['x']) or v['x'], '، پیش‌بینی ' + v['f'] if v['f'] else ''))
def edit(j, u=OWNER):
    with LK:
        k = j.get('k'); A = u.a
        if j.get('del') is not None: A[:] = [x for x in A if x['id'] != j['del']]
        elif k == 'person' and u.own: person(j); return True
        elif k in ('test', 'say', 'sendpv'):
            if not u.own:           # visitors: one message every 5 seconds, 30 an hour, only to themselves
                q = u.mem.setdefault('rate', []); now = time.time(); q[:] = [t for t in q if t > now - 3600]
                if len(q) >= 30 or (q and now - q[-1] < 5): raise ValueError('کمی صبر کن و دوباره بزن')
                q.append(now)
            x = 'سلام! هشدارهای طلا وصل است.' if k == 'test' else G['pivots'].message(j) if k == 'sendpv' else str(j.get('x', ''))[:3500] or '-'
            if not u.send(x): raise ValueError('به تلگرام نرفت. وصل بودن تلگرام را در صفحهٔ هشدار ببین')
            return True
        elif k in ('above', 'below', 'pivot', 'pvsend', 'rsi', 'news', 'brk', 'report'):
            x = {'id': max([int(time.time() * 1000)] + [z['id'] + 1 for z in A]), 'k': k}
            if k in ('above', 'below'):
                x['v'] = float(j['v']); x['n'] = re.sub(r'[^\w\s()‌]', '', str(j.get('n', '')))[:50]; p = price() or (0, MEM.get('p') or G['bars']('xauusd', 300)[1][-1, 3])
                if not p[1] * .3 < x['v'] < p[1] * 3: raise ValueError('قیمت درست نیست')
                if (k == 'above') == (x['v'] <= p[1]): raise ValueError('قیمت همین الان از این عدد رد شده است')
            elif k in ('pivot', 'pvsend'):
                if j.get('kind') not in (G['pivots'].METH + ['all'] * (k == 'pvsend')) or j.get('per') not in PERS: raise ValueError('bad input')
                x.update(kind=j['kind'], per=j['per'], **({'last': int(span(int(time.time()), j['per'])[0])} if k == 'pvsend' else {}))
                if any(a['k'] == k and (a.get('kind', 'classic'), a.get('per', 'D')) == (x['kind'], x['per']) for a in A): return True
            elif any(a['k'] == k for a in A): return True
            if len(A) >= (50 if u.own else 20): raise ValueError('تعداد هشدارها پر است؛ اول یکی را پاک کن')
            A.append(x)
        else: raise ValueError('bad input')
        store(); return True
def now(): p = price(); return {'p': p and [int(p[0]), p[1]], 'last': SPOT[-1] if SPOT else None, 'join': joinlink()}
def mine(key, j=None):              # what a visitor sees and changes: only their own things
    k = bykey(key)
    if not k: w = PEND.get(digest(key or '')); return {**now(), 'linked': False, 'err': {}, 'pend': w['u'] if w else ''}
    if j is not None:
        if j.get('k') == 'leave': SUBS.pop(k, None); MEMS.pop(k, None); store(); tosub(k, 'قطع شد. دیگر پیامی نمی‌آید.'); return {**now(), 'linked': False, 'err': {}}
        if j.get('k') == 'account': account(k, j, key)
        elif j.get('k') == 'logout': SUBS[k]['key'] = [x for x in SUBS[k].get('key', []) if x != digest(key)]; store(); return {**now(), 'linked': False, 'err': {}}
        else: edit(j, user(k))
    v = SUBS.get(k)
    return {**now(), 'linked': bool(v), 'err': {}, **({'n': v['n'], 'a': v['a'], 'log': v['log'], 'u': v.get('u', ''), 'tg': True} if v else {})}
def state(): return {**now(), 'a': ALERTS, 'log': LOG[:30], 'subs': [[k, v['n'] + (' (یوزر: ' + v['u'] + ')' if v.get('u') else ''), v['ok'], len(v.get('a', []))] for k, v in SUBS.items()], 'tg': bool(os.environ.get('TG_TOKEN') and os.environ.get('TG_CHAT')), 'err': LERR, 'extra': {s: int(v[0][-1]) for s, v in EXTRA.items()}}
def load():
    try: j = json.load(open(G['STATE'] + '/alerts.json')); ALERTS.extend(j['a']); LOG.extend(j['log']); SUBS.update({k: {'a': first(), 'log': [], **v} for k, v in j.get('subs', {}).items()}); BAN.update(j.get('ban', [])); CODE[0] = j.get('code', '')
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
