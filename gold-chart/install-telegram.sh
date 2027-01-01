#!/bin/bash
# Connects your own Telegram bot. The token stays on this server, in a file only root can read.
/root/v/bin/python - <<'P'
import atexit, getpass, json, os, re, subprocess, sys, urllib.request
sys.stdin = open('/dev/tty')
k = getpass.getpass('Token ra paste kon va Enter bezan (dide nemishavad): ').strip()
if not re.fullmatch(r'\d{6,}:[\w-]{30,}', k): sys.exit('TOKEN DOROST NIST')
def api(m):
    try: return json.load(urllib.request.urlopen('https://api.telegram.org/bot%s/%s' % (k, m), timeout=20))['result']
    except Exception as e: sys.exit('TELEGRAM JAVAB NADAD: ' + type(e).__name__)
subprocess.run(['systemctl', 'stop', 'gold-chart']); atexit.register(lambda: subprocess.run(['systemctl', 'start', 'gold-chart']))      # only one program may read the bot's messages
print('Bot: @' + api('getMe')['username'])
u = [x['message']['chat'] for x in api('getUpdates') if x.get('message', {}).get('chat', {}).get('type') == 'private']
if not u: sys.exit('Aval dar Telegram be bot yek payam befrest (masalan salam), bad dobare in ra ejra kon.')
c = u[-1]; print('Hesab:', c.get('first_name', ''), '@' + c.get('username', '-'))
if input('In hesab khodet ast? (y/n) ').strip().lower() != 'y': sys.exit('LAGHV SHOD')
with os.fdopen(os.open('/etc/gold-chart.env', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f: f.write('TG_TOKEN=%s\nTG_CHAT=%d\n' % (k, c['id']))
os.chmod('/etc/gold-chart.env', 0o600); print('VASL SHOD')
P
