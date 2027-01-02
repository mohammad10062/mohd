# Hokm for four: seats 0 and 2 against 1 and 3.  Cards are 0-51: suit = c // 13 (hearts, clubs, diamonds, spades), rank = c % 13 (two .. ace)
import random
S = lambda c: c // 13; K = lambda c: c % 13
class Game:
    def __init__(self, humans, target=3, rnd=None):
        self.r = rnd or random.SystemRandom(); self.human = set(humans); self.target = target; self.score = [0, 0]; self.hakem = None; self.n = 0; self.win = None; self.hands = 0; self.phase = 'new'; self.kots = [0, 0]; self.cuts = [0] * 4; self.took = [0] * 4; self.last = None; self.hand = [[], [], [], []]; self.tricks = [0, 0]; self.table = []; self.trump = None; self.turn = 0; self.seen = set(); self.void = [set() for _ in range(4)]
    def say(self, p, k): from lines import LINES; return {'e': 'say', 'p': p, 'k': k, 'i': self.r.randrange(len(LINES[k]))}
    def first(self):                  # cards go round until somebody gets an ace: that one is the hakem
        d = list(range(52)); self.r.shuffle(d); q = []
        for i, c in enumerate(d):
            q.append([i % 4, c])
            if K(c) == 12: break
        self.hakem = i % 4; return [{'e': 'aces', 'q': q[-9:], 'h': self.hakem}] + self.deal()
    def deal(self):
        d = list(range(52)); self.r.shuffle(d); self.deck = d; self.hand = [sorted(d[i * 5:i * 5 + 5]) for i in range(4)]; self.tricks = [0, 0]; self.table = []; self.trump = None; self.phase = 'trump'; self.turn = self.hakem; self.seen = set(); self.void = [set() for _ in range(4)]; self.hands += 1; self.n += 1; self.last = None
        return [{'e': 'five', 'h': self.hakem, 'hand': 1}] + ([self.say(self.hakem, 'hakem')] if self.r.random() < .6 else [])
    def choose(self, p, s):
        if self.phase != 'trump' or p != self.hakem: raise ValueError('تو حاکم نیستی')
        if s not in (0, 1, 2, 3): raise ValueError('bad input')
        self.trump = s; d = self.deck[20:]; self.hand = [sorted(h + d[i * 8:i * 8 + 8]) for i, h in enumerate(self.hand)]; self.phase = 'play'; self.turn = self.hakem; self.n += 1; return [{'e': 'trump', 'p': p, 's': s}, self.say(p, 'trump'), {'e': 'rest', 'hand': 1}]
    def legal(self, p):
        h = self.hand[p]
        if not self.table: return h[:]
        s = S(self.table[0][1]); return [c for c in h if S(c) == s] or h[:]
    def beats(self, a, b): return K(a) > K(b) if S(a) == S(b) else S(a) == self.trump       # does a, played later, beat b
    def best(self, T=None):
        T = T or self.table; w = T[0]
        for x in T[1:]:
            if self.beats(x[1], w[1]): w = x
        return w
    def play(self, p, c, slam=False):
        if self.phase != 'play' or p != self.turn: raise ValueError('نوبت تو نیست')
        if c not in self.hand[p]: raise ValueError('این ورق را نداری')
        if c not in self.legal(p): raise ValueError('باید از همان خال بازی کنی')
        was = self.best() if self.table else None; led = S(self.table[0][1]) if self.table else None; self.hand[p].remove(c); self.table.append((p, c)); self.seen.add(c); self.n += 1; cut = led is not None and S(c) != led and S(c) == self.trump
        if led is not None and S(c) != led: self.void[p].add(led)
        E = [{'e': 'play', 'p': p, 'c': c, 'slam': bool(slam), 'cut': cut}]; R = self.r.random
        if cut and self.best()[0] == p:
            self.cuts[p] += 1
            if was[0] % 2 != p % 2 and R() < .75: E.append(self.say(p, 'cut'))
            elif was[0] % 2 == p % 2 and p not in self.human and R() < .1: pass
        elif K(c) == 12 and led is None and R() < .35: E.append(self.say(p, 'ace'))
        if was and was[0] == (p + 2) % 4 and p in self.human and self.best()[0] == p and len(self.table) == 4 and R() < .5: E.append(self.say((p + 2) % 4, 'mate_bad'))      # took the trick from the partner for nothing
        if len(self.table) < 4: self.turn = (p + 1) % 4; return E
        w = self.best()[0]; t = w % 2; self.tricks[t] += 1; self.took[w] += 1; self.last = self.table; self.table = []; self.turn = w; E.append({'e': 'trick', 'p': w, 'n': self.tricks[:]})
        if self.tricks[t] == 7: return E + self.close(t, w)
        if self.tricks[t] == 6 and R() < .7: E.append(self.say(w, 'six'))
        elif not any(x['e'] == 'say' for x in E) and R() < .22: E.append(self.say((w + 2) % 4, 'mate_good') if R() < .4 else self.say(w, 'take'))
        return E
    def close(self, t, w):
        kot = self.tricks[1 - t] == 0; pt = (3 if self.hakem % 2 != t else 2) if kot else 1; self.score[t] += pt; self.kots[t] += kot; E = [{'e': 'done', 't': t, 'n': self.tricks[:], 'kot': kot, 'hk': kot and pt == 3, 'pt': pt, 'score': self.score[:]}]
        if self.score[t] >= self.target: self.win = t; self.phase = 'end'; return E + [{'e': 'win', 't': t, 'p': w}, self.say(w, 'win')]
        E.append(self.say(w, 'kot' if kot else 'hand_win'))
        if self.hakem % 2 != t: self.hakem = (self.hakem + 1) % 4
        self.phase = 'next'; self.n += 1; return E
    def view(self, p):                # what the person in seat p may know
        return {'hand': sorted(self.hand[p]), 'left': [len(h) for h in self.hand], 'table': self.table[:], 'turn': self.turn, 'trump': self.trump, 'hakem': self.hakem, 'tricks': self.tricks[:], 'score': self.score[:], 'phase': self.phase, 'legal': self.legal(p) if self.phase == 'play' and self.turn == p else [], 'n': self.n, 'hands': self.hands, 'target': self.target, 'win': self.win, 'kots': self.kots[:], 'cuts': self.cuts[:], 'took': self.took[:], 'last': self.last}
    # ---------- the robots: they use only their own cards and what was played ----------
    def suit(self, p):                # which suit to make trump from the first five
        h = self.hand[p]; return max(range(4), key=lambda s: sum(2.2 + (K(c) - 5) * .33 * (K(c) > 7) for c in h if S(c) == s))
    def master(self, p, c, more=()):  # nobody else can still hold a higher card of this suit
        return all(13 * S(c) + k in self.seen or 13 * S(c) + k in self.hand[p] for k in range(K(c) + 1, 13))
    def trumps_out(self, p): return 13 - sum(S(c) == self.trump for c in self.seen) - sum(S(c) == self.trump for c in self.hand[p])
    def brain(self, p):
        L = self.legal(p); T = self.trump
        if len(L) == 1: return L[0]
        low = lambda C: min(C, key=lambda c: (S(c) == T, K(c), sum(S(x) == S(c) for x in self.hand[p])))
        opp = ((p + 1) % 4, (p + 3) % 4); mate = (p + 2) % 4; out = self.trumps_out(p); mine = [c for c in L if S(c) == T]
        if not self.table:
            sure = [c for c in L if S(c) != T and self.master(p, c) and not any(S(c) in self.void[o] and out for o in opp)]
            left = lambda s: 13 - sum(S(c) == s for c in self.seen) - sum(S(c) == s for c in self.hand[p])
            sure = [c for c in sure if left(S(c)) >= 3 or not out]
            if mine and out and len(mine) >= 4 and self.master(p, max(mine)) and p % 2 == self.hakem % 2: return max(mine)
            if sure: return max(sure, key=lambda c: (left(S(c)), K(c)))
            if mine and not out: return min((c for c in mine), key=K) if len(mine) == len(L) else low([c for c in L if S(c) != T])
            r = [c for c in L if S(c) in self.void[mate] and S(c) != T]                    # let the partner cut
            if r and out: return min(r, key=K)
            N = [c for c in L if S(c) != T] or L; g = {}
            for c in N: g.setdefault(S(c), []).append(c)
            b = max(g.values(), key=lambda C: (len(C) - 1.6 * (max(map(K, C)) == 11) + .2 * (len(C) == 1 and len(mine) > 0), -max(map(K, C)))); return min(b, key=K)
        led = S(self.table[0][1]); w, wc = self.best(); last = len(self.table) == 3; ours = w == mate; W = [c for c in L if self.beats(c, wc)]; follow = S(L[0]) == led
        safe = last or (self.master(p, wc) and (S(wc) == T or not (out and led in self.void[(p + 1) % 4])))
        if ours and (safe or (K(wc) >= 10 and len(self.table) == 2 and S(wc) == led)): return low(L)
        if follow and led != T and S(wc) == T: return low(L)
        if not W: return low(L)
        if last: return min(W, key=lambda c: (S(c) == T, K(c)))
        if follow:
            M = [c for c in W if self.master(p, c)]
            if M: return max(M, key=K)
            return max(W, key=K) if len(self.table) == 2 and not ours else low(L)
        if ours and K(wc) >= 9: return low(L)
        return min(W, key=K)
def seconds(E):
    w = {'aces': 4.6, 'five': 1.5, 'trump': 1.9, 'rest': 1.3, 'play': .62, 'trick': 1.25, 'done': 3.4, 'win': 2.5}; return sum(w.get(e['e'], 0) for e in E)
