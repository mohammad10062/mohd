# Persian questions about gold. Numbers always come from the data; the local model only helps to understand a question.
import json, re, threading, time, urllib.request
import numpy as np, pandas as pd
G = {}; BUSY = threading.Lock(); MODEL = 'gemma3:4b'; DAY = 86400
MK = {'dollaridxusd': 'شاخص دلار|دلار|dxy|dollar', 'eurusd': 'یورو|eur', 'gbpusd': 'پوند|gbp', 'usdjpy': 'ین|ین ژاپن|jpy|yen', 'usdchf': 'فرانک|chf', 'usdcad': 'دلار کانادا|کانادا', 'audusd': 'دلار استرالیا|استرالیا', 'nzdusd': 'نیوزیلند', 'usdcnh': 'یوان|چین', 'usdzar': 'رند', 'xagusd': 'نقره|silver', 'btcusd': 'بیت کوین|بیتکوین|بیت کویین|btc|bitcoin', 'ethusd': 'اتریوم|اتر|eth', 'brentcmdusd': 'نفت برنت|برنت|نفت|oil', 'lightcmdusd': 'نفت امریکا|wti', 'gascmdusd': 'گاز', 'coppercmdusd': 'مس', 'xpdcmdusd': 'پالادیوم', 'xptcmdusd': 'پلاتین', 'ustbondtrusd': 'اوراق قرضه|اوراق|bond', 'volidxusd': 'شاخص ترس|ویکس|vix', 'usa500idxusd': 'بورس امریکا|بورس|سهام|s&p|sp500|اس اند پی', 'usatechidxusd': 'نزدک|nasdaq', 'usa30idxusd': 'داوجونز|داو جونز|داو', 'deuidxeur': 'بورس المان|دکس|dax', 'jpnidxjpy': 'بورس ژاپن|نیکی', 'chiidxusd': 'بورس چین', 'gdxususd': 'معادن طلا|gdx'}
EVK = {'CORE': 'تورم هسته|core cpi|هسته', 'PCE': 'pce', 'PPI': 'ppi|تولیدکننده|تولید کننده', 'CPI': 'تورم|cpi|inflation', 'CLAIMS': 'متقاضی|مدعیان|claims|بیکاری هفتگی', 'UNRATE': 'نرخ بیکاری|بیکاری|unemployment', 'NFP': 'nfp|اشتغال|نان فارم|پی رول|payroll|ان اف پی', 'RETAIL': 'خرده فروشی|retail', 'FED': 'نرخ بهره|بهره|فدرال|فد|fed|fomc'}
CO = {'rsi_lo': ('RSI رفت زیر ۳۰', 'فروش زیاد'), 'rsi_hi': ('RSI رفت بالای ۷۰', 'خرید زیاد'), 'macd_up': ('MACD رو به بالا تقاطع کرد', ''), 'macd_dn': ('MACD رو به پایین تقاطع کرد', ''), 'e200_up': ('قیمت از میانگین ۲۰۰ رد شد و بالا رفت', ''), 'e200_dn': ('قیمت زیر میانگین ۲۰۰ رفت', ''), 'bb_up': ('قیمت بالای باند بولینگر رفت', ''), 'bb_dn': ('قیمت زیر باند بولینگر رفت', ''), 'cross_up': ('میانگین ۵۰ از ۲۰۰ بالا زد (تقاطع طلایی)', ''), 'cross_dn': ('میانگین ۵۰ زیر ۲۰۰ رفت (تقاطع مرگ)', '')}
INT = ['pivot', 'market', 'event', 'cond', 'now', 'big', 'hours', 'perf', 'day', 'top', 'news', 'help']
MON = 'ژانویه فوریه مارس آوریل مه ژوئن ژوئیه اوت سپتامبر اکتبر نوامبر دسامبر'.split()
def norm(s):
    s = s.lower().translate(str.maketrans('يكآأإة۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩\u200c؟?،,!', 'یکاااه01234567890123456789      ')); return ' ' + re.sub(r'\s+', ' ', s).strip() + ' '
