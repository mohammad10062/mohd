# Hokm in 3D: names, finding an opponent, rooms, robots, and the voices.  Standard library only
import hashlib, json, os, queue, random, re, secrets, sys, threading, time, unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import game
from lines import LINES, NAMES
STATE = os.environ.get('STATE_DIRECTORY') or os.environ.get('HK_STATE') or '/tmp/hk-state'; os.makedirs(STATE + '/n', exist_ok=True); VOICE = HERE + '/voice'
CV = threading.Condition(threading.RLock()); U = {}; T = {}; ROOMS = {}; CODES = {}; WAIT = []; DIRTY = [0]      # people, secret -> id, games, room codes, people looking for an opponent
VC = threading.Condition(); PK = 1604; SK = 6; COL = 6; LIMIT = 28; GONE = 60
def dig(t): return hashlib.sha256(t.encode()).hexdigest()
def tg(j): return j.get('target') if j.get('target') in (3, 5, 7) else 3
def clean(n): n = unicodedata.normalize('NFC', str(n or '')).replace('ي', 'ی').replace('ك', 'ک'); n = re.sub(r'[^\w \u200c-]', '', n); return re.sub(r'\s+', ' ', n).strip(' _-\u200c')[:14]
def flat(n): return re.sub(r'[\s_\u200c-]', '', n).casefold()
def load():
    try:
        for k, v in json.load(open(STATE + '/users.json')).items(): U[k] = {**v, 'box': [], 'seq': 0, 'seen': 0, 'room': None}; T[v['t']] = k
    except Exception: pass
def saver():
    while True:
        time.sleep(5)
        if DIRTY[0]:
            with CV: DIRTY[0] = 0; d = {k: {x: v[x] for x in ('t', 'name', 'sk', 'col', 'w', 'g', 'last')} for k, v in U.items()}
            p = STATE + '/users.json'; json.dump(d, open(p + '.tmp', 'w'), ensure_ascii=False); os.replace(p + '.tmp', p)
def put(k, m):                        # a message for one person; they collect it with a long poll
    u = U.get(k)
    if u: u['seq'] += 1; u['box'].append((u['seq'], m)); del u['box'][:-80]; CV.notify_all()
def on(u): return time.time() - u['seen'] < 35
def pub(k): u = U[k]; return {'id': k, 'name': u['name'], 'sk': u['sk'], 'col': u['col'], 'w': u['w'], 'g': u['g'], 'v': int(os.path.exists('%s/n/%s-hi.%s' % (STATE, k, EXT[0]))) if EXT else 0}
def lobby(k):
    O = [{**pub(x), 'busy': bool(u['room'])} for x, u in U.items() if x != k and on(u)]; O.sort(key=lambda x: (x['busy'], -x['w'])); top = sorted((u for u in U.values() if u['w']), key=lambda u: (-u['w'], u['g']))[:10]
    return {'me': pub(k), 'on': O[:40], 'top': [[u['name'], u['w'], u['g'], u['sk'], u['col']] for u in top], 'wait': k in WAIT, 'n': len(O) + 1}
def out(k):                           # stop looking for somebody
    if k in WAIT: WAIT.remove(k)
    for c in [c for c, v in CODES.items() if v[0] == k]: CODES.pop(c)
BOTS = ('مش ربات', 'آهن‌قلی', 'ربات زرنگ', 'پیچ‌علی', 'خان‌ربات', 'فنرخانم')
def start(a, b, kind, target=3):      # net: against each other, each with a robot partner; coop: together against two robots; bot: alone
    for k in {a, b} - {None}: out(k); quit_(k)
    r = secrets.token_hex(6); W = [a, b, None, None] if kind == 'net' else [a, None, b, None]; g = game.Game([i for i, x in enumerate(W) if x], target); N = random.sample(BOTS, 4); P = []
    for i, k in enumerate(W): P.append({**pub(k), 'bot': 0} if k else {'id': '', 'name': N[i], 'sk': 2, 'col': 0, 'w': 0, 'g': 0, 'v': 0, 'bot': 1})
    free = [s for s in range(SK) if s not in [p['sk'] for p in P if not p['bot']]]; random.shuffle(free); used = set()
    for p in P:                        # everybody at the table looks different
        if p['bot']: p['sk'] = free.pop()
        elif p['sk'] in used: p['sk'] = free.pop()
        used.add(p['sk'])
    used = set()
    for p in P:
        while p['col'] in used: p['col'] = (p['col'] + 1) % COL
        used.add(p['col'])
    R = ROOMS[r] = {'g': g, 'kind': kind, 'who': W, 'two': [a, b], 'P': P, 'due': 0, 'act': 0, 'again': set(), 'over': 0, 't': time.time(), 'nag': 0, 'vox': [False, False]}; E = g.first(); now = time.time(); s = game.seconds(E) + 1.5; R['due'] = now + s + LIMIT; R['act'] = now + s + 1.2
    for k in {a, b} - {None}: U[k]['room'] = r; put(k, {**snap(r, k), 'E': E})
    return R
