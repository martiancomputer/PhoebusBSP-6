#!/bin/sh
# Verified upstream tools used by the management presentation. No auto-start,
# pairing, key generation, firewall mutation or VPN route changes occur here.
set -eu
OUT=${1:?rootfs staging directory required}
BSP=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
WORK="$BSP/build/ui-packages"
CROSS_COMPILE=${CROSS_COMPILE:-mips-buildroot-linux-gnu-}
mkdir -p "$WORK/dl" "$OUT/usr/bin" "$OUT/usr/sbin" "$OUT/sbin"
fetch() {
    file=$1 url=$2 sha=$3
    if ! echo "$sha  $WORK/dl/$file" | sha256sum -c - >/dev/null 2>&1; then
        curl -fL --retry 3 -o "$WORK/dl/$file" "$url"
    fi
    echo "$sha  $WORK/dl/$file" | sha256sum -c - >/dev/null
}
fetch wireguard-tools-1.0.20260223.tar.xz \
    https://git.zx2c4.com/wireguard-tools/snapshot/wireguard-tools-1.0.20260223.tar.xz \
    af459827b80bfd31b83b08077f4b5843acb7d18ad9a33a2ef532d3090f291fbf
fetch iproute2-7.3.0.tar.xz \
    https://www.kernel.org/pub/linux/utils/net/iproute2/iproute2-7.3.0.tar.xz \
    5c1789d290bba048a6135ed1ab81b0402dd0fb528d1f1421765c42b1fc3d6289
if [ ! -f "$WORK/wireguard/src/Makefile" ]; then
    mkdir -p "$WORK/wireguard"
    tar xf "$WORK/dl/wireguard-tools-1.0.20260223.tar.xz" -C "$WORK/wireguard" --strip-components=1
fi
CFLAGS='-Os -D_FILE_OFFSET_BITS=64 -D_TIME_BITS=64' \
make -C "$WORK/wireguard/src" -j4 CC="${CROSS_COMPILE}gcc" PLATFORM=linux \
    WITH_WGQUICK=no WITH_BASHCOMPLETION=no WITH_SYSTEMDUNITS=no
install -m 0755 "$WORK/wireguard/src/wg" "$OUT/usr/bin/wg"
if [ ! -f "$WORK/iproute2/Makefile" ]; then
    mkdir -p "$WORK/iproute2"
    tar xf "$WORK/dl/iproute2-7.3.0.tar.xz" -C "$WORK/iproute2" --strip-components=1
fi
(cd "$WORK/iproute2"
    CC="${CROSS_COMPILE}gcc" AR="${CROSS_COMPILE}ar" PKG_CONFIG=false ./configure
    CFLAGS='-Os -D_FILE_OFFSET_BITS=64 -D_TIME_BITS=64' \
    make -j4 CC="${CROSS_COMPILE}gcc" AR="${CROSS_COMPILE}ar" SUBDIRS='lib ip tc' SHARED_LIBS=n)
install -m 0755 "$WORK/iproute2/ip/ip" "$OUT/usr/sbin/ip-full"
install -m 0755 "$WORK/iproute2/tc/tc" "$OUT/sbin/tc"
for bin in "$OUT/usr/bin/wg" "$OUT/usr/sbin/ip-full" "$OUT/sbin/tc"; do
    "${CROSS_COMPILE}strip" "$bin"
done
TSCOMMIT=73a48057aaf5f60e4f770b398e9b7af576b01dbe
if [ ! -d "$WORK/tailscale/.git" ]; then
    git clone --depth 1 --branch v1.104.5 https://github.com/tailscale/tailscale.git "$WORK/tailscale"
fi
[ "$(git -C "$WORK/tailscale" remote get-url origin)" = https://github.com/tailscale/tailscale.git ]
[ "$(git -C "$WORK/tailscale" rev-parse HEAD)" = "$TSCOMMIT" ]
[ -z "$(git -C "$WORK/tailscale" status --porcelain)" ]
# Keep the routing features exposed by the UI. The upstream extra-small
# preset omits exit-node use, subnet advertisement and accepted routes.
TS_FEATURES=osrouter,nattraversal,useexitnode,advertiseexitnode,advertiseroutes,useroutes,routecheck,dns,health
TS_TAGS=$(cd "$WORK/tailscale" && GOWORK=off GOTOOLCHAIN=local \
    go run ./cmd/featuretags --min --add="$TS_FEATURES")
TS_TAGS="$TS_TAGS,ts_include_cli"
TS_CACHE=$(printf '%s\n%s\n' "$TS_TAGS" "$(go version)" | sha256sum | cut -d' ' -f1)
TS_MARKER="$WORK/.tailscale-routing-$TSCOMMIT-$TS_CACHE"
if [ ! -f "$TS_MARKER" ] || [ ! -x "$WORK/tailscaled" ]; then
    (cd "$WORK/tailscale"
        CGO_ENABLED=0 GOOS=linux GOARCH=mips GOMIPS=softfloat GOWORK=off \
            GOTOOLCHAIN=local TAGS="$TS_TAGS" \
            ./build_dist.sh --strip -o "$WORK/tailscaled.next" ./cmd/tailscaled)
    mv "$WORK/tailscaled.next" "$WORK/tailscaled"
    touch "$TS_MARKER"
fi
# Never reuse a cached executable that omits a required routing feature.
TS_METADATA=$(go version -m "$WORK/tailscaled")
case "$TS_METADATA" in
    *ts_omit_useexitnode*|*ts_omit_advertiseexitnode*|*ts_omit_advertiseroutes*|*ts_omit_useroutes*|*ts_omit_osrouter*|*ts_omit_dns,*|*ts_omit_health,*)
        echo 'Refusing Tailscale executable with routing features omitted' >&2
        exit 1 ;;
esac
install -m 0755 "$WORK/tailscaled" "$OUT/usr/sbin/tailscaled"
ln -sfn ../sbin/tailscaled "$OUT/usr/bin/tailscale"
mkdir -p "$OUT/usr/share/router-mgmt"
cat > "$OUT/usr/share/router-mgmt/packages.json" <<'EOF'
{"wireguard_tools":"1.0.20260223","iproute2":"7.3.0","tailscale":"1.104.5","tailscale_features":["osrouter","nattraversal","useexitnode","advertiseexitnode","advertiseroutes","useroutes","routecheck","dns","health"],"tailscale_autostart":false,"vpn_routes_changed":false,"ntp":"BusyBox outbound client, enabled by default","iw":"6.17","ipset":"7.24","ppp":"2.5.4","dhcpcd":"10.5.2","radvd":"2.21","ca_bundle":"Mozilla 2026-10-20"}
EOF

"$BSP/tools/build-config-packages.sh" "$OUT"