def has(q, words): return any(re.search(r'(?<![\w])' + re.escape(w) + r'(?:\w{0,3})(?![\w])' if len(w) < 4 and not w.isascii() else re.escape(w), q) for w in words.split('|'))
def exact(q, w): return re.search(r'(?<!\w)' + re.escape(w) + r'(?: ?(?:ها|های|رو|را|ی|و))?(?!\w)', q)
def find(q, table):
    best = None
    for k, ws in table.items():
        for w in ws.split('|'):
            if exact(q, w) and (best is None or len(w) > best[1]): best = (k, len(w))
    return best[0] if best else None
def parse(raw):
    q = norm(raw); o = {}
    m = re.search(r'(?<!\d)(1[34]\d\d|20\d\d)[/\-. ](\d{1,2})[/\-. ](\d{1,2})(?!\d)', q)
    if m and int(m[1]) > 2000:
        try: o['date'] = pd.Timestamp(int(m[1]), int(m[2]), int(m[3])).strftime('%Y-%m-%d')
        except ValueError: pass
    y = [int(v) for v in re.findall(r'(?<!\d)(20[0-3]\d)(?!\d)', q)] + [int(v) + 621 for v in re.findall(r'(?<!\d)(13[89]\d|14[01]\d)(?!\d)', q)]
    if y: o['year'] = y[0]; o['since'] = bool(re.search(r'از (سال )?\d{4}|به بعد|تا الان|تا حالا', q))
    o['tf'] = 14400 if re.search(r'(4|چهار) ?ساعت', q) else DAY if re.search('روزانه|روزی|یک روز|1 روز|(?<!چه )(?<!کدام )(?<!اون )(?<!ان )روز ', q) else 3600 if re.search('ساعتی|ساعته|(1|یک) ?ساعت', q) else 0
    ev, mk = find(q, EVK), find(q.replace('بهره', ' '), MK); c = None
    dn = bool(re.search('زیر|پایین|فروش|اومد پا|کم ', q)); 
    if re.search('rsi|ار اس ای|ارسای', q): c = 'rsi_lo' if dn or re.search(r'(?<!\d)[23]\d(?!\d)', q) and 'بالا' not in q else 'rsi_hi'
    elif re.search('macd|مکدی|مک دی', q): c = 'macd_dn' if dn else 'macd_up'
    elif re.search('بولینگر|bollinger', q): c = 'bb_dn' if dn else 'bb_up'
    elif re.search('تقاطع|golden|death', q): c = 'cross_dn' if dn or 'مرگ' in q else 'cross_up'
    elif re.search('میانگین|مووینگ|ema|sma', q): c = 'e200_dn' if dn else 'e200_up'
    if c: o['cond'] = c
    if re.search('پیوت|پیووت|pivot|فلور|floor|حمایت|مقاومت', q): o['per'] = next((k for k, w in (('Y', 'سالانه|سالیانه|سال '), ('M', 'ماهانه|ماهیانه|ماه '), ('W', 'هفتگی|هفته'), ('15m', '15'), ('30m', '30|نیم ساعت'), ('4h', '(4|چهار) ?ساعت'), ('1h', 'ساعت')) if re.search(w, q)), 'D'); o['kind'] = next((k for k, w in (('fib', 'فیبو|fib'), ('cam', 'کاماری|cam'), ('wood', 'وودی|wood')) if re.search(w, q)), 'classic')
    o['side'] = -1 if re.search('ریزش|سقوط|افت', q) else 1 if re.search('رشد|صعود|جهش', q) else 0
    if ev: o['event'] = ev
    if mk: o['market'] = mk
    if re.search('پیوت|پیووت|pivot|فلور|floor|حمایت|مقاومت', q): i = 'pivot'
    elif 'date' in o: i = 'day'
    elif c: i = 'cond'
    elif re.search('تیتر|اخبار|خبر', q) and not ev and not mk: i = 'news'
    elif re.search('چه ساعت|کدام ساعت|کدوم ساعت|چه روز|کدام روز|کدوم روز|روزهای هفته|ساعت ?ها', q): i = 'hours'
    elif re.search('بزرگ ?ترین|بیشترین (تکان|حرکت|ریزش|رشد)|شدیدترین|سقوط|ریزش', q): i = 'big'
    elif ev: i = 'event'
    elif mk: i = 'market'
    elif re.search('با چی|با چه|به چی|به چه|بیشترین ارتباط|چه بازار', q): i = 'top'
    elif re.search('الان|امروز|فردا|پیش ?بینی|میره بالا|بالا میره|پایین میره|میاد پایین|تحلیل|وضعیت|بخرم|بفروشم|خرید|فروش|سیگنال', q): i = 'now'
    elif y: i = 'perf'
    elif re.search('کمک|راهنما|چی بلدی|چه کار', q): i = 'help'
    else: i = None
    if i: o['i'] = i
    return o