def side(R, k): return R['two'].index(k) if k in R['two'] else None      # first or second person
def seat(R, k): return R['who'].index(k)
def snap(r, k): R = ROOMS[r]; q = seat(R, k); return {'t': 'start', 'room': r, 'kind': R['kind'], 'P': R['P'], 'you': q, 'mate': next((R['who'].index(x) for x in R['two'] if x and x != k), None), 'vox': R['vox'], 's': R['g'].view(q), 'left': max(0, R['due'] - time.time()), 'limit': LIMIT}
def tell(R, m, view=False):
    for k in {x for x in R['who'] if x}: put(k, {**m, 's': R['g'].view(seat(R, k))} if view else m)
def play(R, E):
    g = R['g']; s = game.seconds(E); now = time.time(); R['due'] = now + s + (LIMIT if g.phase != 'next' else 3.2); R['act'] = now + s + random.uniform(.55, 1.5) + (1.3 if g.phase == 'trump' else 0); R['nag'] = 0
    if g.win is not None: R['over'] = now; score(R, g.win)
    tell(R, {'t': 'ev', 'E': E, 'left': s + LIMIT}, True)
def score(R, w):
    if R['kind'] == 'net':
        for i, k in enumerate(R['two']): U[k]['g'] += 1; U[k]['w'] += i == w
        DIRTY[0] = 1
def quit_(k):                         # leave a game: the opponent wins; a partner goes on with a robot
    r = U[k]['room']; U[k]['room'] = None; R = ROOMS.get(r)
    if not R: return
    o = next((x for x in R['two'] if x and x != k), None); here = o and U[o]['room'] == r
    if here and R['kind'] == 'net' and not R['over']: R['over'] = time.time(); R['g'].win = side(R, o); score(R, R['g'].win); put(o, {'t': 'left', 's': R['g'].view(seat(R, o))})
    elif here and R['kind'] == 'coop' and not R['over']: i = seat(R, k); R['who'][i] = None; R['two'] = [o, None]; R['g'].human.discard(i); R['P'][i] = {**R['P'][i], 'id': '', 'bot': 1, 'name': random.choice(BOTS)}; R['act'] = time.time() + 2; put(o, {'t': 'gone', 'P': R['P']})
    elif here: put(o, {'t': 'bye'})
    if not here: ROOMS.pop(r, None)
