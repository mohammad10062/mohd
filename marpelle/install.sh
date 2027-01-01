#!/bin/bash
# Snakes and ladders for two: service, natural Persian voice (about 300 MB), public link
set -e
D=/opt/marpelle; T=/opt/marpelle-tts
ss -ltn | grep -q ':8492 ' && ! systemctl is-active -q marpelle && { echo "PORT 8492 MASHGHOOL AST"; exit 1; }
PY=/usr/bin/python3
if [ "$1" != "sade" ]; then
  echo "SEDAYE FARSI... (1 ta 3 daghighe)"
  ( set -e; python3 -m venv $T 2>/dev/null || { apt-get install -y -qq python3-venv >/dev/null 2>&1; python3 -m venv $T; }
    $T/bin/python -c 'import piper' 2>/dev/null || $T/bin/pip install -q --disable-pip-version-check piper-tts
    cd $T; ls fa_IR-*.onnx >/dev/null 2>&1 || { U=https://huggingface.co/rhasspy/piper-voices/resolve/main/fa/fa_IR/amir/medium/fa_IR-amir-medium.onnx; curl -fsSL -o m.part $U; curl -fsSL -o fa_IR-amir-medium.onnx.json $U.json; mv m.part fa_IR-amir-medium.onnx; }
    cd $D; $T/bin/python voice.py $T ) 2>&1 | tail -3 || true
  $T/bin/python -c 'import piper' 2>/dev/null && PY=$T/bin/python
fi
chmod -R a+rX $D; [ -d $T ] && chmod -R a+rX $T
cat > /etc/systemd/system/marpelle.service <<U
[Unit]
Description=Snakes and ladders
After=network.target
[Service]
ExecStart=$PY -u $D/server.py
DynamicUser=yes
StateDirectory=marpelle
ProtectHome=yes
ProtectSystem=strict
PrivateTmp=yes
NoNewPrivileges=yes
MemoryMax=1200M
Restart=always
[Install]
WantedBy=multi-user.target
U
systemctl daemon-reload; systemctl enable -q marpelle; systemctl restart marpelle
tailscale funnel --bg --https=10000 --set-path=/marpelle http://127.0.0.1:8492 >/dev/null
sleep 6; journalctl -u marpelle -n 4 --no-pager -o cat | grep -E 'SEDA|AMADE|Error' || true
[ -f /opt/gold-chart/home.sh ] && bash /opt/gold-chart/home.sh 2>&1 | grep 'DAR SAFHE' || true
H=$(tailscale status --json | python3 -c 'import json,sys;print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')
echo "BAZI: https://$H:10000/marpelle/ $(curl -s -m 20 -o /dev/null -w '%{http_code}' "https://$H:10000/marpelle/")"
