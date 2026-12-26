FROM debian:trixie AS base
RUN apt-get update && apt-get install -y --no-install-recommends python3-fastapi python3-uvicorn python3-websockets python3-multipart python3-lz4 python3-pil python3-aiortc python3-httpx adb xvfb libpulse0 pulseaudio pulseaudio-utils libgl1 libx11-6 libxcursor1 libxi6 libxrandr2 libxinerama1 libasound2t64 libnss3 libxcomposite1 libfontconfig1 e2fsprogs android-sdk-libsparse-utils qemu-system-arm && rm -rf /var/lib/apt/lists/*
RUN mkdir /data /ipc /opt/sdk && chown 1000 /data /ipc
WORKDIR /app
RUN apt-get update -qq && apt-get install -y --no-install-recommends dosfstools weston xwayland xauth mesa-utils mesa-vulkan-drivers libegl-mesa0 libxdamage1 libyuv0 libturbojpeg0 && rm -rf /var/lib/apt/lists/*
FROM node:22-bookworm-slim AS ui
WORKDIR /ui
COPY package*.json ./
RUN npm ci
COPY index.html tsconfig.json ./
COPY src src
RUN npm run build
FROM debian:trixie AS hal
RUN apt-get update && apt-get install -y --no-install-recommends clang lld libgl-dev libx11-dev libxdamage-dev libxext-dev libyuv-dev libturbojpeg0-dev
COPY native native
RUN sh native/build.sh /audio.so
RUN clang -Wall -Werror -O2 -fPIC -shared native/glx.c -o /glx.so -lGL -lX11 -ldl
RUN clang -Wall -Werror -O3 -fPIC -shared native/capture.c -o /capture.so -lX11 -lXdamage -lyuv -lturbojpeg
FROM base AS runtime
ENV HOME=/tmp PYTHONDONTWRITEBYTECODE=1
COPY backend .
COPY --from=hal /audio.so /audio18.so ./
COPY --from=hal /gralloc.so /lights.so .
COPY --from=hal /glx.so .
COPY --from=hal /capture.so .
COPY --from=hal /libspwifi.so .
COPY --from=hal /sp-ssdp .
COPY --from=hal /sp-sdcard .
COPY --from=ui /ui/dist dist
USER 1000:1000

# Single deployable image for GHCR. SDK files stay on the deployment host.
FROM runtime AS registry
USER root
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl unzip nftables util-linux \
    && rm -rf /var/lib/apt/lists/* && install -d -o 1000 -g 1000 /sdk
COPY scripts/setup-sdk.sh /app/setup-sdk.sh
USER 1000:1000

FROM debian:trixie AS sdk
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl unzip && rm -rf /var/lib/apt/lists/*
COPY scripts/setup-sdk.sh /scripts/setup-sdk.sh
RUN sh /scripts/setup-sdk.sh

FROM runtime AS local
COPY --from=sdk --chown=1000:1000 /sdk /sdk
