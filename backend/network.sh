#!/bin/sh
set -eu
# This namespace belongs to the project. Never run these rules on the host.
nft -f - <<'RULES'
table inet xperia {
 chain input {
  type filter hook input priority 0; policy drop;
  iifname "lo" accept
  ct state established,related accept
 }
 chain output {
  type filter hook output priority 0; policy drop;
  oifname "lo" accept
  ip daddr { 0.0.0.0/8, 10.0.0.0/8, 100.64.0.0/10, 127.0.0.0/8, 169.254.0.0/16, 172.16.0.0/12, 192.0.0.0/24, 192.0.2.0/24, 192.168.0.0/16, 198.18.0.0/15, 198.51.100.0/24, 203.0.113.0/24, 224.0.0.0/3 } drop
  ip daddr 0.0.0.0/0 tcp dport { 80, 443 } accept
  ip daddr { 1.1.1.1, 8.8.8.8 } udp dport 53 accept
 }
}
RULES
# The host creates this read-only opt-in list. Never evaluate SSDP text as rules.
if [ "${XPERIA_OFFLINE:-false}" = false ] && [ -f /config/dlna.conf ]; then
  while read -r host port rest; do
    case "$host" in *[!0-9.]*|'') exit 1 ;; esac
    case "$port" in *[!0-9]*|'') exit 1 ;; esac
    case "$host" in
      10.*|192.168.*|172.1[6-9].*|172.2[0-9].*|172.3[01].*)
        nft insert rule inet xperia output ip daddr "$host" tcp dport "$port" accept ;;
      *) exit 1 ;;
    esac
  done </config/dlna.conf
fi
touch /tmp/ready
exec setpriv --bounding-set=-all --no-new-privs sleep infinity
