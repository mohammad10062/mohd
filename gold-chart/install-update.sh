#!/bin/bash
# Updates prices now and then every day at 02:20 UTC
set -e
export PATH="/opt/Gold-Market-AI-LAB/runtime/node_modules/.bin:$PATH"
command -v node >/dev/null || { echo "node PEYDA NASHOD"; exit 1; }
command -v dukascopy-node >/dev/null || { echo "dukascopy-node PEYDA NASHOD"; exit 1; }
cat > /etc/systemd/system/gold-update.service <<U
[Unit]
Description=Gold price update
After=network-online.target
Wants=network-online.target
[Service]
Type=oneshot
Environment="PATH=$PATH"
ExecStart=/root/v/bin/python -u /opt/gold-chart/update.py
ExecStartPost=+/bin/systemctl try-restart gold-chart
ProtectSystem=strict
ReadWritePaths=/opt/Gold-Market-AI-LAB/data
PrivateTmp=yes
NoNewPrivileges=yes
Nice=15
MemoryMax=3G
TimeoutStartSec=3h
U
cat > /etc/systemd/system/gold-update.timer <<U
[Unit]
Description=Daily gold price update
[Timer]
OnCalendar=*-*-* 02:20:00 UTC
Persistent=true
[Install]
WantedBy=timers.target
U
systemctl daemon-reload; systemctl enable -q --now gold-update.timer; systemctl start --no-block gold-update.service
echo "SHOROO SHOD"