def ask_model(raw):
    S = {'type': 'object', 'properties': {'i': {'type': 'string', 'enum': INT + ['none']}, 'market': {'type': 'string', 'enum': list(MK) + ['none']}, 'event': {'type': 'string', 'enum': list(EVK) + ['none']}, 'cond': {'type': 'string', 'enum': list(CO) + ['none']}, 'year': {'type': 'integer'}}, 'required': ['i', 'market', 'event', 'cond', 'year']}
    sysm = 'You label a Persian question about the gold price. i: market = how gold reacted to another market; event = reaction to US economic data or Fed rate; cond = what happened after an indicator signal; now = current state or forecast; big = largest gold moves; hours = best hour or weekday; perf = gold return in a year; pivot = pivot, support or resistance levels; top = which markets move with gold; news = headlines; none = not about these. year 0 if not given.'
    b = json.dumps({'model': MODEL, 'stream': False, 'format': S, 'keep_alive': '10m', 'options': {'temperature': 0, 'num_ctx': 2048, 'num_predict': 90, 'num_thread': 4}, 'messages': [{'role': 'system', 'content': sysm}, {'role': 'user', 'content': raw[:300]}]}).encode()
    if not BUSY.acquire(timeout=1): raise RuntimeError('busy')
    try:
        with urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:11434/api/chat', b, {'Content-Type': 'application/json'}), timeout=100) as f: r = json.loads(json.loads(f.read())['message']['content'])
    finally: BUSY.release()
    o = {k: r[k] for k in ('market', 'event', 'cond') if r.get(k) in {'market': MK, 'event': EVK, 'cond': CO}[k]}
    if r.get('i') in INT: o['i'] = r['i']
    if isinstance(r.get('year'), int) and 2003 <= r['year'] <= 2100 and str(r['year']) in norm(raw): o['year'] = r['year']
    return o
