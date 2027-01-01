# Practice trading on gold: a play-money account, bots that follow a strategy, rules written in Persian, and the same rules on the past
import re, threading, time
from functools import lru_cache
import numpy as np, pandas as pd
import live, strat, lib
G = {}; DAY = 86400; LK = threading.RLock(); OZ = 100; LEV = 100; FIN = .05
def half(p): return p * strat.SPREAD.get(time.gmtime().tm_year, 1.5) / 1e4 * .75       # half of 1.5 usual spreads
# ---------- rules in words ----------
MA = r'(ema|sma|ma|میانگین|مووینگ)'; NUM = r'(\d+(?:\.\d+)?)'; UP = r'(?:بالای|بالاتر از|بالا تر از|بیشتر از|بالا|بیشتر)'; DN = r'(?:زیر|پایین تر از|پایینتر از|کمتر از|پایین|کمتر)'; PER = r'(?:\s*(روزانه|هفتگی|ماهانه))?'
NAMES = [('super', r'سوپر ?ترند|supertrend', 1), ('engulf', r'انگالف\S*|اینگالف\S*|engulf\S*', 0), ('pin', r'پین ?بار|pin ?bar', 0), ('star', r'ستاره(?: صبح| عصر)?', 0), ('fvg', r'fvg', 0), ('ob', r'اوردر ?بلاک|order ?block', 0), ('bos', r'bos', 0), ('sweep', r'جمع کردن نقدینگی|نقدینگی|sweep', 0), ('inside', r'اینساید ?بار|inside ?bar', 0), ('ichi', r'ایچیموکو|ichimoku', 0), ('sar', r'پارابولیک(?: sar)?|sar', 1), ('ha', r'هیکن ?آ?ا?شی', 1)]
STOPW = set('اگر اگه وقتی هر وقت زمانی که موقعی شد بشه بشود شده بود باشد باشه است هست رفت رسید برسد برسه زد بزند بزنه و هم بعد در تو توی داخل روی رو را از به با کن کنه بکن میکنه قیمت طلا کندل کندلی تایم فریم تایمفریم ساعته دقیقه ای یک یه من میخوام لطفا برای واسه تا پیوت کلاسیک فلور بازار جهت معامله ترید وارد شو بگیر بذار بگذار سود لات حجم خط سطح شکست بشکند بشکنه شکسته کرد عبور رد همزمان نیز آن این شود برود بره داد بده دلاری مساوی مقدار نشانه سیگنال بسته شدن پشت تر سر هم برابر سبز قرمز صعودی نزولی'.split())
def norm(s):
    s = str(s)[:400].lower().translate(str.maketrans({**{c: str(i % 10) for i, c in enumerate('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩')}, 'ي': 'ی', 'ى': 'ی', 'ك': 'ک', 'ة': 'ه', '٫': '.', '،': ' ', '؛': ' ', '٪': '%'})).replace('\u200c', ' ').replace('%', ' درصد '); s = re.sub(r'\b0/(\d)', r'0.\1', s)
    for a, b in (('آر اس ای', 'rsi'), ('ار اس ای', 'rsi'), ('آر اس آی', 'rsi'), ('مکدی', 'macd'), ('مک دی', 'macd'), ('استاپ لاس', 'حد ضرر'), ('حد زیان', 'حد ضرر'), ('استاپ', 'حد ضرر'), ('تیک پروفیت', 'حد سود'), ('تارگت', 'حد سود'), ('هدف', 'حد سود'), ('یک ساعت', '1 ساعت'), ('چهار ساعت', '4 ساعت'), ('پانزده دقیقه', '15 دقیقه'), ('یک ربع', '15 دقیقه'), ('هم جهت با روند', 'هم جهت روند'), ('میانگین متحرک', 'میانگین')): s = s.replace(a, b)
    return ' ' + re.sub(r'\s+', ' ', re.sub(r'[()\[\]!?؟:"«»\n\r\t,]|\.(?!\d)', ' ', s)) + ' '
