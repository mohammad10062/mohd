#!/bin/bash
# Installs the gold chart as a read-only service, reachable only inside your own Tailscale network
set -e
D=/opt/gold-chart
ss -ltn | grep -q ':8490 ' && ! systemctl is-active -q gold-chart && { echo "PORT 8490 MASHGHOOL AST"; exit 1; }
NP="/opt/Gold-Market-AI-LAB/runtime/node_modules/.bin:$PATH"
[ -x /root/v/bin/python ] || { echo "/root/v/bin/python NIST"; exit 1; }
cat > /etc/systemd/system/gold-chart.service <<U
[Unit]
Description=Gold chart
After=network.target
[Service]
Environment="PATH=$NP"
EnvironmentFile=-/etc/gold-chart.env
ExecStart=/root/v/bin/python -u $D/app.py
CacheDirectory=gold-chart
StateDirectory=gold-chart
ProtectSystem=strict
ProtectHome=read-only
PrivateTmp=yes
NoNewPrivileges=yes
Nice=10
Environment=MALLOC_ARENA_MAX=2 ARROW_DEFAULT_MEMORY_POOL=system
MemoryMax=4G
Restart=on-failure
[Install]
WantedBy=multi-user.target
U
systemctl daemon-reload; systemctl enable -q gold-chart; systemctl restart gold-chart
tailscale serve --bg --https=8490 http://127.0.0.1:8490 >/dev/null
sleep 8; curl -s --compressed http://127.0.0.1:8490/status | cut -c1-90; echo
journalctl -u gold-chart -n 5 --no-pager -o cat
echo "SITE: https://$(tailscale status --json | python3 -c 'import json,sys;print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))'):8490/"
curl -s -m 25 -A Mozilla/5.0 https://api.bls.gov/publicAPI/v1/timeseries/data/LNS14000000 | grep -q REQUEST_SUCCEEDED && echo "ADAD KHABAR: OK" || echo "ADAD KHABAR: VASL NASHOD"
