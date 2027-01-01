# A library of well-known strategies, all tested the same way: decide at the close of a bar, trade at the next open, pay the costs
import threading, time
import numpy as np, pandas as pd
import live, strat
G = {}; DAY = 86400; LK = threading.Lock(); RES = {}; TF = {'15m': (900, 2003), '1h': (3600, 2003), '4h': (14400, 2003), 'D': (DAY, 2003)}; SWAP = 5 / 365 / 100 * 100      # % a day for keeping a long position
CAT = {'trend': 'روند', 'break': 'شکست', 'rev': 'برگشتی', 'candle': 'الگوی کندل', 'smc': 'پول هوشمند', 'time': 'زمانی'}
S = {  # name: (group, title, rule)
 'don20': ('trend', 'دانچیان ۲۰/۱۰', 'بسته شدن بالای سقف ۲۰ کندل: خرید. زیر کف ۱۰ کندل: خروج. فروش برعکس.'),
 'don55': ('trend', 'لاک‌پشت‌ها ۵۵/۲۰', 'شکست سقف ۵۵ کندل: خرید. زیر کف ۲۰ کندل: خروج. فروش برعکس.'),
 'ema921': ('trend', 'تقاطع EMA ۹ و ۲۱', 'میانگین تند از کند بالا زد: خرید. پایین زد: فروش.'),
 'ema2050': ('trend', 'تقاطع EMA ۲۰ و ۵۰', 'میانگین تند از کند بالا زد: خرید. پایین زد: فروش.'),
 'ema50200': ('trend', 'تقاطع طلایی ۵۰ و ۲۰۰', 'میانگین ۵۰ از ۲۰۰ بالا زد: خرید. پایین زد: فروش.'),
 'sma200': ('trend', 'بالای میانگین ۲۰۰', 'تا قیمت بالای میانگین ۲۰۰ است بخر و نگه دار. فروش ندارد.'),
 'tri': ('trend', 'سه میانگین ۱۰/۲۰/۵۰', 'هر سه میانگین مرتب رو به بالا: خرید. به هم خورد: خروج. فروش برعکس.'),
 'macd': ('trend', 'تقاطع MACD', 'خط MACD از سیگنال بالا زد: خرید. پایین زد: فروش.'),
 'macd0': ('trend', 'MACD بالای صفر', 'MACD مثبت شد: خرید. منفی شد: فروش.'),
 'super': ('trend', 'سوپرترند ۱۰ و ۳', 'سوپرترند سبز شد: خرید. قرمز شد: فروش.'),
 'sar': ('trend', 'پارابولیک SAR', 'نقطه‌ها زیر قیمت رفت: خرید. بالای قیمت رفت: فروش.'),
 'adx': ('trend', 'ADX و DI', 'ADX بالای ۲۵ و DI مثبت بیشتر: خرید. برعکسش فروش. ADX زیر ۲۰: خروج.'),
 'ichi': ('trend', 'ایچیموکو', 'قیمت بالای ابر و تنکان بالای کیجون: خرید. زیر کیجون: خروج. فروش برعکس.'),
 'mom': ('trend', 'مومنتوم ۶۰ کندل', 'قیمت از ۶۰ کندل پیش بالاتر است: خرید. پایین‌تر: فروش.'),
 'ha': ('trend', 'هیکن‌آشی', 'دو کندل هیکن‌آشی سبز پشت هم: خرید. دو قرمز: فروش.'),
 'kelt': ('break', 'شکست کانال کلتنر', 'بسته شدن بالای EMA ۲۰ + ۲ ATR: خرید. برگشت به میانگین: خروج. فروش برعکس.'),
 'bbsq': ('break', 'فشردگی بولینگر', 'باندها کم‌عرض‌ترین ۱۰۰ کندل شد و قیمت از باند بیرون زد: هم‌جهت وارد شو. میانهٔ باند: خروج.'),
 'nr7': ('break', 'کندل باریک NR7', 'بعد از باریک‌ترین کندل ۷ تای اخیر، شکست سقف یا کفش. حد ضرر ۱٫۵ و هدف ۳ ATR.'),
 'inside': ('break', 'اینساید بار', 'کندل داخل کندل قبلی ماند و بعد سقف مادر شکست: خرید. کف شکست: فروش. حد ضرر ۱٫۵ و هدف ۳ ATR.'),
 'rsi': ('rev', 'RSI ۳۰ و ۷۰', 'RSI زیر ۳۰: خرید. بالای ۷۰: فروش. در ۵۰ خروج. حد ضرر ۳ ATR.'),
 'rsi2': ('rev', 'RSI دو کندلی', 'بالای میانگین ۲۰۰ و RSI(2) زیر ۱۰: خرید. بالای میانگین ۵ کندل: خروج. فروش برعکس.'),
 'stoch': ('rev', 'استوکاستیک', 'زیر ۲۰ رو به بالا برگشت: خرید. بالای ۸۰ رو به پایین: فروش. در ۵۰ خروج. حد ضرر ۳ ATR.'),
 'bb': ('rev', 'برگشت بولینگر', 'زیر باند پایین: خرید. بالای باند بالا: فروش. در وسط خروج. حد ضرر ۳ ATR.'),
 'cci': ('rev', 'CCI ۱۰۰', 'CCI از زیر ۱۰۰- برگشت: خرید. از بالای ۱۰۰: فروش. در صفر خروج. حد ضرر ۳ ATR.'),
 'willr': ('rev', 'ویلیامز R', 'زیر ۹۰-: خرید. بالای ۱۰-: فروش. در ۵۰- خروج. حد ضرر ۳ ATR.'),
 'ibs': ('rev', 'بسته شدن نزدیک کف', 'کندل در ۲۰٪ پایین خودش بسته شد: خرید. در ۸۰٪ بالا: خروج. فروش ندارد.'),
 'down3': ('rev', 'سه کندل قرمز', 'سه کندل قرمز پشت هم بالای میانگین ۲۰۰: خرید. اولین کندل سبز: خروج. فروش برعکس.'),
 'engulf': ('candle', 'انگالفینگ', 'کندل سبز کل بدنهٔ قرمز قبلی را پوشاند: خرید. برعکس: فروش. حد ضرر ۱٫۵ و هدف ۳ ATR.'),
 'pin': ('candle', 'پین‌بار', 'سایهٔ پایین بلند در کف ۱۰ کندل: خرید. سایهٔ بالا در سقف: فروش. حد ضرر ۱٫۵ و هدف ۳ ATR.'),
 'star': ('candle', 'ستارهٔ صبح و عصر', 'قرمز بزرگ، کوچک، سبز بزرگ: خرید. برعکس: فروش. حد ضرر ۱٫۵ و هدف ۳ ATR.'),
 'fvg': ('smc', 'برگشت به FVG', 'بعد از شکاف سه‌کندلی، قیمت به شکاف برگشت و بالایش بسته شد: خرید. برعکس: فروش. حد ضرر ۱٫۵ و هدف ۳ ATR.'),
 'sweep': ('smc', 'جمع کردن نقدینگی', 'کف ۲۰ کندل را زد ولی بالایش بسته شد: خرید. برعکس در سقف: فروش. حد ضرر ۱٫۵ و هدف ۳ ATR.'),
 'bos': ('smc', 'شکست ساختار BOS', 'بسته شدن بالای آخرین سقف تأییدشده: خرید. زیر آخرین کف: فروش.'),
 'ob': ('smc', 'اوردر بلاک', 'آخرین کندل مخالف قبل از حرکت قوی؛ وقتی قیمت برگشت و از آن حمایت گرفت: هم‌جهت وارد شو. حد ضرر ۱٫۵ و هدف ۳ ATR.'),
 'asia': ('time', 'خرید در ساعت آسیا', 'هر شب ۲ صبح دبی بخر و ۱۱ صبح ببند. فقط تایم‌فریم ۱۵ دقیقه و ۱ ساعت.'),
 'london': ('time', 'شکست صبح لندن', 'اگر بین ۱۱ صبح تا ۸ شب دبی از محدودهٔ آسیا بیرون زد، هم‌جهت وارد شو و آخر روز ببند. فقط ۱۵ دقیقه و ۱ ساعت.'),
}
def sh(x, n=1): return np.r_[np.full(n, np.nan), x[:-n]]
def shb(x, n=1): return np.r_[np.zeros(n, bool), x[:-n]]
def signals(name, t, a):            # entry and exit decisions at each close; numbers use only that bar and earlier ones
    o, h, l, c = a.T; C, H, L = pd.Series(c), pd.Series(h), pd.Series(l); N = len(c); F = np.zeros(N, bool); em = lambda n: C.ewm(span=n, adjust=False).mean().to_numpy(); sm = lambda n: C.rolling(n).mean().to_numpy(); hi = lambda n: H.rolling(n).max().to_numpy(); lo = lambda n: L.rolling(n).min().to_numpy()
    w = lambda x, n=14: pd.Series(x).ewm(alpha=1 / n, adjust=False).mean().to_numpy(); tr = np.nanmax([h - l, abs(h - sh(c)), abs(l - sh(c))], axis=0); atr = w(tr); stop = tgt = 0; bars = 0
    flip = lambda u, d: (u & ~shb(u), d & ~shb(d), d, u)        # always in the market, turn when the side changes
    if name in ('don20', 'don55'): n, m = (20, 10) if name == 'don20' else (55, 20); r = c > sh(hi(n)), c < sh(lo(n)), c < sh(lo(m)), c > sh(hi(m))
    elif name in ('ema921', 'ema2050', 'ema50200'): n, m = {'ema921': (9, 21), 'ema2050': (20, 50), 'ema50200': (50, 200)}[name]; u = em(n) > em(m); r = flip(u, ~u)
    elif name == 'sma200': u = c > sm(200); r = u, F, ~u, F
    elif name == 'tri': x, y, z = em(10), em(20), em(50); u, d = (x > y) & (y > z), (x < y) & (y < z); r = u, d, ~u, ~d
    elif name in ('macd', 'macd0'): m = em(12) - em(26); u = m > (pd.Series(m).ewm(span=9, adjust=False).mean().to_numpy() if name == 'macd' else 0); r = flip(u, ~u)
    elif name == 'super':
        A = w(tr, 10); mid = (h + l) / 2; U, D = (mid + 3 * A).tolist(), (mid - 3 * A).tolist(); q = c.tolist(); s = np.ones(N, bool); up, dn, cur = U[0], D[0], True
        for i in range(1, N):
            dn = max(D[i], dn) if q[i - 1] > dn else D[i]; up = min(U[i], up) if q[i - 1] < up else U[i]
            if cur and q[i] < dn: cur = False
            elif not cur and q[i] > up: cur = True
            s[i] = cur
        r = flip(s, ~s)
    elif name == 'sar':
        hh, ll = h.tolist(), l.tolist(); s = np.ones(N, bool); cur, x, e, f = True, ll[0], hh[0], .02
        for i in range(1, N):
            x += f * (e - x)
            if cur:
                x = min(x, ll[i - 1], ll[max(0, i - 2)])
                if ll[i] < x: cur, x, e, f = False, e, ll[i], .02
                elif hh[i] > e: e = hh[i]; f = min(.2, f + .02)
            else:
                x = max(x, hh[i - 1], hh[max(0, i - 2)])
                if hh[i] > x: cur, x, e, f = True, e, hh[i], .02
                elif ll[i] < e: e = ll[i]; f = min(.2, f + .02)
            s[i] = cur
        r = flip(s, ~s)
    elif name == 'adx':
        u, d = h - sh(h), sh(l) - l; p, m = w(np.where((u > d) & (u > 0), u, 0)) / atr, w(np.where((d > u) & (d > 0), d, 0)) / atr; x = w(np.nan_to_num(100 * abs(p - m) / np.where(p + m > 0, p + m, np.nan))); r = (x > 25) & (p > m), (x > 25) & (m > p), (x < 20) | (m > p), (x < 20) | (p > m)
    elif name == 'ichi':
        te, ki = (hi(9) + lo(9)) / 2, (hi(26) + lo(26)) / 2; sa, sb = sh((te + ki) / 2, 26), sh((hi(52) + lo(52)) / 2, 26); r = (c > np.maximum(sa, sb)) & (te > ki), (c < np.minimum(sa, sb)) & (te < ki), c < ki, c > ki
    elif name == 'mom': u = c > sh(c, 60); r = flip(u, ~u)
    elif name == 'ha':
        x = (o + h + l + c) / 4; y = pd.Series(np.r_[(o[0] + c[0]) / 2, x[:-1]]).ewm(alpha=.5, adjust=False).mean().to_numpy(); u = x > y; r = flip(u & shb(u), ~u & ~shb(u))
    elif name == 'kelt': e = em(20); r = c > e + 2 * atr, c < e - 2 * atr, c < e, c > e
    elif name in ('bbsq', 'bb'):
        m, sd = sm(20), C.rolling(20).std().to_numpy()
        if name == 'bb': r = c < m - 2 * sd, c > m + 2 * sd, c > m, c < m; stop = 3
        else: W = sd / m; q = pd.Series(shb(W <= pd.Series(W).rolling(100).min().to_numpy() * 1.05)).rolling(6, min_periods=1).max().to_numpy() > 0; r = q & (c > m + 2 * sd), q & (c < m - 2 * sd), c < m, c > m
    elif name == 'nr7': g = h - l; q = shb(g <= pd.Series(g).rolling(7).min().to_numpy()); r = q & (c > sh(h)), q & (c < sh(l)), F, F; stop, tgt = 1.5, 3
    elif name == 'inside': q = shb((h < sh(h)) & (l > sh(l))); r = q & (c > sh(h, 2)), q & (c < sh(l, 2)), F, F; stop, tgt = 1.5, 3
    elif name == 'rsi': x = live.rsi(c); r = x < 30, x > 70, x > 50, x < 50; stop = 3
    elif name == 'rsi2': x, y, z = live.rsi(c, 2), sm(200), sm(5); r = (c > y) & (x < 10), (c < y) & (x > 90), c > z, c < z
    elif name == 'stoch': k = pd.Series(100 * (c - lo(14)) / np.where(hi(14) > lo(14), hi(14) - lo(14), np.nan)).rolling(3).mean().to_numpy(); r = (k > 20) & (sh(k) <= 20), (k < 80) & (sh(k) >= 80), k > 50, k < 50; stop = 3
    elif name == 'cci': p = (h + l + c) / 3; P = pd.Series(p); m = P.rolling(20).mean().to_numpy(); V = np.lib.stride_tricks.sliding_window_view(p, 20); md = np.r_[np.full(19, np.nan), np.abs(V - V.mean(1, keepdims=True)).mean(1)]; x = (p - m) / (.015 * np.where(md > 0, md, np.nan)); r = (x > -100) & (sh(x) <= -100), (x < 100) & (sh(x) >= 100), x > 0, x < 0; stop = 3
    elif name == 'willr': x = 100 * (c - hi(14)) / np.where(hi(14) > lo(14), hi(14) - lo(14), np.nan); r = x < -90, x > -10, x > -50, x < -50; stop = 3
    elif name == 'ibs': x = (c - l) / np.where(h > l, h - l, np.nan); r = x < .2, F, x > .8, F
    elif name == 'down3': y = sm(200); g = c > o; r = ~g & shb(~g) & shb(~g, 2) & (c > y), g & shb(g) & shb(g, 2) & (c < y), g, ~g
    elif name == 'engulf': po, pc, b = sh(o), sh(c), abs(c - o); r = (pc < po) & (c > o) & (c >= po) & (o <= pc) & (b > .5 * atr), (pc > po) & (c < o) & (c <= po) & (o >= pc) & (b > .5 * atr), F, F; stop, tgt = 1.5, 3
    elif name == 'pin': g = np.where(h > l, h - l, np.nan); dn, up = (np.minimum(o, c) - l) / g, (h - np.maximum(o, c)) / g; r = (dn > .6) & (l <= lo(10)) & (g > .8 * atr), (up > .6) & (h >= hi(10)) & (g > .8 * atr), F, F; stop, tgt = 1.5, 3
    elif name == 'star': b = c - o; B = .7 * atr; r = (sh(b, 2) < -B) & (abs(sh(b)) < .4 * atr) & (b > B), (sh(b, 2) > B) & (abs(sh(b)) < .4 * atr) & (b < -B), F, F; stop, tgt = 1.5, 3
    elif name in ('fvg', 'ob'):
        el, es = F.copy(), F.copy(); oo, hh, ll, cc, aa = (x.tolist() for x in (o, h, l, c, atr)); ZB, ZS = [], []          # open zones: (low, high, born)
        for i in range(3, N):
            for Z, e, s in ((ZB, el, 1), (ZS, es, -1)):
                for z in Z[:]:
                    if i - z[2] > 50 or (cc[i] < z[0] if s > 0 else cc[i] > z[1]): Z.remove(z)
                    elif (ll[i] <= z[1] and cc[i] > z[1]) if s > 0 else (hh[i] >= z[0] and cc[i] < z[0]): e[i] = True; Z.remove(z)
            if name == 'fvg':
                if ll[i] - hh[i - 2] > .3 * aa[i]: ZB.append((hh[i - 2], ll[i], i))
                if ll[i - 2] - hh[i] > .3 * aa[i]: ZS.append((hh[i], ll[i - 2], i))
            elif cc[i] - oo[i] > 1.5 * aa[i - 1]:
                k = next((k for k in range(i - 1, i - 4, -1) if cc[k] < oo[k]), None)
                if k is not None: ZB.append((ll[k], hh[k], i))
            elif oo[i] - cc[i] > 1.5 * aa[i - 1]:
                k = next((k for k in range(i - 1, i - 4, -1) if cc[k] > oo[k]), None)
                if k is not None: ZS.append((ll[k], hh[k], i))
            del ZB[:-8], ZS[:-8]
        r = el, es, F, F; stop, tgt = 1.5, 3
    elif name == 'sweep': x, y = sh(hi(20)), sh(lo(20)); r = (l < y) & (c > y), (h > x) & (c < x), F, F; stop, tgt = 1.5, 3
    elif name == 'bos':             # a swing is known only three bars later
        sH = pd.Series(np.where(sh(h, 3) >= hi(7), sh(h, 3), np.nan)).ffill().to_numpy(); sL = pd.Series(np.where(sh(l, 3) <= lo(7), sh(l, 3), np.nan)).ffill().to_numpy(); u, d = c > sH, c < sL; r = u, d, d, u
    elif name in ('asia', 'london'):
        step = int(np.median(np.diff(t[-500:]))); E = (t + step) % DAY // 60                          # minute of the day (UTC) when the bar closes
        if name == 'asia': r = E == 22 * 60, F, E == 7 * 60, F; bars = 12 * 3600 // step
        else:
            d = (t + 7200) // DAY; am = (E > 0) & (E <= 7 * 60); X = pd.DataFrame({'d': d, 'h': np.where(am, h, np.nan), 'l': np.where(am, l, np.nan)}).groupby('d'); HH, LL = X.h.cummax().ffill().to_numpy(), X.l.cummin().ffill().to_numpy(); HH = pd.Series(HH).groupby(d).ffill().to_numpy(); LL = pd.Series(LL).groupby(d).ffill().to_numpy()
            on = (E > 7 * 60) & (E <= 16 * 60); u, v = on & (c > HH), on & (c < LL); k = pd.Series((u | v).astype(int)).groupby(d).cumsum().to_numpy(); off = (E >= 20 * 60 + 45) | (E == 0); r = u & (k == 1), v & (k == 1), off, off
        bars = bars or DAY // step
    return [np.nan_to_num(np.asarray(x, float)).astype(bool) for x in r], stop, tgt, bars, atr