WORD = {'یک': 1, 'دو': 2, 'سه': 3, 'چهار': 4, 'پنج': 5}
@lru_cache(200)
def parse(text):                    # a dict of plain conditions, or a clear message about what was not understood
    s = norm(text); R = {'buy': [], 'sell': [], 'exit': [], 'tf': None, 'lot': None, 'sl': None, 'tp': None, 'trend': False, 'hours': None, 'mirror': False}
    def take(rx, f):
        nonlocal s
        while (m := re.search(rx, s)): f(m); s = s[:m.start()] + ' ' + s[m.end():]
    if re.search(r'\sیا\s', s): raise ValueError('«یا» را بلد نیستم. برای هر حالت یک ربات جدا بساز')
    if re.search(r'\s(نباشد|نباشه|نیست|نشد|نرفت|نکن|نخر|نفروش|مگر)\s', s): raise ValueError('جملهٔ منفی را بلد نیستم. شرط را مثبت بنویس، مثلاً «RSI زیر ۵۰»')
    take(NUM + r'\s*لات', lambda m: R.update(lot=float(m[1]))); take(r'هم ?جهت(?: روند)?', lambda m: R.update(trend=True)); take(r'(?:و )?(?:بر ?عکس(?:ش|شم)?)(?: هم)?', lambda m: R.update(mirror=True))
    unit = r'\s*(دلار|درصد|atr|پیپ)?'
    def dist(k):
        def f(m):
            v, u = float(m[1]), m[2] or 'دلار'
            if u == 'پیپ': v, u = v / 10, 'دلار'
            a, b = {'دلار': (.5, 500), 'درصد': (.02, 20), 'atr': (.2, 20)}[u]
            if not a <= v <= b: raise ValueError('حد ضرر یا سود باید بین %g و %g %s باشد' % (a, b, u))
            R[k] = (v, u)
        return f
    kw = [(r'(?:حد ?ضرر|ضرر|(?<=\s)sl)\s*(?:را|رو|هم|=)?\s*' + NUM + unit, 'sl'), (r'(?:حد ?سود|(?<=\s)tp|سود)\s*(?:را|رو|هم|=)?\s*' + NUM + unit, 'tp')]; nm = [(NUM + unit + r'\s*(?:حد ?)?ضرر', 'sl'), (NUM + unit + r'\s*(?:حد ?)?سود', 'tp')]
    at = lambda L: min([m.start() for rx, _ in L if (m := re.search(rx, s))] or [999])
    for rx, k in (nm + kw if at(nm) < at(kw) else kw + nm): take(rx, dist(k))      # "loss 5 profit 10" or "5 loss 10 profit": whichever order comes first
    def hrs(m):
        a, b = int(m[1]), int(m[2])
        if a > 24 or b > 24 or a == b: raise ValueError('ساعت را بین ۰ تا ۲۴ بنویس')
        R['hours'] = (a % 24, b % 24)
    take(r'(?:بین|از)?\s*ساعت\s*(\d{1,2})\s*(?:تا|و)\s*(?:ساعت\s*)?(\d{1,2})(?: دبی)?', hrs)
    def tf(m):
        v = {'15 دقیقه': '15m', '1 ساعت': '1h', '4 ساعت': '4h'}.get('%s %s' % (m[1], m[2]))
        if not v: raise ValueError('تایم‌فریم‌ها: ۱۵ دقیقه، ۱ ساعت، ۴ ساعت، روزانه')
        R['tf'] = v
    take(r'(\d+)\s*(دقیقه|ساعت)(?:ه|\sه|\sای|\sیی)?(?=\s|\x01)', tf)
    s = re.sub(r'\s+', ' ', s)
    q = []                          # (position, condition) in the order written; the text is blanked but keeps its length
    def cond(rx, f):
        nonlocal s
        for m in list(re.finditer(rx, s)):
            if '\x01' in m[0]: continue
            c = f(m)
            if c: q.append((m.start(), c)); s = s[:m.start()] + '\x01' * (m.end() - m.start()) + s[m.end():]
    pk = lambda m, i: {'هفتگی': 'W', 'ماهانه': 'M'}.get(m[i], 'D'); kind = 'cam' if 'کاماریلا' in s else 'fib' if 'فیبو' in s else 'wood' if 'وودی' in s else 'classic'; s = re.sub(r'کاماریلا|فیبوناچی|فیبو|وودی', lambda m: ' ' * len(m[0]), s)
    small = lambda n: int(n) if 2 <= float(n) <= 400 else (_ for _ in ()).throw(ValueError('عدد میانگین یا تعداد کندل باید بین ۲ و ۴۰۰ باشد'))
    cond(r'rsi\s*(?:14)?\s*(?:از|به)?\s*(' + UP + '|' + DN + r')\s*(?:از\s*)?' + NUM, lambda m: ('rsi', 1 if re.fullmatch(UP, m[1]) else -1, float(m[2])))
    cond(r'rsi\s*(?:14)?\s*از\s*' + NUM + r'\s*(بالا|پایین)(?:تر)?', lambda m: ('rsi', 1 if m[2] == 'بالا' else -1, float(m[1])))
    ma = lambda w: 'sma' if w == 'sma' else 'ema'
    cond(MA + r'\s*(\d+)\s*(?:از|روی)\s*(?:' + MA + r'\s*)?(\d+)\s*(?:رو |را )?\s*(?:به )?(بالا|پایین)(?:تر)?', lambda m: ('cross', 1 if m[5] == 'بالا' else -1, small(m[2]), small(m[4]), ma(m[1])))
    cond(MA + r'\s*(\d+)\s*(' + UP + '|' + DN + r')\s*(?:' + MA + r'\s*)?(\d+)', lambda m: ('mas', 1 if re.fullmatch(UP, m[3]) else -1, small(m[2]), small(m[5]), ma(m[1])))
    cond('(' + UP + '|' + DN + r')\s*(?:از\s*)?' + MA + r'\s*(\d+)', lambda m: ('ma', 1 if re.fullmatch(UP, m[1]) else -1, small(m[3]), ma(m[2])))
    cond(r'macd\s*(مثبت|منفی|بالای صفر|زیر صفر)', lambda m: ('macd0', 1 if m[1] in ('مثبت', 'بالای صفر') else -1)); cond(r'macd\s*(?:از\s*)?(?:خط\s*)?(?:سیگنال\s*)?(?:به\s*)?(بالا|پایین)', lambda m: ('macd', 1 if m[1] == 'بالا' else -1))
    cond(r'(?:(زیر|بالای)\s*)?باند\s*(پایین|بالا)ی?(?:\s*بولینگر)?', lambda m: ('bb', 1 if m[2] == 'بالا' else -1)); cond('(' + UP + '|' + DN + r')\s*بولینگر', lambda m: ('bb', 1 if re.fullmatch(UP, m[1]) else -1))
    cond(r'(سقف|کف)\s*(دیروز|روز قبل|هفته قبل|هفته پیش|ماه قبل|ماه پیش)', lambda m: ('prev', 1 if m[1] == 'سقف' else -1, 'W' if 'هفته' in m[2] else 'M' if 'ماه' in m[2] else 'D')); cond(r'(سقف|کف)\s*(\d+)(?:\s*کندل\S*)?', lambda m: ('brk', 1 if m[1] == 'سقف' else -1, small(m[2])))
    LV = r'(r ?[1-3]|s ?[1-3]|(?<=\s)p(?=\s)|خط پیوت|پیوت(?=\s*(?:روزانه|هفتگی|ماهانه|رسید|بالا|پایین|رد|را|رو)))'; lv = lambda w: 'P' if w in ('p', 'خط پیوت', 'پیوت') else w.replace(' ', '').upper()
    cond('(' + UP + '|' + DN + r')\s*(?:از\s*)?(?:پیوت\s*)?' + LV + PER, lambda m: ('pst', 1 if re.fullmatch(UP, m[1]) else -1, lv(m[2]), pk(m, 3), kind))
    cond(LV + PER + r'\s*(?:رو|را)?\s*(?:به\s*)?(بالا|پایین)', lambda m: ('px', 1 if m[3] == 'بالا' else -1, lv(m[1]), pk(m, 2), kind)); cond(LV + PER + r'\s*(?:رو|را)?\s*(شکست|بشکن\S*|رد|عبور)', lambda m: ('px', 0, lv(m[1]), pk(m, 2), kind)); cond(LV + PER, lambda m: ('pt', 0, lv(m[1]), pk(m, 2), kind))
    cond(r'(?:(\d|یک|دو|سه|چهار|پنج)\s*)?کندل\s*(سبز|قرمز)', lambda m: ('run', 1 if m[2] == 'سبز' else -1, int(WORD.get(m[1], m[1]) or 1)))
    cond(NUM + r'\s*(دلار|درصد)\s*(?:به\s*)?(بالا|رشد|پایین|ریخت|افت|سقوط)(?:\s*(?:رفت|کرد|آمد|اومد))?(?:\s*در\s*(\d+)\s*کندل)?', lambda m: ('mv', 1 if m[3] in ('بالا', 'رشد') else -1, float(m[1]), m[2], min(200, int(m[4] or 1))))
    for k, rx, state in NAMES: cond('(?:' + rx + r')(?:\s*(سبز|قرمز|صعودی|نزولی|خرید|فروش))?', lambda m: ('lib', {'سبز': 1, 'صعودی': 1, 'خرید': 1, 'قرمز': -1, 'نزولی': -1, 'فروش': -1}.get(m[1], 0), k, state))
    if 'روزانه' in s: R['tf'] = R['tf'] or 'D'; s = s.replace('روزانه', ' ' * 6)
    q.sort(); V = [(m.start(), m.end(), 'buy' if re.match(r'بخر|خرید|لانگ|buy', m[0]) else 'exit' if re.match('خروج|ببند|خارج', m[0]) else 'sell') for m in re.finditer(r'بخره?|خرید|لانگ|buy|بفروشه?|فروش|شورت|sell|خروج|ببنده?|خارج', s)]
    for a, b, _ in V: s = s[:a] + ' ' * (b - a) + s[b:]
    bad = [w for w in re.sub('\x01+', ' ', s).split() if w not in STOPW]
    if any(re.search(r'\d', w) for w in bad): raise ValueError('این قسمت را نفهمیدم: «%s». نمونه‌ها را ببین و ساده‌تر بنویس' % ' '.join(bad)[:80])
    if not V: raise ValueError('بنویس «بخر» یا «بفروش»')
    # conditions belong to the next verb, or to the verb before them when the sentence starts with the verb. positions are safe because blanks kept the length
    first = V[0][0]; lead = not q or first < q[0][0]
    for at, c in q:
        k = ([v for v in V if v[0] < at] or V[:1])[-1][2] if lead else ([v for v in V if v[0] > at] or V[-1:])[0][2]
        R[k].append(c)
    for k, d in (('buy', 1), ('sell', -1)):
        R[k] = [(c[0], d, *c[2:]) if c[0] in ('px', 'lib') and c[1] == 0 else c for c in R[k]]
    if R['mirror']:
        flip = lambda c: ('rsi', -c[1], 100 - c[2]) if c[0] == 'rsi' else (c[0], -c[1], {'R': 'S', 'S': 'R'}.get(c[2][0], 'P') + c[2][1:], *c[3:]) if c[0] in ('pst', 'px', 'pt') else (c[0], -c[1], *c[2:])
        if R['buy'] and not R['sell']: R['sell'] = [flip(c) for c in R['buy']]
        elif R['sell'] and not R['buy']: R['buy'] = [flip(c) for c in R['sell']]
    for k, n in (('buy', 'خرید'), ('sell', 'فروش'), ('exit', 'خروج')):
        if any(v[2] == k for v in V) and not R[k]: raise ValueError('برای %s شرطی پیدا نکردم. مثلاً بنویس «وقتی RSI زیر ۳۰ رفت بخر»' % n)
    if not R['buy'] and not R['sell']: raise ValueError('شرط ورود پیدا نکردم')
    if R['exit'] and R['buy'] and R['sell']: raise ValueError('«خروج وقتی…» را فقط با یک جهت بنویس: یا خرید یا فروش')
    R['auto'] = []
    if not R['sl']: R['sl'] = (1.5, 'atr'); R['auto'].append('حد ضرر نگفتی')
    if not R['tp'] and not R['exit']: R['tp'] = (2 * R['sl'][0], R['sl'][1]); R['auto'].append('هدف نگفتی')
    R['unknown'] = bad; return R
