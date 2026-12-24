#!/bin/sh
# Run after Android finishes booting. The HTTP probe contacts example.com.
set -eu
cd "$(dirname "$0")/.."
guest() {
  docker compose exec -T engine timeout 15 adb shell "$@"
}
test "$(guest getprop sys.boot_completed | tr -d '\r')" = 1 || {
  echo "Android aún no terminó de arrancar o ADB no responde" >&2
  exit 1
}
wifi=$(guest dumpsys wifi)
printf '%s\n' "$wifi" | grep -F 'current HSM state: ConnectedState'
printf '%s\n' "$wifi" | grep -F 'SSID: Xperia-Bridge'
printf '%s\n' "$wifi" | grep -F 'mDhcpInfoInternal addr: 10.0.2.'
guest dumpsys connectivity | grep -F 'Active network: WIFI'
guest curl -IsS --max-time 10 http://example.com/ | grep -E '^HTTP/[0-9.]+ [23][0-9][0-9]'