def do(k, j):
    u = U[k]; a = j.get('a'); now = time.time(); q = u.setdefault('rate', []); q[:] = [t for t in q if t > now - 5]; q.append(now)
    if len(q) > 25: raise ValueError('کمی آرام‌تر')
    R = ROOMS.get(u['room']) if u['room'] else None
    if a == 'quick':
        out(k); o = next((x for x in WAIT if x != k and on(U[x]) and not U[x]['room']), None)
        if o: start(o, k, 'net', 3)
        else: WAIT.append(k)
    elif a == 'stop': out(k)
    elif a == 'bot': start(k, None, a, tg(j))
    elif a == 'code':                 # a link for a friend
        out(k); c = ''.join(secrets.choice('23456789ABCDEFGHJKMNPQRSTUVWXYZ') for _ in range(5)); CODES[c] = (k, now, 'coop' if j.get('coop') else 'net', tg(j)); return {'code': c}
    elif a == 'join':
        c = str(j.get('code', '')).upper(); o = CODES.get(c)
        if not o or not on(U[o[0]]): raise ValueError('این دعوت دیگر باز نیست؛ از دوستت لینک تازه بگیر')
        if o[0] == k: raise ValueError('این لینک خودت است؛ برای دوستت بفرست')
        start(o[0], k, o[2], o[3])
    elif a == 'invite':
        o = U.get(j.get('id'))
        if not o or not on(o): raise ValueError('الان آنلاین نیست')
        if o['room']: raise ValueError('الان وسط بازی است')
        if now - u.get('inv', {}).get(j['id'], 0) < 8: raise ValueError('دعوت رفت؛ کمی صبر کن')
        u.setdefault('inv', {})[j['id']] = now; u['ik'] = ('coop' if j.get('coop') else 'net', tg(j)); put(j['id'], {'t': 'invite', 'from': pub(k), 'coop': int(u['ik'][0] == 'coop')})
    elif a == 'yes':
        o = U.get(j.get('id'))
        if not o or not on(o) or o['room'] or now - o.get('inv', {}).get(k, 0) > 60: raise ValueError('این دعوت تمام شده')
        start(j['id'], k, *o.get('ik', ('net', 3)))
    elif a == 'no':
        if now - (U.get(j.get('id')) or {}).get('inv', {}).get(k, 0) < 60: put(j['id'], {'t': 'no', 'name': u['name']})
    elif a == 'leave': quit_(k)
    elif R and a in ('trump', 'play'):
        g = R['g']; p = seat(R, k)
        if j.get('n') != g.n: return {}                         # a tap that was sent twice
        play(R, g.choose(p, j.get('s')) if a == 'trump' else g.play(p, j.get('c'), j.get('slam')))
    elif R and a == 'throw':
        if now - u.get('th', 0) < 1.8: return {}
        u['th'] = now; x, to, p = str(j.get('k')), j.get('to'), seat(R, k)
        if x not in ('tomato', 'slipper', 'rose', 'water') or to not in (0, 1, 2, 3) or to == p: raise ValueError('bad input')
        E = [{'e': 'throw', 'p': p, 'to': to, 'k': x}] + ([R['g'].say(p, 'th_' + x)] if random.random() < .55 else []); tell(R, {'t': 'ev', 'E': E, 'live': 1})
        if R['who'][to] is None and random.random() < .45: R.setdefault('back', []).append((now + 2.4, to, p))      # robots throw things back
    elif R and a == 'taunt':
        if now - u.get('tt', 0) < 1.5: return {}
        u['tt'] = now; x = str(j.get('k'))
        if x not in ('t1', 't2', 't3', 't4', 't5', 't6', 't7', 't8', 'e1', 'e2', 'e3', 'e4', 'e5', 'e6'): raise ValueError('bad input')
        p = seat(R, k); tell(R, {'t': 'ev', 'E': [{'e': 'say', 'p': p, 'k': x, 'i': 0}], 'live': 1})
    elif R and a == 'vox' and R['two'][1]:      # the headset button; speech passes only while both are on
        i = side(R, k); v = bool(j.get('on')); old, R['vox'][i] = R['vox'][i], v; u['vq'] = []
        if v != old: put(R['two'][1 - i], {'t': 'vox', 'on': v})
    elif R and a == 'again' and R['over']:
        if not R['two'][1]: start(k, None, 'bot', R['g'].target)
        else:
            R['again'].add(k)
            if len(R['again']) == 2: start(*R['two'], R['kind'], R['g'].target)
            else: put(next(x for x in R['two'] if x != k), {'t': 'rematch'})
    else: raise ValueError('bad input')
    return {}
def ticker():
    while True:
        time.sleep(.25); now = time.time()
        with CV:
            for r, R in list(ROOMS.items()):
                try:
                    g = R['g']
                    if R['over']:
                        if now - R['over'] > 600: [quit_(x) for x in {x for x in R['who'] if x} if U[x]['room'] == r]; ROOMS.pop(r, None)
                        continue
                    for b in [b for b in R.get('back', []) if b[0] < now]: R['back'].remove(b); tell(R, {'t': 'ev', 'E': [{'e': 'throw', 'p': b[1], 'to': b[2], 'k': random.choice(('tomato', 'slipper', 'water'))}], 'live': 1})
                    away = [x for x in {x for x in R['who'] if x} if now - U[x]['seen'] > GONE]
                    if away: quit_(away[0]); continue
                    k = R['who'][g.turn]
                    if g.phase == 'next':
                        if now > R['due']: play(R, g.deal())
                    elif (k is None and now > R['act']) or now > R['due']: play(R, g.choose(g.turn, g.suit(g.turn)) if g.phase == 'trump' else g.play(g.turn, g.brain(g.turn)))      # robots, and people who are too slow
                    elif k and R['due'] - now < LIMIT - 13 and not R['nag']: R['nag'] = 1; tell(R, {'t': 'ev', 'E': [g.say((g.turn + random.choice((1, 3))) % 4, 'pick' if g.phase == 'trump' else 'slow')], 'live': 1})
                except Exception as e: print('ROOM', type(e).__name__, str(e)[:100], flush=True); ROOMS.pop(r, None)
            for k in [k for k in WAIT if not on(U[k])]: out(k)
            for c in [c for c, v in CODES.items() if now - v[1] > 3600]: CODES.pop(c)
