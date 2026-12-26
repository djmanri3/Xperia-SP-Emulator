#!/bin/sh
# Run after Android finishes booting. The HTTP probe contacts example.com.
set -eu
cd "$(dirname "$0")/.."
container=${1:-}
guest() {
  if [ -n "$container" ]; then
    docker exec "$container" timeout 15 adb shell "$@"
  else
    docker compose exec -T engine timeout 15 adb shell "$@"
  fi
}
test "$(guest getprop sys.boot_completed | tr -d '\r')" = 1 || {
  echo "Android aún no terminó de arrancar o ADB no responde" >&2
  exit 1
}
wifi=$(guest dumpsys wifi)
printf '%s\n' "$wifi" | grep -E 'current HSM state: ConnectedState|state: CONNECTED/CONNECTED'
printf '%s\n' "$wifi" | grep -F 'SSID: Xperia-Bridge'
guest getprop dhcp.eth0.ipaddress | grep -E '^10\.0\.2\.[0-9]+'
guest dumpsys connectivity | grep -F 'Active network: WIFI'
guest curl -IsS --max-time 10 http://example.com/ | grep -E '^HTTP/[0-9.]+ [23][0-9][0-9]'