FP = {'D': 'روزانه', 'W': 'هفتگی', 'M': 'ماهانه'}; LN = {n: k[0] for n, k in lib.S.items()}
def g_(v): return '%g' % v
def say1(c):
    k, d = c[:2]; u = lambda a, b: a if d > 0 else b
    return {'rsi': lambda: 'RSI %s %s' % (u('بالای', 'زیر'), g_(c[2])), 'cross': lambda: '%s %d از %d %s بزند' % (c[4].upper(), c[2], c[3], u('بالا', 'پایین')), 'mas': lambda: '%s %d %s %d' % (c[4].upper(), c[2], u('بالای', 'زیر'), c[3]), 'ma': lambda: 'قیمت %s %s %d' % (u('بالای', 'زیر'), c[3].upper(), c[2]), 'macd0': lambda: 'MACD ' + u('مثبت', 'منفی'), 'macd': lambda: 'MACD %s خط سیگنال' % u('بالای', 'زیر'),
        'bb': lambda: 'قیمت %s بولینگر' % u('بالای باند بالای', 'زیر باند پایین'), 'prev': lambda: 'بسته شدن %s %s قبل' % (u('بالای سقف', 'زیر کف'), {'D': 'روز', 'W': 'هفتهٔ', 'M': 'ماه'}[c[2]]), 'brk': lambda: 'بسته شدن %s %d کندل قبل' % (u('بالای سقف', 'زیر کف'), c[2]), 'pst': lambda: 'قیمت %s %s %s %s' % (u('بالای', 'زیر'), c[2], live.KN[c[4]], FP[c[3]]), 'px': lambda: 'قیمت از %s %s %s رد شود و %s بسته شود' % (c[2], live.KN[c[4]], FP[c[3]], u('بالایش', 'پایینش')), 'pt': lambda: 'قیمت به %s %s %s برسد' % (c[2], live.KN[c[4]], FP[c[3]]),
        'run': lambda: '%d کندل %s پشت هم' % (c[2], u('سبز', 'قرمز')), 'mv': lambda: '%s %s %s در %d کندل' % (g_(c[2]), c[3], u('بالا رفتن', 'پایین آمدن'), c[4]), 'lib': lambda: 'نشانهٔ %s %s' % (u('خرید', 'فروش'), lib.S[c[2]][1])}[k]()
