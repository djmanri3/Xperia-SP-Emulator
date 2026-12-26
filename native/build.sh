#!/bin/sh
set -eu
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
build() {
  clang --target=armv7a-linux-androideabi16 -fuse-ld=lld -O2 -fPIC -nostdlib -shared -fno-stack-protector -Wl,--hash-style=sysv "$@"
}
for lib in libc libdl; do
  build -Wl,-soname,"$lib.so" -x c /dev/null -o "$dir/$lib.so"
done
build -Wl,-soname,audio.primary.goldfish.so -o "$1" native/audio.c -Wl,--no-as-needed -L"$dir" -lc -ldl
build -DOUTPUT_SLOT=27 -Wl,-soname,audio.primary.goldfish.so -o "$(dirname "$1")/audio18.so" native/audio.c -Wl,--no-as-needed -L"$dir" -lc -ldl
build -Wl,-soname,gralloc.goldfish.so -o "$(dirname "$1")/gralloc.so" native/gralloc.c -Wl,--no-as-needed -L"$dir" -lc -ldl
build -Wl,-soname,lights.goldfish.so -o "$(dirname "$1")/lights.so" native/lights.c -Wl,--no-as-needed -L"$dir" -lc -ldl
build -Wl,-soname,libspwifi.so -o "$(dirname "$1")/libspwifi.so" native/wifi.c -Wl,--no-as-needed -L"$dir" -lc
clang --target=armv7a-linux-androideabi16 -fuse-ld=lld -nostdlib -static -Wl,-e,_start -O2 -ffreestanding -fomit-frame-pointer -fno-stack-protector -marm native/ssdp.c -o "$(dirname "$1")/sp-ssdp"
clang --target=armv7a-linux-androideabi16 -fuse-ld=lld -nostdlib -static -Wl,-e,_start -O2 -ffreestanding -fomit-frame-pointer -fno-stack-protector -marm native/sdcard.c -o "$(dirname "$1")/sp-sdcard"