def walk(t, a, sg, trend, i0):      # one position at a time
    (el, es, xl, xs), stop, tgt, mb, atr = sg
    if trend: e = pd.Series(a[:, 3]).ewm(span=200, adjust=False).mean().to_numpy(); el, es = el & (a[:, 3] > e), es & (a[:, 3] < e)
    O, H, L, C = (x.tolist() for x in a.T); N = len(t); R = []; go = np.flatnonzero(el | es); i = max(i0, 210); pos = None; SD, TD = atr if isinstance(atr, tuple) else (stop * atr if stop else None, tgt * atr if tgt else None); stop = SD is not None; tgt = TD is not None; XL, XS = xl.tolist(), xs.tolist()
    while True:
        k = int(np.searchsorted(go, i))
        if k >= len(go) or go[k] >= N - 1: break
        i = int(go[k]); s = 1 if el[i] else -1; e = i + 1; f = O[e]; sl = f - s * SD[i] if stop else None; tp = f + s * TD[i] if tgt else None; x = None; j = e
        while j < N:
            if sl is not None and (L[j] <= sl if s > 0 else H[j] >= sl): x = (min(sl, O[j]) if s > 0 else max(sl, O[j])); end = j; nxt = j; break      # a bar that touches both counts as a loss
            if tp is not None and (H[j] >= tp if s > 0 else L[j] <= tp): x = (max(tp, O[j]) if s > 0 else min(tp, O[j])); end = j; nxt = j; break
            if (XL if s > 0 else XS)[j] or (mb and j - e + 1 >= mb) or (not stop and (es if s > 0 else el)[j]):
                if j + 1 < N: x = O[j + 1]; end = j + 1; nxt = j; break
                x = None; break
            j += 1
        if x is None: pos = (e, s, f, sl, tp); break
        R.append((e, end, s, 100 * s * (x / f - 1))); i = max(nxt, i + 1)
    return R, pos