def explain(R, tf):                 # what was understood, in plain Persian
    dist = lambda x: '%s %s' % (g_(x[0]), 'برابر ATR (اندازهٔ معمول کندل)' if x[1] == 'atr' else x[1]); L = ['کندل %s' % live.PN[tf]]
    for k, n in (('buy', 'بخر'), ('sell', 'بفروش'), ('exit', 'ببند')):
        if R[k]: L.append('%s وقتی: %s' % (n, ' و '.join(map(say1, R[k]))))
    L.append('حد ضرر: ' + dist(R['sl'])); L.append('هدف: ' + dist(R['tp']) if R['tp'] else 'هدف عددی ندارد؛ با شرط خروج بسته می‌شود')
    if R['hours']: L.append('فقط از ساعت %d تا %d دبی' % R['hours'])
    if R['trend']: L.append('فقط هم‌جهت روند (میانگین ۲۰۰)')
    if R['auto']: L.append('%s؛ خودم گذاشتم.' % ' و '.join(R['auto']))
    if R['unknown']: L.append('این کلمه‌ها را نفهمیدم و نادیده گرفتم: ' + '، '.join(w[:20] for w in R['unknown'][:8]))
    L.append('ورود وقتی است که همهٔ شرط‌ها تازه با هم درست شوند.'); return L
def prevlv(t, a, per, kind):        # levels from the finished period before each bar
    s, _, b, i, j = live.cut(t, a, per); H = np.full((len(s), 3), np.nan); H[1:] = b[:-1, 1:4]; n = j - i; return np.repeat(live.levels(H[:, 0], H[:, 1], H[:, 2], kind).T, n, 0), np.repeat(H, n, 0)
