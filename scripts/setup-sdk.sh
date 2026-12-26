#!/bin/sh
# Used by the local build and the registry deployment SDK volume.
set -eu
mkdir -p /sdk
cd /sdk
fetch() {
  curl --fail --location --retry 3 "https://dl.google.com/android/repository/$1" -o package.zip
  echo "$2  package.zip" | sha256sum --check
  unzip -oq package.zip
  rm package.zip
}

ready() {
  test -f "$1" && test -s "$2/kernel-qemu" && test -s "$2/ramdisk.img" &&
    test -s "$2/system.img" && test -s "$2/userdata.img"
}

install_image() {
  api=$1
  revision=$2
  marker=$3
  rm -f "$marker"
  fetch "sys-img/android/armeabi-v7a-${api}_${revision}.zip" "$4"
  mkdir -p "api$api"
  mv armeabi-v7a/* "api$api/"
  rmdir armeabi-v7a
  for file in kernel-qemu ramdisk.img system.img userdata.img; do
    test -s "api$api/$file"
  done
  touch "$marker"
}

if ! ready .ready-25.2.5-api16-r06 api16 || ! test -x tools/emulator64-arm; then
  fetch tools_r25.2.5-linux.zip 577516819c8b5fae680f049d39014ff1ba4af870b687cab10595783e6f22d33e
  test -x tools/emulator64-arm
  install_image 16 r06 .ready-25.2.5-api16-r06 01377d4b8225cbee1e57a242f9da890d1375d6d566f66a679cbee55c32f01e3a
fi
if ! ready .ready-api18-r05 api18; then
  install_image 18 r05 .ready-api18-r05 4200009917fad970953855a93cf197d0b5739262ff37395f0747a5f49d5485e7
fi
