#!/usr/bin/env bash
# Dedicated signer builds its own trusted tool; never execute tools from package artifacts.
set -euo pipefail
: "${RUNNER_TEMP:?}"
d=$(mktemp -d "$RUNNER_TEMP/apk.XXXXXXXX")
curl -fsSL --retry 4 https://sources.openwrt.org/apk-3.0.5.tar.zst -o "$d/apk.tar.zst"
echo "bdb70571302d4baeafd4558522a49ce4c834c2acb51b954a19a3eea7f20b01b7  $d/apk.tar.zst" | sha256sum -c -
mkdir "$d/src"
tar --zstd --strip-components=1 -xf "$d/apk.tar.zst" -C "$d/src"
# Build the host counterpart independently from the same PonWrt source revision.
git -C "$d" init -q pon
git -C "$d/pon" fetch -q --depth=1 --filter=blob:none https://github.com/pbs05/ponwrt.git c2dec6dfb81255ba739eec13f186573318316fb8
git -C "$d/pon" checkout -q FETCH_HEAD -- package/system/apk/patches
cd "$d/src"
for p in "$d"/pon/package/system/apk/patches/*.patch; do patch -s -p1 < "$p"; done
sudo apt-get -qq update
sudo apt-get -qq install --no-install-recommends -y meson ninja-build libssl-dev zlib1g-dev pkg-config
VERSION=3.0.5 meson setup build -Ddefault_library=static -Dzstd=disabled -Ddocs=disabled -Dhelp=disabled -Dlua=disabled -Dpython=disabled -Dtests=disabled -Durl_backend=wget -Dcrypto_backend=openssl
meson compile -C build
test -x "$d/src/build/src/apk"
printf 'APK=%s/src/build/src/apk\n' "$d" >> "$GITHUB_ENV"
