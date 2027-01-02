#!/bin/bash
# One public page with the games and the gold program, each with its QR code.  Choose the police games and their names yourself: home.sh '/game/dubai.html=Name' '/game/=Name'  (remembered for later runs)
set -e
S=/opt/gold-chart/home; D=/opt/man; mkdir -p $D
tailscale serve status --json > /tmp/man-serve.json
python3 - "$S/index.html" "$D/index.html" "$@" <<'PY'
import html, json, os, re, subprocess, sys, urllib.request
src, dst, want = sys.argv[1], sys.argv[2], sys.argv[3:]
W = json.load(open('/tmp/man-serve.json')).get('Web') or {}; H = {}
for k, v in W.items():
    if k.endswith(':10000'): H.update(v.get('Handlers') or {})
RX = re.compile('پلیس|پليس|پولیس|بوليس|بولیس|شرطة|police', re.I)
def look(u):
    b = urllib.request.urlopen(u.rstrip('/') + '/', timeout=6).read(600000).decode('utf-8', 'ignore'); t = re.search('<title[^>]*>(.*?)</title>', b, re.S | re.I)
    return html.unescape(re.sub(r'\s+', ' ', t[1])).strip()[:60] if t else '', bool(RX.search(b))
def page(h):
    if h.get('Proxy'): return look(h['Proxy'])
    f = h.get('Path') or ''; b = open(f if f.endswith('.html') else f.rstrip('/') + '/index.html', encoding='utf-8', errors='ignore').read(600000); t = re.search('<title[^>]*>(.*?)</title>', b, re.S | re.I); return html.unescape(t[1]).strip()[:60] if t else '', bool(RX.search(b))
F, ports = [], {'8490', '8491', '11434', '22'}; print('BAZI HAYE OMOOMI:')
for p, h in sorted(H.items()):
    ports |= set(re.findall(r':(\d+)', h.get('Proxy') or ''))
    if p.strip('/') in ('gold', 'nishapur', 'man', 'marpelle', 'hokm'): continue
    q = p.rstrip('/') + '/'
    try: t, body = page(h)
    except Exception as e: print('  ', q, 'BAZ NASHOD', type(e).__name__); t, body = '', False
    s = 2 if RX.search(t) else 1 if body else 0; F.append((q, t, s)); print('  ', q, '=', t or '(bedoone esm)', ['', '(police dakhelesh hast)', '<<< POLICE'][s])
CF = '/opt/man-games.json'
if want:
    norm = lambda w: '/' + w.strip('/') + ('' if w.endswith('.html') or not w.strip('/') else '/'); P = [(norm(w.split('=', 1)[0]), (w.split('=', 1) + [''])[1]) for w in want]; json.dump(P, open(CF, 'w'), ensure_ascii=False)
elif os.path.exists(CF): P = [tuple(x) for x in json.load(open(CF))]
else: P = [(q, t) for q, t, s in F if s == 2] or [(q, t) for q, t, s in F if s == 1] or [('/game/', '')]
print('BAZI HAYE DIGAR ROO SERVER (omoomi nist):')
try: L = sorted(set(re.findall(r':(\d+)\s', subprocess.run(['ss', '-ltnH'], capture_output=True, text=True).stdout)) - ports, key=int)
except Exception: L = []
for x in L:
    try: t, body = look('http://127.0.0.1:' + x)
    except Exception: continue
    if t or body: print('  ', 'port', x, '=', t or '(bedoone esm)', '<<< POLICE' if RX.search(t) else '(police dakhelesh hast)' if body else '')
a = json.dumps([list(x) for x in P[:4]], ensure_ascii=False).replace('<', '\\u003c'); h = open(src, encoding='utf-8').read(); h = h.replace('/*HK*/0/*HK*/', '1' if any(p.strip('/') == 'hokm' for p in H) else '0'); h = h.replace('/*MP*/0/*MP*/', '1' if any(p.strip('/') == 'marpelle' for p in H) else '0'); i = h.index('/*POLICE*/'); j = h.index('/*END*/'); open(dst, 'w', encoding='utf-8').write(h[:i] + a + h[j + 7:])
print('DAR SAFHE:', ' , '.join([q for q, _ in P[:4]] + ['/%s/' % x for x in ('marpelle', 'hokm') if any(p.strip('/') == x for p in H)]))
PY
tailscale funnel --bg --https=10000 --set-path=/man $D >/dev/null
H=$(tailscale status --json | python3 -c 'import json,sys;print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')
echo "LINK: https://$H:10000/man/ $(curl -s -m 20 -o /dev/null -w '%{http_code}' "https://$H:10000/man/")"
