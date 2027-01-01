#!/bin/bash
# on: share a read-only copy with anyone who has the link.  off: stop sharing it
set -e
H=$(tailscale status --json | python3 -c 'import json,sys;print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')
case "$1" in
  on) curl -fs -o /dev/null http://127.0.0.1:8491/status || { echo "AVAL install.sh RA BEZAN"; exit 1; }
      tailscale funnel --bg --https=10000 --set-path=/gold http://127.0.0.1:8491 >/dev/null; echo "LINK OMOOMI: https://$H:10000/gold/";;
  off) tailscale funnel --https=10000 --set-path=/gold off; echo "BASTE SHOD";;
  *) echo "on ya off"; exit 1;;
esac
