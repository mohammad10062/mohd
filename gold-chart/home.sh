#!/bin/bash
# One public page with the two games and the gold program, each with its QR code
set -e
S=/opt/gold-chart/home; D=/opt/man; mkdir -p $D
P=$(tailscale serve status --json | python3 -c '
import json, re, sys, urllib.request
W = json.load(sys.stdin).get("Web") or {}; H = {}
for k, v in W.items():
    if k.endswith(":10000"): H.update(v.get("Handlers") or {})
best = ""
for p, h in H.items():
    u = h.get("Proxy")
    if not u or p.strip("/") in ("gold", "nishapur", "man"): continue
    try: b = urllib.request.urlopen(u.rstrip("/") + "/", timeout=8).read(400000).decode("utf-8", "ignore")
    except Exception as e: print("  ", p, "BAZ NASHOD", type(e).__name__, file=sys.stderr); continue
    t = re.search("<title>(.*?)</title>", b, re.S | re.I); t = (t[1].strip() if t else "")[:60]; print("  ", p, "=", t, file=sys.stderr)
    s = (3 if re.search("پلیس|پليس|بوليس|شرطة|police", t, re.I) else 1 if re.search("پلیس|پليس|بوليس|شرطة|police", b, re.I) else 0)
    if s and (not best or s > best[0]): best = (s, p.rstrip("/") + "/")
print(best[1] if best else "/game/")')
[ -n "$1" ] && P="$1"
sed "s#__POLICE__#$P#" $S/index.html > $D/index.html
tailscale funnel --bg --https=10000 --set-path=/man $D >/dev/null
H=$(tailscale status --json | python3 -c 'import json,sys;print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')
echo "BAZI POLICE: $P"
for p in /man/ /nishapur/ "$P" /gold/; do echo "$p $(curl -s -m 20 -o /dev/null -w '%{http_code}' "https://$H:10000$p")"; done
echo "LINK: https://$H:10000/man/"