P = lambda v: '—' if v is None or not np.isfinite(v) else '%+.2f%%' % v
R = lambda v: '%d%%' % round(100 * v)
TN = {3600: '۱ ساعت', 14400: '۴ ساعت', DAY: '۱ روز'}
def fd(t, tf=DAY): d = pd.to_datetime(int(t), unit='s'); return '%d %s %d' % (d.day, MON[d.month - 1], d.year)
def link(t, tf, label, s=''): return {'t': int(t), 'tf': tf, 's': s, 'x': label}
def answer(o):
    i, y, since = o.get('i'), o.get('year', 0), o.get('since'); g = lambda k: o.get(k); nm = lambda s: MK[s].split('|')[0]; L, K = [], []; tf = o.get('tf') or 0
    inyr = lambda idx: np.ones(len(idx), bool) if not y else (pd.to_datetime(idx, unit='s').year >= y if since else pd.to_datetime(idx, unit='s').year == y)
    when = '' if not y else (' از %d به بعد' % y if since else ' در %d' % y)
    if i == 'market' and g('market'):
        s = o['market']; tf = tf or 3600
        if s not in G['READY']: return ['دیتای %s هنوز آماده نیست؛ کمی بعد دوباره بپرس.' % nm(s)], []
        d = G['pair'](s, tf); d = d[inyr(d.index)]
        if len(d) < 60: return ['برای %s%s دیتای کافی ندارم.' % (nm(s), when)], []
        c = d.g.corr(d.r); L.append('طلا با %s%s %s (عدد ارتباط %.2f از ۱).' % (nm(s), when, 'تقریباً بی‌ربط بوده' if abs(c) < .1 else ('هم‌جهت' if c > 0 else 'خلاف جهت') + ' حرکت کرده' + ('، قوی' if abs(c) > .5 else '، متوسط' if abs(c) > .25 else '، ولی ضعیف'), c))
        for z, n in ((d[d.z > 2], 'محکم بالا رفت'), (d[d.z < -2], 'محکم پایین آمد')):
            if len(z) >= 10: m = z.g.mean(); L.append('وقتی %s %s (%d بار)، طلا در همان %s به‌طور متوسط %s شد و در %s مواقع %s رفت. %s بعد: %s' % (nm(s), n, len(z), TN[tf], P(m), R((z.g > 0).mean() if m > 0 else (z.g < 0).mean()), 'بالا' if m > 0 else 'پایین', TN[tf], P(z.nx.mean())))
        e = d.loc[d.z.abs().sort_values(ascending=False).index[:3]]; K = [link(t, tf, '%s: %s %s، طلا %s' % (fd(t), nm(s), P(v.r), P(v.g)), s) for t, v in e.iterrows()]
        L.append('هم‌زمان بودن دلیل نمی‌شود که یکی علت دیگری باشد.')
    elif i == 'event' and g('event'):
        k = o['event']; q = G['releases'](k); q = q[q.h1.notna()]; q = q[(q.day.dt.year >= y) if since else (q.day.dt.year == y)] if y else q[q.day.dt.year >= 2010]
        if not len(q): return ['برای این آمار%s موردی در دیتا پیدا نشد.' % when], []
        nk = EVK[k].split('|')[0]; L.append('%s%s: %d بار.' % ({'NFP': 'اشتغال آمریکا', 'FED': 'تغییر بهرهٔ آمریکا', 'PCE': 'تورم PCE', 'PPI': 'قیمت تولیدکننده'}.get(k, nk), when or ' از 2010 به بعد', len(q)))
        a, b = {'FED': ('بهره بالا رفت', 'بهره پایین آمد'), 'UNRATE': ('بیشتر از ماه قبل بود', 'کمتر از ماه قبل بود')}.get(k, ('بیشتر از روند قبلی بود', 'کمتر از روند قبلی بود'))
        for z, n in ((q[q.x > q.ref + 1e-9], a), (q[q.x < q.ref - 1e-9], b)):
            if len(z): L.append('وقتی %s (%d بار): طلا ۵ دقیقه بعد %s، ۱ ساعت بعد %s، تا روز بعد %s. بعد از ۱ ساعت در %s مواقع بالاتر بود.' % (n, len(z), P(z.m5.mean()), P(z.h1.mean()), P(z.d1.mean()), R((z.h1 > 0).mean())))
        if len(q) < 20: L.append('تعداد کم است؛ به این عددها زیاد تکیه نکن.')
        if k not in ('FED', 'UNRATE'): L.append('«روند قبلی» میانگین چند عدد قبلی است، نه پیش‌بینی بازار.')
        K = [link(v['T'], 300, '%s: طلا در ۱ ساعت %s' % (fd(v['T']), P(v.h1))) for _, v in q.iloc[::-1][:3].iterrows()]
    elif i == 'cond' and g('cond'):
        tf = tf or DAY; t, X, N, Y, S = G['feats'](tf, len(G['READY'])); c = o['cond']; f = {'rsi_lo': S['rsi'] < 30, 'rsi_hi': S['rsi'] > 70, 'macd_up': S['macd'] > 0, 'macd_dn': S['macd'] < 0, 'e200_up': S['e200'] > 0, 'e200_dn': S['e200'] < 0, 'bb_up': S['bb'] > 2, 'bb_dn': S['bb'] < -2, 'cross_up': S['e200'] > S['e50'], 'cross_dn': S['e200'] < S['e50']}[c].to_numpy(); ok = (S['e200'] if 'e200' in c or 'cross' in c else S['rsi']).notna().to_numpy(); base = ok & G['start'](t) & inyr(t); e = np.flatnonzero(f[1:] & ~f[:-1] & ok[:-1] & base[1:]) + 1
        if len(e) < 5: return ['%s%s در کندل %s کمتر از ۵ بار پیش آمده؛ برای نتیجه‌گیری کم است.' % (CO[c][0], when, TN[tf])], []
        L.append('%s%s (کندل %s): %d بار.' % (CO[c][0], when or ' از 2008 به بعد', TN[tf], len(e))); diff = []
        for h, k in enumerate((1, 5, 20)):
            v = Y[e, h]; v = v[np.isfinite(v)]; b = Y[base, h]; b = b[np.isfinite(b)]; u, bu = (v > 0).mean(), (b > 0).mean(); diff.append(abs(u - bu) > 2 * (.25 / max(1, len(v))) ** .5); L.append('%d کندل بعد: در %s مواقع بالاتر بود (معمول: %s)، حرکت وسطی %s.' % (k, R(u), R(bu), P(np.median(v))))
        L.append('در بعضی بازه‌ها فرقش با معمول از شانس بیشتر است، ولی تضمین نیست.' if any(diff) else 'فرقش با حالت معمول در حد شانس است؛ یعنی این نشانه به‌تنهایی کمک خاصی نکرده.')
        K = [link(t[x], tf, '%s: ۵ کندل بعد %s' % (fd(t[x]), P(Y[x, 1]))) for x in e[::-1][:4]]
    elif i == 'pivot':
        lv = G['live']; kind, per = o.get('kind', 'classic'), o.get('per', 'D'); at = pd.Timestamp(o['date']).timestamp() + 43200 if o.get('date') else pd.Timestamp(y, 6, 15).timestamp() if y and per == 'Y' else None; d, e, V, src = lv.today(kind, per, at); p = None if at else lv.price(); hm = lambda t: fd(t + 7200) if per not in lv.SEC else fd(t + 14400) + pd.to_datetime(t + 14400, unit='s').strftime(' ساعت %H:%M دبی'); L.append('سطح‌های پیوت %s %s، بازهٔ %s (از روی بازهٔ %s):' % (lv.KN[kind], lv.PN[per], hm(d), hm(src))); L.append('مقاومت‌ها: R1 %.2f، R2 %.2f، R3 %.2f' % tuple(V[4:])); L.append('پیوت: %.2f' % V[3]); L.append('حمایت‌ها: S1 %.2f، S2 %.2f، S3 %.2f' % tuple(V[2::-1]))
        if p: L.append('قیمت زنده %.2f است، یعنی %s پیوت.' % (p[1], 'بالای' if p[1] > V[3] else 'زیر'))
        L.append('این‌که معامله با این سطح‌ها در گذشته سود داده یا نه، در صفحهٔ «استراتژی» است.')
    elif i == 'now':
        p = G['live'].price()
        if p: L.append('قیمت زنده: %.2f' % p[1])
        tf = tf or 14400; r = G['similar'](tf, 4e9); s = r['s']; L.append('آخرین دیتای من مال %s است و قیمت %s بود.' % (fd(r['t']), r['p']))
        if time.time() - r['t'] > 4 * DAY: L.append('دیتا قدیمی است؛ این جواب مال آن تاریخ است، نه امروز.')
        L.append('روند بلندمدت %s، RSI برابر %d، شتاب MACD رو به %s.' % ('بالا' if s['e200'] > 0 else 'پایین', round(s['rsi']), 'بالا' if s['macd'] > 0 else 'پایین'))
        for z in r['r']:
            if z['n'] >= 30: L.append('در %d لحظهٔ شبیه، %s بعد %s مواقع بالا رفت (معمول: %s). بیشترشان بین %s و %s.' % (z['n'], {1: TN[tf], 5: {3600: '۵ ساعت', 14400: '۲۰ ساعت', DAY: '۵ روز کاری'}[tf], 20: {3600: '۲۰ ساعت', 14400: '۸۰ ساعت', DAY: '۲۰ روز کاری'}[tf]}[z['k']], R(z['up']), R(z['base']), P(z['lo']), P(z['hi'])))
        e = G['exam'](tf, len(G['READY']))
        if e['n'] >= 100: b = max(e['base'], 1 - e['base']); L.append('این روش را روی %d لحظهٔ گذشته امتحان کردم: جهت را %s درست گفت؛ حدس ساده %s. %s' % (e['n'], R(e['hit']), R(b), 'کمی بهتر از حدس بوده.' if e['hit'] > b + (1 / e['n']) ** .5 else 'یعنی بهتر از حدس نبوده و سیگنال خرید یا فروش نیست.'))
    elif i == 'big':
        tf = tf or DAY; sd = o.get('side', 0); r = G['big'](tf, y, len(G['READY']), sd); L.append('بزرگ‌ترین %s طلا%s در %s:' % ({-1: 'ریزش‌های', 1: 'رشدهای'}.get(sd, 'حرکت‌های'), ' در %d' % y if y else '', TN[tf])); K = [link(x['t'], tf, '%s: %s%s' % (fd(x['t']), P(x['g']), '، هم‌زمان %s %s' % (nm(x['o'][0][0]) if x['o'][0][0] in MK else x['o'][0][0].upper(), P(x['o'][0][1])) if x['o'] else '')) for x in r[:8]]
    elif i == 'hours':
        r = G['hours'](y or 2015); h = sorted(r['h'].items(), key=lambda v: -v[1][1]); W = ['دوشنبه', 'سه‌شنبه', 'چهارشنبه', 'پنجشنبه', 'جمعه']; d = sorted(r['d'].items(), key=lambda v: -v[1][1]); f = lambda k: '%d:00' % ((int(k) + 4) % 24)
        L += ['از %d به بعد، طلا به وقت دبی بیشتر از همه در این ساعت‌ها تکان خورده: %s.' % (y or 2015, '، '.join('%s (%.2f%%)' % (f(k), v[1]) for k, v in h[:3])), 'آرام‌ترین: %s.' % '، '.join(f(k) for k, v in h[-3:]), 'پرحرکت‌ترین روز: %s (%.2f%%)، آرام‌ترین: %s (%.2f%%).' % (W[int(d[0][0])], d[0][1][1], W[int(d[-1][0])], d[-1][1][1])]
    elif i == 'perf' and y:
        t, a = G['bars']('xauusd', DAY); w = np.flatnonzero(inyr(t))
        if len(w) < 2: return ['برای %d دیتا ندارم.' % y], []
        p0 = a[w[0] - 1, 3] if w[0] else a[w[0], 0]; hi, lo = w[a[w, 1].argmax()], w[a[w, 2].argmin()]; L += ['طلا%s از %.0f به %.0f رسید: %s.' % (when, p0, a[w[-1], 3], P(100 * (a[w[-1], 3] / p0 - 1))), 'بالاترین %.0f (%s)، پایین‌ترین %.0f (%s).' % (a[hi, 1], fd(t[hi]), a[lo, 2], fd(t[lo]))]; K = [link(t[hi], DAY, 'سقف روی نمودار'), link(t[lo], DAY, 'کف روی نمودار')]
    elif i == 'day' and g('date'):
        T = int(pd.Timestamp(o['date']).timestamp()); t, a = G['bars']('xauusd', DAY); j = int(np.searchsorted(t, T, 'left'))
        if j >= len(t) or j < 1 or t[j] - T > 4 * DAY: return ['برای این تاریخ دیتا ندارم (دیتا از %s تا %s است).' % (fd(t[0]), fd(t[-1]))], []
        L.append('طلا در %s از %.2f به %.2f رسید: %s.' % (fd(t[j]), a[j - 1, 3], a[j, 3], P(100 * (a[j, 3] / a[j - 1, 3] - 1)))); z = []
        for s in MK:
            if s in G['READY']:
                r, k = G['rets'](s, DAY)
                if t[j] in k.index and np.isfinite(k[t[j]]) and abs(k[t[j]]) > 1.5: z.append((abs(k[t[j]]), '%s %s' % (nm(s), P(r[t[j]]))))
        L.append('همان روز غیرعادی حرکت کردند: ' + '، '.join(x for _, x in sorted(z, reverse=True)[:6]) + '.' if z else 'بقیهٔ بازارها آن روز حرکت غیرعادی نداشتند.')
        for k in EVK:
            try: q = G['releases'](k); q = q[q.day.dt.strftime('%Y-%m-%d') == pd.to_datetime(t[j], unit='s').strftime('%Y-%m-%d')]
            except Exception: continue
            if len(q) and np.isfinite(q.h1.iloc[0]): L.append('آن روز آمار «%s» آمد و طلا ۱ ساعت بعد %s شد.' % (EVK[k].split('|')[0], P(q.h1.iloc[0])))
        K = [link(t[j], 900, 'آن روز روی نمودار')]
    elif i == 'top':
        r = G['react'](tf or DAY, len(G['READY']))['rows']; f = lambda v: '، '.join('%s (%.2f)' % (nm(x['s']) if x['s'] in MK else x['s'].upper(), x['c']) for x in v); u = [x for x in r if x['s'] != 'gldususd']; L += ['بیشترین هم‌جهتی با طلا: %s.' % f([x for x in u if x['c'] > 0][:5]), 'بیشترین خلاف جهت: %s.' % f([x for x in u if x['c'] < 0][:4]), 'عدد نزدیک ۱ یعنی ارتباط قوی و نزدیک صفر یعنی بی‌ربط.']
    elif i == 'news':
        v = sorted((x for x in list(G['NEWS'].values()) if x['k']), key=lambda x: -x['t'])[:8]
        if not v: return ['هنوز تیتری نرسیده؛ چند دقیقهٔ دیگر بپرس.'], []
        L.append('تازه‌ترین تیترهای مهم برای طلا:'); K = [{'u': x['l'], 'x': (x.get('fa') or x['x']) + ' · ' + x['s']} for x in v]
    else: L = ['این‌ها را می‌توانی بپرسی:', 'وقتی دلار محکم بالا رفت طلا چه کرد؟', 'واکنش طلا به تورم از ۲۰۲۲', 'وقتی RSI زیر ۳۰ رفت بعدش چه شد؟', 'طلا در ۲۰۲۰ چقدر رشد کرد؟', 'بزرگ‌ترین ریزش‌های ۲۰۱۳', 'روز 2020/3/16 چه شد؟', 'طلا چه ساعتی بیشتر حرکت می‌کند؟', 'وضعیت الان طلا چیست؟']
    return L, K
