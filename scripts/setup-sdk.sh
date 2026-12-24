#!/bin/sh
# Used by the local build and the registry deployment SDK volume.
set -eu
mkdir -p /sdk
cd /sdk
if [ -f .ready-25.2.5-api16-r06 ] && [ -x tools/emulator64-arm ] &&
   [ -s api16/kernel-qemu ] && [ -s api16/ramdisk.img ] &&
   [ -s api16/system.img ] && [ -s api16/userdata.img ]; then
  exit 0
fi
# Allow a failed or interrupted download to be retried.
rm -f .ready-25.2.5-api16-r06


fetch() {
  curl --fail --location --retry 3 "https://dl.google.com/android/repository/$1" -o package.zip
  echo "$2  package.zip" | sha256sum --check
  unzip -oq package.zip
  rm package.zip
}

fetch tools_r25.2.5-linux.zip 577516819c8b5fae680f049d39014ff1ba4af870b687cab10595783e6f22d33e
fetch sys-img/android/armeabi-v7a-16_r06.zip 01377d4b8225cbee1e57a242f9da890d1375d6d566f66a679cbee55c32f01e3a
mkdir -p api16
mv armeabi-v7a/* api16/
rmdir armeabi-v7a
test -x tools/emulator64-arm
for file in kernel-qemu ramdisk.img system.img userdata.img; do
  test -s "api16/$file"
done
touch .ready-25.2.5-api16-r06
