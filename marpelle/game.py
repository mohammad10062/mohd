# Rules of the game.  Everything is decided here; the page only shows the events
import random
BOARDS = [
 {'L': {3: 22, 8: 30, 28: 55, 36: 57, 51: 72, 65: 84, 71: 91}, 'S': {26: 7, 39: 20, 48: 12, 61: 42, 69: 33, 78: 59, 87: 46, 95: 73, 98: 64}},
 {'L': {4: 25, 13: 46, 33: 52, 43: 63, 50: 69, 62: 81, 74: 92}, 'S': {27: 5, 40: 18, 54: 31, 66: 45, 76: 58, 83: 41, 89: 53, 94: 72, 99: 60}},
 {'L': {5: 27, 10: 32, 21: 44, 37: 58, 54: 75, 63: 82, 73: 93}, 'S': {24: 6, 35: 14, 47: 19, 62: 38, 68: 29, 80: 57, 86: 51, 96: 70, 98: 77}}]
CARDS = ('shield', 'rocket', 'ice', 'swap'); KEEP = 3
class Game:
    def __init__(self, rnd=None):
        self.r = rnd or random.SystemRandom(); self.b = self.r.randrange(len(BOARDS)); B = BOARDS[self.b]; self.L, self.S = B['L'], B['S']
        busy = {*self.L, *self.L.values(), *self.S, *self.S.values(), 1, 100}; free = [n for n in range(5, 97) if n not in busy]; g = []
        while len(g) < 12:            # one present in every part of the board, never side by side
            k = len(g); c = [n for n in free if 5 + k * 7.6 <= n < 5 + (k + 1) * 7.6 and all(abs(n - x) > 1 for x in g)] or [n for n in free if n not in g]; g.append(self.r.choice(c))
        self.gifts = set(g); self.pos = [0, 0]; self.cards = [['shield'], ['shield']]; self.ice = [0, 0]; self.turn = self.r.randrange(2); self.sixes = 0; self.win = None; self.dice = None; self.hun = 100; self.nap = 2; self.boost = False; self.n = 0; self.st = [{'s': 0, 'l': 0, 'h': 0, 'r': 0} for _ in range(2)]
    def board(self): return {'L': self.L, 'S': self.S, 'G': sorted(self.gifts)}
    def view(self): return {'pos': self.pos[:], 'cards': [c[:] for c in self.cards], 'turn': self.turn, 'ice': self.ice[:], 'boost': self.boost, 'dice': self.dice, 'hun': self.hun, 'nap': self.nap, 'opt': [self.land(self.dice[i]) + self.peek(i) for i in (0, 1)] if self.dice else None, 'n': self.n, 'win': self.win, 'st': self.st}
    def say(self, who, key): from lines import LINES; return {'e': 'say', 'p': who, 'k': key, 'i': self.r.randrange(len(LINES[key]))}
    def use(self, p, c):
        if self.win is not None or p != self.turn: raise ValueError('نوبت تو نیست')
        if c not in self.cards[p] or c == 'shield': raise ValueError('این کارت را نداری')
        q = 1 - p
        if self.dice: raise ValueError('اول یکی از تاس‌ها را انتخاب کن')
        if c == 'rocket' and self.boost: raise ValueError('موشک روشن است؛ تاس بنداز')
        if c == 'swap' and (self.pos[q] <= self.pos[p] or self.pos[q] > 94): raise ValueError('فقط وقتی حریف جلوتر است و به خط پایان نرسیده')
        if c == 'ice' and self.ice[q]: raise ValueError('حریف همین حالا یخ زده')
        self.cards[p].remove(c); E = [{'e': 'card', 'p': p, 'c': c}]
        if c == 'rocket': self.boost = True; E.append(self.say(p, 'rocket'))
        elif c == 'ice': self.ice[q] = 1; E.append(self.say(p, 'ice'))
        else: self.pos[p], self.pos[q] = self.pos[q], self.pos[p]; E += [{'e': 'swap', 'pos': self.pos[:]}, self.say(p, 'swap')]
        return E
    def land(self, n):                # where a number leads and what waits there, for the hint beside each dice
        p = self.turn; z = self.pos[p] + n; z = 200 - z if z > 100 else z; return [z, 'l' if z in self.L else 's' if z in self.S else 'w' if z == 100 else 'g' if z in self.gifts else 'h' if z == self.pos[1 - p] and z else '', self.L.get(z) or self.S.get(z) or z]
    def peek(self, i):                # would the big snake catch me or the other one if I took this dice?
        p = self.turn; z, k, t = self.land(self.dice[i]); t = z if k == 's' and 'shield' in self.cards[p] else t
        if k == 'w': return [0, 0]
        if z == self.hun: return [1, 0]
        if self.nap: return [0, 0]
        b = max(1, self.hun - self.dice[1 - i]); o = self.pos[1 - p]; o = max(0, o - 5) if k == 'h' else o; v = [x for x in ((t, 0), (o, 1)) if b <= x[0] < self.hun and x[0]]; v = max(v)[1] if v else -1; return [int(v == 0), int(v == 1)]
    def bite(self, p, at):
        if 'shield' in self.cards[p]: self.cards[p].remove('shield'); E = [{'e': 'hunt_shield', 'p': p, 'a': at}, self.say(1 - p, 'shield')]
        else: b = max(0, at - 12); self.pos[p] = b; self.st[p]['s'] += 1; E = [{'e': 'bite', 'p': p, 'a': at, 'b': b}, self.say(1 - p, 'bite')]
        self.hun = 100; self.nap = 2; return E + [{'e': 'home'}]
    def hunt(self, n):                # the big snake comes down by the dice that was left
        if self.nap: self.nap -= 1; return [] if self.nap else [{'e': 'wake'}, self.say(self.turn, 'wake')]
        b = max(1, self.hun - n); v = [(x, i) for i, x in enumerate(self.pos) if b <= x < self.hun and x]; a = self.hun
        if v: x, i = max(v); self.hun = x; return [{'e': 'hunt', 'a': a, 'b': x}] + self.bite(i, x)
        self.hun = b; E = [{'e': 'hunt', 'a': a, 'b': b}]
        if b == 1: self.hun = 100; self.nap = 2; E.append({'e': 'home'})
        elif any(0 < b - x <= 6 for x in self.pos) and self.r.random() < .5: E.append(self.say(0 if 0 < b - self.pos[1] <= 6 else 1, 'close'))
        return E
    def roll(self, p):                # two dice: the player then picks one, unless they are equal or the rocket uses both
        if self.win is not None or p != self.turn: raise ValueError('نوبت تو نیست')
        if self.dice: raise ValueError('اول یکی از تاس‌ها را انتخاب کن')
        d = [self.r.randint(1, 6), self.r.randint(1, 6)]; self.n += 1; self.st[p]['r'] += 1; E = [{'e': 'roll', 'p': p, 'd': d, 'both': self.boost}]
        if self.boost: self.boost = False; return E + self.go(p, sum(d), False)
        if d[0] == d[1]: return E + self.go(p, d[0], True)
        self.dice = d; return E + ([self.say(1 - p, 'one')] if max(d) == 2 else [])
    def pick(self, p, i):
        if self.win is not None or p != self.turn or not self.dice: raise ValueError('نوبت تو نیست')
        if i not in (0, 1): raise ValueError('bad input')
        n, m = self.dice[i], self.dice[1 - i]; self.dice = None; self.n += 1; E = [{'e': 'pick', 'p': p, 'i': i}] + self.go(p, n, False); return E if self.win is not None else E + self.hunt(m)
    def best(self, p):                # a sensible choice, for the computer and for somebody who is too slow
        def v(i): z, k, t = self.land(self.dice[i]); me, ot = self.peek(i); return 11 * ot - me * (6 if 'shield' in self.cards[p] else 13) + t * 1. + (0 if k != 's' or 'shield' not in self.cards[p] else z - t - 6) + (4 if k == 'g' else 7 if k == 'h' else 500 if k == 'w' else 0)
        return 0 if v(0) >= v(1) else 1
    def go(self, p, n, six):          # move, then whatever waits on the square; "six" means another turn
        q = 1 - p; a = self.pos[p]; z = a + n; E = []
        path = list(range(a + 1, min(z, 100) + 1)) + ([100 - k for k in range(1, z - 100 + 1)] if z > 100 else []); at = path[-1]; E.append({'e': 'move', 'p': p, 'path': path})
        if z > 100: E.append(self.say(q, 'over'))
        if at == self.hun and at < 100:
            self.pos[p] = at; self.turn = q if not self.ice[q] else p; f = self.ice[q]; self.ice[q] = 0; self.sixes = 0; return E + self.bite(p, at) + ([{'e': 'frozen', 'p': q}] if f else [])
        if a < self.hun < at: E.append({'e': 'jump', 'p': p})
        if at in self.L: z = self.L[at]; E += [{'e': 'ladder', 'p': p, 'a': at, 'b': z}, self.say(q, 'ladder')]; at = z; self.st[p]['l'] += 1
        elif at in self.S:
            if 'shield' in self.cards[p]: self.cards[p].remove('shield'); E += [{'e': 'shield', 'p': p, 'a': at}, self.say(q, 'shield')]
            else: z = self.S[at]; E += [{'e': 'snake', 'p': p, 'a': at, 'b': z}, self.say(q, 'snake')]; at = z; self.st[p]['s'] += 1
        self.pos[p] = at
        if at == 100: self.win = p; return E + [{'e': 'win', 'p': p}, self.say(q, 'win')]
        if at in self.gifts:
            self.gifts.discard(at); c = self.r.choice(('shield', 'rocket', 'ice') if self.pos[q] <= at else CARDS); full = len(self.cards[p]) >= KEEP
            if not full: self.cards[p].append(c)
            E += [{'e': 'gift', 'p': p, 'a': at, 'c': c, 'full': full}, self.say(q, 'gift')]
        if at == self.pos[q] and at:
            if 'shield' in self.cards[q]: self.cards[q].remove('shield'); E.append({'e': 'block', 'p': q})
            else: b = max(0, at - 5); self.pos[q] = b; self.st[p]['h'] += 1; E += [{'e': 'hit', 'p': p, 'q': q, 'a': at, 'b': b}, self.say(p, 'hit')]
        if a < 90 <= at: E.append(self.say(p, 'near'))
        self.sixes = self.sixes + 1 if six else 0
        if six and self.sixes < 3: E += [{'e': 'again', 'p': p}] + ([self.say(q, 'six')] if self.r.random() < .7 else [])
        elif self.ice[q]: self.ice[q] = 0; self.sixes = 0; E.append({'e': 'frozen', 'p': q})
        else: self.turn = q; self.sixes = 0
        return E
    def bot(self, p):                 # which card a computer player uses now, or None to roll
        q = 1 - p; C = self.cards[p]
        if 'swap' in C and self.pos[p] + 14 < self.pos[q] <= 94: return 'swap'
        if 'ice' in C and not self.ice[q] and (self.pos[q] > 70 or self.pos[q] > self.pos[p]): return 'ice'
        if 'rocket' in C and not self.boost and self.pos[p] < 88: return 'rocket'
def seconds(E):                       # about how long the page needs to show these events
    w = {'roll': 1.7, 'pick': .35, 'ladder': 2.1, 'snake': 3.1, 'shield': 1.2, 'gift': 1.6, 'hit': 1.3, 'swap': 1.8, 'card': .9, 'win': 3, 'frozen': .8, 'block': .8, 'again': .3, 'bite': 2.3, 'hunt_shield': 1.2, 'wake': .8, 'home': .7, 'jump': 0}; return sum(w.get(e['e'], 0) + (.24 * len(e['path']) if e['e'] == 'move' else .2 * (e['a'] - e['b']) + .2 if e['e'] == 'hunt' else 0) for e in E)