def reply(raw, prev, model=True):
    raw = raw[:300]; o = parse(raw); via = 'data'
    try: old = {k: v for k, v in json.loads(prev or '{}').items() if (k == 'i' and v in INT) or (k == 'market' and v in MK) or (k == 'event' and v in EVK) or (k == 'cond' and v in CO)}
    except Exception: old = {}
    q = norm(raw); short = len(q.split()) <= 6
    if old and (('i' not in o and (o.get('year') or o.get('tf'))) or (o.get('i') == 'perf' and short and re.search('چطور|چی|از |فقط', q) and old.get('i') in ('market', 'event', 'cond', 'big', 'hours'))): o = {**old, **{k: v for k, v in o.items() if k != 'i' and v}}
    if 'i' not in o and model:
        try: m = ask_model(raw); via = 'model'; o = {**o, **{k: v for k, v in m.items() if v}}
        except Exception as e: print('MODEL', type(e).__name__, str(e)[:100], flush=True)
    need = {'market': 'market', 'event': 'event', 'cond': 'cond', 'perf': 'year', 'day': 'date'}.get(o.get('i'))
    if need and not o.get(need): o['i'] = 'help'
    ok = o.get('i') not in (None, 'help'); L, K = answer(o)
    if ok and via == 'model': L = ['سؤالت را این‌طور فهمیدم: %s. اگر منظورت این نبود، جور دیگری بپرس.' % {'pivot': 'سطح‌های پیوت', 'market': 'رابطهٔ طلا با ' + MK.get(o.get('market'), '').split('|')[0], 'event': 'واکنش طلا به ' + EVK.get(o.get('event'), '').split('|')[0], 'cond': 'وقتی ' + CO.get(o.get('cond'), ('',))[0], 'now': 'وضعیت طلا', 'big': 'بزرگ‌ترین حرکت‌ها', 'hours': 'ساعت‌های پرحرکت', 'perf': 'بازده سال', 'top': 'بازارهای مرتبط با طلا', 'news': 'تیترهای خبر', 'day': 'یک روز خاص'}[o['i']]] + L
    if not ok and not re.search('کمک|راهنما', q): L = ['سؤالت را درست نفهمیدم.'] + L
    return {'L': L, 'K': K, 'o': {k: v for k, v in o.items() if k in ('i', 'market', 'event', 'cond')} if ok else old, 'via': via, 'ex': not ok}
