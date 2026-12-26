#!/bin/sh
# Read-only smoke test. Run after starting an installation from the web UI.
set -eu
case "${1:-}" in
  4.1.2) api=16 ;;
  4.3) api=18 ;;
  *) echo "Usage: $0 4.1.2|4.3 [engine-container]" >&2; exit 2 ;;
esac
container=${2:-$(docker compose ps -q engine)}
guest() {
  docker exec "$container" timeout 10 adb shell "$@" | tr -d '\r'
}
check() {
  test "$(guest getprop ro.build.version.release)" = "$1"
  test "$(guest getprop ro.build.version.sdk)" = "$api"
  test "$(guest getprop sys.boot_completed)" = 1
  test "$(guest getprop init.svc.bootanim)" = stopped
  focus=$(guest dumpsys window windows | grep 'mCurrentFocus=Window{')
  case "$focus" in
    *"Application Error:"*|*"Application Not Responding:"*) echo "$focus" >&2; return 1 ;;
  esac
  echo "$focus"
  processes=$(guest ps)
  for service in zygote system_server /system/bin/surfaceflinger com.android.systemui; do
    pid=$(printf '%s\n' "$processes" | awk -v service="$service" '$NF==service {print $2; exit}')
    test -n "$pid"
    printf '%s %s\n' "$service" "$pid"
  done
}
# boot_completed may stay set after a system_server crash. Check the same
# processes again after the setup wizard has had time to start.
before=$(check "$1")
sleep 20
after=$(check "$1")
test "$(echo "$before" | tail -4)" = "$(echo "$after" | tail -4)"
printf 'Android %s (API %s), %s\n%s\n' "$1" "$api" "$(guest getprop ro.build.display.id)" "$after"