def measure(t, a, R, pos, y0, i0):
    f = lambda v, d=4: round(float(v), d)
    if len(R) < 5: return {'n': len(R), 'pos': None}
    E = np.array([r[0] for r in R]); X = np.array([r[1] for r in R]); s = np.array([r[2] for r in R]); g = np.array([r[3] for r in R]); y = np.asarray(pd.to_datetime(t[E], unit='s').year); held = (t[X] - t[E]) / DAY; cost = np.array([strat.SPREAD.get(v, 1.5) for v in y]) * .015 + np.where(s > 0, held * SWAP, 0); r = g - cost
    dr = 100 * np.log(a[-1, 3] / a[i0, 3]) / ((t[-1] - t[i0]) / DAY); e = r - s * held * dr         # what is left after the general rise of gold
    q = np.r_[0, np.cumsum(r)]; m = len(r) // 2; W, Z = r[r > 0].sum(), -r[r < 0].sum(); nw = t[E] >= strat.NEW; yr = (t[-1] - t[i0]) / DAY / 365.25
    return {'n': len(r), 'win': f((r > 0).mean()), 'avg': f(r.mean()), 'gross': f(g.sum(), 1), 'tot': f(r.sum(), 1), 'yr': f(r.sum() / yr, 1), 'pf': f(W / Z, 2) if Z else None, 'dd': f((np.maximum.accumulate(q) - q).max(), 1), 't': f(r.mean() / (r.std() or 1) * len(r) ** .5, 2), 'te': f(e.mean() / (e.std() or 1) * len(e) ** .5, 2), 'h': [f(r[:m].sum(), 1), f(r[m:].sum(), 1)], 'eh': [f(e[:m].mean()), f(e[m:].mean())], 'held': f(np.median(held), 2), 'ls': [[int((s == k).sum()), f(r[s == k].sum(), 1)] for k in (1, -1)], 'y0': y0, 'new': [int(nw.sum()), f(r[nw].sum(), 2)], 'y': [[int(k), f(r[y == k].sum(), 1)] for k in sorted(set(y))], 'last': [[int(t[R[i][0]]), int(t[R[i][1]]), R[i][2], f(r[i], 2)] for i in range(len(R) - 1, max(-1, len(R) - 9), -1)], 'pos': pos and [int(t[pos[0]]), pos[1], f(pos[2], 2), pos[3] and f(pos[3], 2), pos[4] and f(pos[4], 2)]}