def hello(j):
    n = clean(j.get('name')); t = str(j.get('token') or ''); k = T.get(dig(t)) if re.fullmatch('[0-9a-f]{32}', t) else None; now = time.time()
    if k and not n: u = U[k]; u['seen'] = now; return {'token': t, **lobby(k), 'room': snap(u['room'], k) if u['room'] in ROOMS else None, 'seq': u['seq']}
    if len(flat(n)) < 2: raise ValueError('اسمت را بنویس؛ دست‌کم ۲ حرف')
    o = next((x for x, u in U.items() if x != k and flat(u['name']) == flat(n)), None)
    if o: 
        if U[o]['g'] or on(U[o]) or now - U[o]['last'] < 86400: raise ValueError('این اسم را یکی گرفته؛ یک چیز دیگر بنویس')
        T.pop(U[o]['t'], None); U.pop(o)
    if not k:
        if len(U) >= 20000: raise ValueError('سرور پر است')
        t = secrets.token_hex(16); k = secrets.token_hex(5); U[k] = {'t': dig(t), 'name': '', 'w': 0, 'g': 0, 'box': [], 'seq': 0, 'seen': now, 'room': None, 'sk': 0, 'col': 0}; T[dig(t)] = k
    u = U[k]; new = u['name'] != n; u.update(name=n, sk=int(j.get('sk', 0)) % SK, col=int(j.get('col', 0)) % COL, seen=now, last=int(now)); DIRTY[0] = 1
    if new: 
        for x in NAMES:
            try: os.remove('%s/n/%s-%s.%s' % (STATE, k, x, EXT[0] if EXT else 'wav'))
            except OSError: pass
        if Q and re.search('[\u0621-\u06cc]{2}', n) and Q.qsize() < 200: Q.put((k, n))
    return {'token': t, **lobby(k), 'room': snap(u['room'], k) if u['room'] in ROOMS else None, 'seq': u['seq']}
# ---------- voices: a natural Persian voice says the names when it is installed on this server ----------
EXT = []; Q = None
def voices():
    global Q
    try:
        from voice import speak
        from piper import PiperVoice
        import glob
        V = PiperVoice.load(sorted(glob.glob(os.environ.get('MP_TTS', '/opt/marpelle-tts') + '/fa_IR-*.onnx'))[0])
    except Exception as e: print('SEDA ESM: NIST', type(e).__name__, flush=True); return
    EXT.append('wav'); Q = queue.Queue(); print('SEDA ESM: OK', flush=True)
    for k, u in list(U.items()):
        if time.time() - u.get('last', 0) < 30 * 86400 and re.search('[\u0621-\u06cc]{2}', u['name']) and not os.path.exists('%s/n/%s-hi.wav' % (STATE, k)): Q.put((k, u['name']))
    while True:
        k, n = Q.get()
        for x, s in NAMES.items():
            try:
                p = '%s/n/%s-%s.wav' % (STATE, k, x)
                speak(V, s % n, p)
            except Exception as e: print('SEDA', type(e).__name__, str(e)[:80], flush=True)