def mask(c, t, a, tf):
    o, h, l, x = a.T; X = pd.Series(x); k, d = c[:2]; sh = lib.sh; sd = lambda u, v: (u > v) if d > 0 else (u < v); av = lambda n, w: (X.rolling(n).mean() if w == 'sma' else X.ewm(span=n, adjust=False, min_periods=n).mean()).to_numpy()
    if k == 'rsi': return sd(live.rsi(x), c[2])
    if k == 'cross': u, v = av(c[2], c[4]), av(c[3], c[4]); return sd(u, v) & ~sd(sh(u), sh(v)) & ~np.isnan(sh(v))
    if k == 'mas': return sd(av(c[2], c[4]), av(c[3], c[4]))
    if k == 'ma': return sd(x, av(c[2], c[3]))
    if k in ('macd', 'macd0'): m = (X.ewm(span=12, adjust=False).mean() - X.ewm(span=26, adjust=False).mean()); return sd(m.to_numpy(), m.ewm(span=9, adjust=False).mean().to_numpy() if k == 'macd' else 0)
    if k == 'bb': return sd(x, (X.rolling(20).mean() + d * 2 * X.rolling(20).std()).to_numpy())
    if k == 'brk': return sd(x, sh((pd.Series(h).rolling(c[2]).max() if d > 0 else pd.Series(l).rolling(c[2]).min()).to_numpy()))
    if k == 'prev': return sd(x, prevlv(t, a, c[2], 'classic')[1][:, 0 if d > 0 else 1])
    if k in ('pst', 'px', 'pt'):
        v = prevlv(t, a, c[3], c[4])[0][:, ['S3', 'S2', 'S1', 'P', 'R1', 'R2', 'R3'].index(c[2])]
        return sd(x, v) if k == 'pst' else sd(x, v) & ~sd(sh(x), v) & ~np.isnan(sh(x)) if k == 'px' else (l <= v) & (h >= v)
    if k == 'run': return pd.Series(((x > o) if d > 0 else (x < o)).astype(float)).rolling(c[2]).sum().to_numpy() == c[2]
    if k == 'mv': p = sh(x, c[4]); return d * (x - p) / (p / 100 if c[3] == 'درصد' else 1) >= c[2]
    g = lib.signals(c[2], t, a)[0]; return (g[3] if d > 0 else g[2]) if c[3] else (g[0] if d > 0 else g[1])
def rulesig(R, t, a, tf):
    sec = lib.TF[tf][0]; N = len(t); o, h, l, x = a.T; F = np.zeros(N, bool); tr = np.nanmax([h - l, abs(h - lib.sh(x)), abs(l - lib.sh(x))], axis=0); atr = pd.Series(tr).ewm(alpha=1 / 14, adjust=False).mean().to_numpy(); out = []
    with np.errstate(invalid='ignore'):
        for k in ('buy', 'sell', 'exit'):
            m = np.ones(N, bool) if R[k] else F
            for c in R[k]: m = m & mask(c, t, a, tf)
            if k != 'exit':
                if R['hours'] and R[k]: a0, b0 = R['hours']; H = (t + sec + 14400) % DAY // 3600; m = m & (((H >= a0) & (H < b0)) if a0 < b0 else ((H >= a0) | (H < b0)))
                m = m & ~lib.shb(m)
            out.append(m)
    f = lambda z: None if not z else np.full(N, z[0]) if z[1] == 'دلار' else x * z[0] / 100 if z[1] == 'درصد' else atr * z[0]
    return [out[0] & ~out[1], out[1] & ~out[0], out[2], out[2]], 1, 1, 0, (f(R['sl']), f(R['tp']))
def sig(st, rule, t, a, tf): return rulesig(parse(rule), t, a, tf) if rule else lib.signals(st, t, a)
def spec(j):                        # check what the person chose
    rule = str(j.get('rule') or '').strip()[:300]; tf = j.get('f') or j.get('tf')
    if rule: R = parse(rule); tf = R['tf'] or (tf if tf in lib.TF else '1h')
    elif j.get('st') not in lib.S: raise ValueError('اول یک استراتژی انتخاب کن')
    if tf not in lib.TF: raise ValueError('bad input')
    if rule and R['hours'] and tf == 'D': raise ValueError('محدودیت ساعت با کندل روزانه معنی ندارد')
    if not rule and lib.S[j['st']][0] == 'time' and lib.TF[tf][0] > 3600: raise ValueError('این استراتژی فقط با ۱۵ دقیقه و ۱ ساعت کار می‌کند')
    lot = (R['lot'] if rule else None) or live.num(j.get('lot', .01), .01, 100)
    return ('' if rule else j['st']), rule, tf, round(live.num(lot, .01, 100), 2), bool((rule and R['trend']) or str(j.get('trend')) in ('1', 'True'))