def table(tf, trend):               # every strategy on one timeframe; computed once a day
    sec, y0 = TF[tf]; key = (tf, trend, int(time.time() // DAY))
    with LK:
        if key in RES: return RES[key]
        t, a = G['bars']('xauusd', sec); i0 = int(np.searchsorted(t, int(pd.Timestamp(y0, 1, 1).timestamp()))); b = max(0, i0 - 400); t, a = t[b:], a[b:]; i0 -= b; w = t + sec - 7200 * (sec == DAY) <= time.time(); t, a = t[w], a[w]; out = []
        for n, (g, ti, ru) in S.items():
            if g == 'time' and sec > 3600: continue
            try: R, pos = walk(t, a, signals(n, t, a), trend, i0); out.append({'k': n, 'g': g, 'x': ti, 'r': ru, **measure(t, a, R, pos, y0, i0)})
            except Exception as e: out.append({'k': n, 'g': g, 'x': ti, 'r': ru, 'n': 0, 'err': type(e).__name__}); print('STRAT', n, tf, type(e).__name__, str(e)[:90], flush=True)
        for k in [k for k in RES if k[2] != key[2]]: RES.pop(k)
        RES[key] = {'rows': out, 'cat': CAT, 'hold': round(float(100 * (a[-1, 3] / a[i0, 3] - 1)), 0), 'y0': y0, 'end': int(t[-1])}; return RES[key]
NOW = {}
def current(name, tf):              # the last closed bar: is there a fresh entry or exit?
    sec = TF[tf][0]; t, a = live.tip(*G['bars']('xauusd', sec), sec) if sec < DAY else live.cut(*live.tip(*G['bars']('xauusd', 3600), 3600), 'D')[0:3:2]; t, a = t[-2500:], a[-2500:]; w = t + sec <= time.time() if sec < DAY else t + DAY <= time.time(); t, a = t[w], a[w]; key = (name, tf, int(t[-1]))
    if key not in NOW:
        if len(NOW) > 400: NOW.clear()
        u = np.r_[t, t[-1] + sec]; z = np.vstack([a, [a[-1, 3]] * 4]); R, pos = walk(u, z, signals(name, u, z), False, 300)      # the added bar stands for the next open
        last = len(u) - 1; ev = None
        if pos and pos[0] == last: ev = ('in', pos[1], pos[2], pos[3], pos[4])
        elif R and R[-1][1] == last: ev = ('out', R[-1][2], float(z[-1, 0]), R[-1][3], None)
        NOW[key] = (int(t[-1]), ev)
    return NOW[key]
def alerts(u):
    for x in [x for x in u.a if x['k'] == 'sig']:
        b, ev = current(x['st'], x['tf'])
        if b <= x['last']: continue
        x['last'] = b
        if not ev or time.time() - b > TF[x['tf']][0] + 5400: continue
        side = 'خرید' if ev[1] > 0 else 'فروش'; n = S[x['st']][1]; tn = live.PN.get(x['tf'], x['tf'])
        u.fire('%s (%s): نشانهٔ %s در حدود %.2f%s\nاین فقط قانون استراتژی است، نه پیشنهاد معامله.' % (n, tn, side, ev[2], '، حد ضرر %.2f' % ev[3] + ('، هدف %.2f' % ev[4] if ev[4] else '') if ev[3] else '') if ev[0] == 'in' else '%s (%s): خروج از %s در حدود %.2f، نتیجه پیش از هزینه %+.2f%%' % (n, tn, side, ev[2], ev[3]))
def warm():
    while len(G['READY']) < len(G['SYMS']) and len(G['READY']) + len(G['ERR']) < len(G['SYMS']): time.sleep(5)
    while True:
        for tf in ('4h', 'D', '1h', '15m'):
            try: table(tf, False)
            except Exception as e: print('STRAT', tf, type(e).__name__, str(e)[:90], flush=True)
            time.sleep(2)
        G['trim'](); time.sleep(3600)