FILES = {}
TYPES = {'html': 'text/html; charset=utf-8', 'js': 'text/javascript; charset=utf-8', 'mp3': 'audio/mpeg', 'wav': 'audio/wav', 'json': 'application/json', 'png': 'image/png'}
class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'; timeout = 60
    def log_message(self, *a): pass
    def out(self, code, body, ct='application/json', cache='no-store', gz=False):
        self.send_response(code); self.send_header('Content-Type', ct); self.send_header('Content-Length', str(len(body))); self.send_header('Cache-Control', cache); self.send_header('X-Content-Type-Options', 'nosniff')
        if gz: self.send_header('Content-Encoding', 'gzip')
        self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        p = self.path.split('?')[0]; m = re.search(r'/v/n/([0-9a-f]{10})-(hi|turn|eaten|won)$', p)
        try:
            if m: return self.out(200, open('%s/n/%s-%s.wav' % (STATE, m[1], m[2]), 'rb').read(), 'audio/wav', 'public, max-age=3600')
            n = p.rsplit('/', 1)[-1] or 'index.html'; d = VOICE if '/v/' in p else HERE + '/www'
            if not re.fullmatch(r'[\w-]+\.(html|js|mp3|wav|json|png)', n): raise FileNotFoundError
            import gzip
            f = d + '/' + n; t = os.path.getmtime(f); e = n.rsplit('.', 1)[1]; txt = e in ('html', 'js', 'json')
            if FILES.get(f, (0,))[0] != t: b = open(f, 'rb').read(); FILES[f] = (t, gzip.compress(b, 9) if txt else b)
            self.out(200, FILES[f][1], TYPES[e], 'no-cache' if txt else 'public, max-age=86400', txt)
        except (FileNotFoundError, IsADirectoryError): self.out(404, b'{}')
    def speech(self, p, raw):         # vs: my packets for the other one, vr: wait for theirs.  Kept in memory for a moment only
        with CV: k = T.get(dig(self.headers.get('X-T', ''))); u = U.get(k); R = ROOMS.get(u['room']) if u and u['room'] else None; i = side(R, k) if R and R['two'][1] else None
        if i is None: return 409, b''
        if p == 'vs':
            if not raw or len(raw) % PK or len(raw) > 6 * PK: return 400, b''
            now = time.time(); q = u.setdefault('vr8', []); q[:] = [x for x in q if x[0] > now - 5]; q.append((now, len(raw)))
            if sum(x[1] for x in q) > 45 * PK: return 429, b''
            if all(R['vox']):
                o = U.get(R['two'][1 - i])
                with VC: Z = o.setdefault('vq', []); Z += [raw[x:x + PK] for x in range(0, len(raw), PK)]; del Z[:-8]; VC.notify_all()
            return 200, b''
        with VC: VC.wait_for(lambda: u.get('vq'), timeout=15); b = b''.join(u.get('vq') or []); u['vq'] = []
        return 200, b
    def answer(self, p, j):
        if p == 'hello': return 200, hello(j)
        k = T.get(dig(str(j.get('token') or '')))
        if not k: return 401, {'error': 'login'}
        u = U[k]; u['seen'] = time.time()
        if p == 'do': return 200, do(k, j)
        if p == 'lobby': return 200, lobby(k)
        if p != 'poll': return 404, {}
        s = int(j.get('seq', 0)); s = s if s <= u['seq'] else 0; CV.wait_for(lambda: u['seq'] > s, timeout=20); u['seen'] = time.time(); m = [m for q, m in u['box'] if q > s]
        if u['box'] and s and u['box'][0][0] > s + 1 and u['room'] in ROOMS: m = [snap(u['room'], k)]      # missed too much: show the game as it is now
        return 200, {'seq': u['seq'], 'm': m}
    def do_POST(self):
        try:
            n = int(self.headers.get('Content-Length', 0)); p = self.path.rsplit('/', 1)[-1]
            if p in ('vs', 'vr'):
                if n > 6 * PK: self.close_connection = True; return self.out(413, b'')
                c, b = self.speech(p, self.rfile.read(n)); return self.out(c, b, 'application/octet-stream')
            raw = self.rfile.read(min(n, 4000))
            if n > 4000: self.close_connection = True; raise ValueError('bad input')
            j = json.loads(raw)
            if not isinstance(j, dict): raise ValueError('bad input')
            with CV: code, r = self.answer(p, j)
            return self.out(code, json.dumps(r).encode())
        except (BrokenPipeError, ConnectionResetError): pass
        except Exception as e: self.out(400, json.dumps({'error': str(e)[:120] if isinstance(e, ValueError) else 'خطا'}).encode())
class Quiet(ThreadingHTTPServer):
    def handle_error(self, r, a):
        if not isinstance(sys.exc_info()[1], OSError): super().handle_error(r, a)      # somebody closed the page
if __name__ == '__main__':
    load(); [threading.Thread(target=f, daemon=True).start() for f in (saver, ticker, voices)]; S = Quiet(('127.0.0.1', int(os.environ.get('PORT', 8494))), H); S.daemon_threads = True; print('HOKM AMADE', flush=True); S.serve_forever()
