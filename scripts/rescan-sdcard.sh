#!/bin/sh
# Ask Android's media scanner to index files copied directly on the host.
set -eu
cd "$(dirname "$0")/.."
docker compose exec -T engine timeout 10 adb shell cat /proc/mounts | grep -q '^microSD /storage/sdcard0 fuse ' || {
  echo "The directory-backed microSD is not mounted." >&2
  exit 1
}
docker compose exec -T engine timeout 30 adb shell am broadcast -a android.intent.action.MEDIA_MOUNTED -d file:///storage/sdcard0
