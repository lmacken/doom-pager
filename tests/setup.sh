#!/bin/bash
#
# setup.sh - one-time setup for tests/run: build the "pager-test" podman
# image (rootless; nothing is installed on the host). Needs the pager-qemu
# image, see tools/pager-emu, and network access for Debian packages and one
# header from QEMU's repository.
#
set -e
T="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
podman image exists pager-qemu || {
    echo "the pager-qemu image is missing: see the setup lines in tools/pager-emu and tools/pager-cc" >&2
    exit 1
}
podman build -t pager-test -f "$T/emu/Containerfile" "$T/emu"
podman run --rm pager-test sh -c 'qemu-mipsel --version | head -1; gcc --version | head -1'
