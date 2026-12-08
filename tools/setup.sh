#!/bin/bash
#
# setup.sh - the podman images that building and testing run in. Rootless:
# nothing is installed on the host. Needs the network, once.
#
#   pager-xgcc   Debian with make and a MIPS cross compiler. tools/pager-make
#                runs the OpenWrt SDK's compiler in it, tools/pager-cc
#                Debian's own.
#   pager-qemu   the same with qemu-user, for tools/pager-emu.
#   pager-test   the same with what tests/run needs (tests/emu/Containerfile).
#
# An image that is there is left alone; --rebuild makes all three again.
#
# ./build.sh needs none of them on an x86-64 host that has make. It needs
# pager-xgcc anywhere else, and tests/run needs all three everywhere.
#
set -e
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TC="$R/build/openwrt-sdk/staging_dir/toolchain-mipsel_24kc_gcc-13.3.0_musl/bin"

rebuild=0
case "${1:-}" in
    "") ;;
    --rebuild) rebuild=1 ;;
    *) sed -n '3,15p' "$0" | cut -c3-; exit 2 ;;
esac

command -v podman >/dev/null || { echo "setup.sh: podman is not installed" >&2; exit 1; }

# image NAME <arguments of podman build>
image() {
    local name="$1"
    shift
    if [ "$rebuild" = 0 ] && podman image exists "$name"; then
        echo "$name: there already"
        return 0
    fi
    echo "$name: building"
    podman build -t "$name" "$@"
}

image pager-xgcc - <<'EOF'
FROM docker.io/library/debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends gcc-mipsel-linux-gnu make binutils-mipsel-linux-gnu
EOF

image pager-qemu - <<'EOF'
FROM localhost/pager-xgcc
RUN apt-get update && apt-get install -y --no-install-recommends qemu-user-static
EOF

image pager-test -f "$R/tests/emu/Containerfile" "$R/tests/emu"

podman run --rm pager-test sh -c 'make --version | head -1; qemu-mipsel --version | head -1; gcc --version | head -1'

# The SDK's compiler is an x86-64 program. On another kind of host the
# kernel has to be told to run such programs through qemu (binfmt_misc),
# which only a package installed on the host does.
if [ -x "$TC/mipsel-openwrt-linux-musl-gcc" ]; then
    if podman run --rm -v "$R:$R:z" pager-xgcc "$TC/mipsel-openwrt-linux-musl-gcc" --version >/dev/null 2>&1; then
        echo "The SDK's compiler runs."
    else
        echo "The SDK's compiler does not run on this host ($(uname -m))." >&2
        echo "It is an x86-64 program: install qemu-user-static (Debian, Ubuntu)" >&2
        echo "or qemu-user-static-x86 (Fedora), which registers qemu for such programs." >&2
        exit 1
    fi
else
    echo "(No SDK in build/openwrt-sdk yet: ./build.sh fetches it.)"
fi