def title(st, rule): return 'قانون خودت' if rule else lib.S[st][1]
# ---------- the same rule on the past, in dollars ----------
RUN = {}; RL = threading.Lock()
def past(st, rule, tf, trend):
    key = (st, rule, tf, trend, int(time.time() // DAY))
    with RL:
        if key not in RUN:
            if len(RUN) >= 24: RUN.pop(next(iter(RUN)))
            sec = lib.TF[tf][0]; t, a = G['bars']('xauusd', sec); w = t + sec <= time.time(); t, a = t[w], a[w]; R, _ = lib.walk(t, a, sig(st, rule, t, a, tf), trend, 0)
            e = np.array([r[0] for r in R], int); x = np.array([r[1] for r in R], int); s = np.array([r[2] for r in R]); g = np.array([r[3] for r in R]); o = a[e, 0] if len(e) else np.zeros(0)
            worst = np.array([min(0., (a[i:j + 1, 2].min() - p) if d > 0 else (p - a[i:j + 1, 1].max())) for i, j, d, p in zip(e, x, s, o)])
            y = np.asarray(pd.to_datetime(t[e], unit='s').year) if len(e) else np.zeros(0, int); sp = np.array([strat.SPREAD.get(v, 1.5) for v in y]); cost = o * sp * 1.5e-4 + np.where(s > 0, o * FIN * (t[x] - t[e]) / DAY / 365, 0) if len(e) else np.zeros(0)
            RUN[key] = dict(t=t[e], x=t[x], s=s, o=o, pl=o * g / 100 - cost, worst=worst, y=y, span=(int(t[min(210, len(t) - 1)]), int(t[-1])), hold=(t, a[:, 3]))
        return RUN[key]
def sim(j):
    st, rule, tf, lot, trend = spec(j); bal = live.num(j.get('bal', 10000), 100, 1e7); y0 = int(live.num(j.get('y', 2003), 2003, 2100)); P = past(st, rule, tf, trend); w = P['y'] >= y0; f = lambda v, d=2: round(float(v), d)
    out = {'say': explain(parse(rule), tf) if rule else ['کندل %s' % live.PN[tf], lib.S[st][2]] + (['فقط هم‌جهت روند (میانگین ۲۰۰)'] if trend else []), 'x': title(st, rule), 'tf': tf, 'lot': lot, 'bal': bal, 'n': int(w.sum()), 'from': int(max(P['span'][0], pd.Timestamp(y0, 1, 1).timestamp())), 'to': P['span'][1]}
    if out['n'] < 5: return out
    t, x, o = P['t'][w], P['x'][w], P['o'][w]; pl = P['pl'][w] * lot * OZ; q = bal + np.cumsum(pl); before = np.r_[bal, q[:-1]]; low = before + P['worst'][w] * lot * OZ; need = o * lot * OZ / LEV; dead = np.flatnonzero((low < need / 2) | (before < need)); out['dead'] = int(t[dead[0]]) if len(dead) else None
    n = len(pl); lose = pl < 0; k = m = 0
    for v in lose: k = k + 1 if v else 0; m = max(m, k)
    pk = np.maximum.accumulate(np.r_[bal, q]); dd = pk - np.r_[bal, q]; yy = P['y'][w]; i = np.unique(np.linspace(0, n - 1, 140).astype(int)); h = n // 2; te = pl / (o * lot * OZ); risk = f(-np.median(pl[lose])) if lose.any() else 0
    return {**out, 'win': f((pl > 0).mean(), 3), 'tot': f(pl.sum()), 'end': f(q[-1]), 'dd': f(dd.max()), 'aw': f(pl[pl > 0].mean()) if (pl > 0).any() else 0, 'al': f(pl[lose].mean()) if lose.any() else 0, 'big': f(pl.min()), 'row': m, 't': f(te.mean() / (te.std() or 1) * n ** .5), 'h': [f(pl[:h].sum()), f(pl[h:].sum())], 'yr': [[int(v), f(pl[yy == v].sum())] for v in range(int(yy[0]), int(yy[-1]) + 1)], 'eq': [[int(x[v]), f(q[v], 0)] for v in i], 'risk': risk, 'lot1': max(.01, f(.01 * bal / (risk / lot), 2)) if risk else None, 'last': [[int(t[v]), int(x[v]), int(P['s'][w][v]), f(pl[v])] for v in range(n - 1, max(-1, n - 7), -1)]}
# ---------- the practice account ----------
OWN = {}                            # the owner's account; visitors keep theirs in their own record
def new(b=10000): return {'start': b, 'cash': b, 'pos': [], 'hist': [], 'bots': [], 'on': int(time.time()), 'id': 1}
def acc(k):                         # k: a visitor's chat id, or None for the owner
    if k is None:
        if not OWN: OWN.update(new())
        return OWN
    v = live.SUBS[k]
    if 'tr' not in v: v['tr'] = new()
    return v['tr']
def pnl(x, p, now):
    out = p - x['s'] * half(p); return (x['s'] * (out - x['o']) - (x['o'] * FIN * (now - x['t']) / DAY / 365 if x['s'] > 0 else 0)) * x['lot'] * OZ
def equity(A, p, now): return A['cash'] + sum(pnl(x, p, now) for x in A['pos'])
def used(A, p): return sum(x['lot'] for x in A['pos']) * OZ * p / LEV
def shut(u, A, x, p, now, why):
    v = pnl(x, p, now); A['pos'].remove(x); A['cash'] = round(A['cash'] + v, 2); A['hist'].insert(0, {'s': x['s'], 'lot': x['lot'], 'o': x['o'], 't': x['t'], 'c': round(p - x['s'] * half(p), 2), 'x': int(now), 'pl': round(v, 2), 'n': x['n'], 'why': why}); del A['hist'][80:]
    for b in A['bots']:
        if b['id'] == x.get('bot'): b['n'] += 1; b['pl'] = round(b['pl'] + v, 2); b['w'] += v > 0
    u.fire('حساب تمرینی: %s %g لات بسته شد (%s)، %+.2f دلار. موجودی: %.2f' % ('خرید' if x['s'] > 0 else 'فروش', x['lot'], why, v, A['cash']))
def put(u, A, s, lot, p, now, sl, tp, n, bot=None, why=''):
    if used(A, p) + lot * OZ * p / LEV > equity(A, p, now): raise ValueError('موجودی تمرینی برای این حجم کافی نیست. با %g لات باید دست‌کم %.0f دلار آزاد باشد' % (lot, lot * OZ * p / LEV))
    o = round(p + s * half(p), 2); A['id'] += 1; A['pos'].append({'id': A['id'], 's': s, 'lot': lot, 'o': o, 't': int(now), 'sl': sl and round(sl, 2), 'tp': tp and round(tp, 2), 'n': n, 'bot': bot})
    u.fire('حساب تمرینی: %s %g لات طلا در %.2f%s%s\n%s' % ('خرید' if s > 0 else 'فروش', lot, o, '، حد ضرر %.2f' % sl if sl else '', '، هدف %.2f' % tp if tp else '', why or n))
CUR = {}
def closed(tf):                     # finished bars, with a window that starts at a fixed place
    sec = lib.TF[tf][0]; t, a = live.tip(*G['bars']('xauusd', sec), sec) if sec < DAY else live.cut(*live.tip(*G['bars']('xauusd', 3600), 3600), 'D')[0:3:2]; w = t + sec <= time.time(); t, a = t[w], a[w]; i = max(0, int(np.searchsorted(t, t[-1] // (2000 * sec) * 2000 * sec - 9000 * sec))); return t[i:], a[i:]
def latest(st, rule, tf, trend):    # the decisions at the last finished bar
    t, a = closed(tf); key = (st, rule, tf, trend)
    if CUR.get(key, (0,))[0] != int(t[-1]):
        if len(CUR) > 300: CUR.clear()
        (el, es, xl, xs), stop, tgt, mb, atr = sig(st, rule, t, a, tf); c = a[-1, 3]; e, f = bool(el[-1]), bool(es[-1])
        if trend: m = pd.Series(a[:, 3]).ewm(span=200, adjust=False).mean().to_numpy()[-1]; e, f = e and c > m, f and c < m
        D = [z if z is None else float(z[-1]) for z in atr] if isinstance(atr, tuple) else [float(stop * atr[-1]) or None, float(tgt * atr[-1]) or None]
        CUR[key] = (int(t[-1]), e, f, bool(xl[-1]), bool(xs[-1]), D[0], D[1], mb, bool(stop))
    return CUR[key]
class Later:                        # messages wait until the account is free again, so a slow Telegram cannot hold it
    def __init__(self): self.q = []
    def fire(self, x): self.q.append(x)
    def send(self, u):
        for x in self.q: u.fire(x)
def step(u, k, p, now):             # every 20 seconds: stops, targets, margin, then the bots
    A = OWN if k is None else live.SUBS.get(k, {}).get('tr')
    if not A or not p or not (A['pos'] or A['bots']): return
    real, u = u, Later()
    try: step1(u, A, p, now)
    finally: u.send(real)
def step1(u, A, p, now):
    with LK:
        p = p[1]
        for x in list(A['pos']):
            s = x['s']
            if x['sl'] and s * (p - x['sl']) <= 0: shut(u, A, x, p, now, 'حد ضرر')
            elif x['tp'] and s * (p - x['tp']) >= 0: shut(u, A, x, x['tp'], now, 'هدف')
        if A['pos'] and equity(A, p, now) < used(A, p) / 2:
            for x in list(A['pos']): shut(u, A, x, p, now, 'کم شدن موجودی')
            for b in A['bots']: b['on'] = 0
            live.store()
        for b in [b for b in A['bots'] if b['on']]:
            try: bt, el, es, xl, xs, sd, td, mb, stop = latest(b['st'], b['rule'], b['tf'], b['trend'])
            except Exception as e: b['err'] = str(e)[:80]; continue
            sec = lib.TF[b['tf']][0]
            if bt <= b['last']: continue
            b['last'] = bt; b.pop('err', None); x = next((x for x in A['pos'] if x.get('bot') == b['id']), None)
            if x:
                l = x['s'] > 0; why = 'شرط خروج' if (xl if l else xs) else 'پایان زمان' if mb and bt + sec - x['t'] >= mb * sec - 60 else 'نشانهٔ برعکس' if not stop and (es if l else el) else ''
                if why: shut(u, A, x, p, now, why); x = None
            if not x and el != es:
                s = 1 if el else -1; nm = title(b['st'], b['rule'])
                try: put(u, A, s, b['lot'], p, now, p - s * sd if sd else None, p + s * td if td else None, nm, b['id'], 'ربات «%s»، %s: شرط %s درست شد.' % (nm, live.PN[b['tf']], 'خرید' if s > 0 else 'فروش'))
                except ValueError as e: b['err'] = str(e); b['on'] = 0; u.fire('ربات «%s» ایستاد: %s' % (nm, e))
def act(j, u, k):                   # buttons on the page
    real, u = u, Later(); act1(j, u, k); u.send(real)
def act1(j, u, k):
    with LK:
        A = acc(k); c = j['k'][3:]; now = time.time(); q = live.price()
        if c == 'bot':
            st, rule, tf, lot, trend = spec(j)
            if len(A['bots']) >= 6: raise ValueError('حداکثر ۶ ربات؛ اول یکی را پاک کن')
            if any((b['st'], b['rule'], b['tf'], b['trend']) == (st, rule, tf, trend) for b in A['bots']): raise ValueError('این ربات را داری')
            A['id'] += 1; A['bots'].append({'id': A['id'], 'st': st, 'rule': rule, 'tf': tf, 'lot': lot, 'trend': trend, 'on': 1, 'last': latest(st, rule, tf, trend)[0], 't': int(now), 'n': 0, 'w': 0, 'pl': 0})
        elif c == 'onoff':
            for b in A['bots']:
                if b['id'] == j.get('id'):
                    b['on'] = 1 - b['on']; b.pop('err', None)
                    if b['on']: b['last'] = latest(b['st'], b['rule'], b['tf'], b['trend'])[0]
        elif c == 'del':
            if any(x.get('bot') == j.get('id') for x in A['pos']): raise ValueError('اول معاملهٔ باز این ربات را ببند')
            A['bots'][:] = [b for b in A['bots'] if b['id'] != j.get('id')]
        elif c == 'reset': b = live.num(j.get('bal', 10000), 100, 1e7); A.update(new(b))
        elif c in ('open', 'close'):
            if not q: raise ValueError('قیمت زنده نداریم؛ شاید بازار بسته است')
            p = q[1]
            if c == 'close':
                for x in [x for x in A['pos'] if x['id'] == j.get('id')]: shut(u, A, x, p, now, 'دستی')
            else:
                if len(A['pos']) >= 20: raise ValueError('حداکثر ۲۰ معاملهٔ باز')
                s = 1 if j.get('s') == 1 else -1; lot = round(live.num(j.get('lot'), .01, 100), 2); z = [live.num(j[n], .5, 1000) if j.get(n) not in (None, '', 0) else None for n in ('sl', 'tp')]
                put(u, A, s, lot, p, now, z[0] and p - s * z[0], z[1] and p + s * z[1], 'دستی')
        else: raise ValueError('bad input')
        live.store()
def view(k):
    with LK:
        A = acc(k); q = live.price(); now = time.time(); p = q[1] if q else live.MEM.get('p') or float(G['bars']('xauusd', 300)[1][-1, 3]); return {'p': p, 'live': bool(q), 'start': A['start'], 'cash': A['cash'], 'eq': round(equity(A, p, now), 2), 'used': round(used(A, p), 2), 'on': A['on'], 'half': round(half(p), 2), 'pos': [{**x, 'pl': round(pnl(x, p, now), 2)} for x in A['pos']], 'hist': A['hist'][:30], 'bots': [{**b, 'x': title(b['st'], b['rule'])} for b in A['bots']]}
# ---------- is the data complete? ----------
def audit1(s):                 # every weekday since the first bar: is it there, and is it whole?
    from dateutil.easter import easter
    t, a = G['base'](s); d = (t + 7200) // DAY; u, i, n = np.unique(d, return_index=True, return_counts=True); allw = np.arange(u[0], u[-1] + 1); allw = allw[(allw + 3) % 7 < 5]; D = pd.to_datetime(allw * DAY, unit='s'); ok = np.array([not ((x.month, x.day) in ((12, 25), (1, 1)) or (easter(x.year) - x.date()).days == 2) for x in D])
    miss = allw[ok & ~np.isin(allw, u)]; wk = (u + 3) % 7 < 5; y = np.asarray(pd.to_datetime(u * DAY, unit='s').year); Y = []
    my = np.asarray(pd.to_datetime(miss * DAY, unit='s').year) if len(miss) else np.zeros(0, int)
    for v in range(int(y[0]), int(y[-1]) + 1):
        m = n[(y == v) & wk]; med = np.median(m) if len(m) else 0; Y.append([v, int(len(m)), int((my == v).sum()), int((m < .5 * med).sum())])
    r = abs(np.diff(np.log(a[:, 3]))); g = np.diff(t); bad = int(((a[:, 1] < a[:, 2]) | (a <= 0).any(1) | (a[:, 1] < a[:, [0, 3]].max(1) * .99999) | (a[:, 2] > a[:, [0, 3]].min(1) * 1.00001)).sum())
    k = np.argsort(-r)[:3]; run = np.split(miss, np.flatnonzero(np.diff(miss) > 3) + 1) if len(miss) else []; L = max(run, key=len) if run else []
    return {'s': s, 'a': int(t[0]), 'b': int(t[-1]), 'days': int(wk.sum()), 'miss': int(len(miss)), 'need': int(ok.sum()), 'y': Y, 'bad': bad, 'gap': [int(L[0] * DAY), int(L[-1] * DAY), len(L)] if len(L) else None, 'jump': [[int(t[x + 1]), round(float(100 * r[x]), 1)] for x in k], 'm': [int(x * DAY) for x in miss[-12:]]}
AUD = {}
def warm():                         # checked in the background, gold first
    while True:
        day = int(time.time() // DAY)
        for s in ['xauusd'] + [x for x in G['SYMS'] if x != 'xauusd']:
            while s not in G['READY'] and s not in G['ERR']: time.sleep(3)
            if s in G['READY'] and AUD.get(s, (0,))[0] != day:
                try: AUD[s] = (day, audit1(s))
                except Exception as e: AUD[s] = (day, {'s': s, 'err': '%s: %s' % (type(e).__name__, str(e)[:80])})
                time.sleep(.5)
        G['trim'](); time.sleep(3600)
def audit(): return {'rows': [AUD[s][1] if s in AUD else {'s': s, 'wait': 1, 'err': G['ERR'].get(s)} for s in sorted(G['SYMS'], key=lambda s: (s != 'xauusd', s))]}
