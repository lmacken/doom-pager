#!/bin/bash
#
# sndlab-render.sh - render one sound scene through several sets of options,
# one WAV file each, on this host (the Pager binary under qemu-user).
#
# Usage: tools/sndlab-render.sh [-b BINARY] OUTDIR SCRIPT VARIANTS [sndlab args...]
#
#   SCRIPT    a scene for tools/sndlab (see sndlab.c)
#   VARIANTS  a file with one variant per line: a name, then the game's sound
#             options for it. Blank lines and # comments are skipped.
#             OUTDIR/<name>.wav and OUTDIR/<name>.log are written.
#   -b        another sndlab binary (default build/sndlab/sndlab), e.g.
#             build/sndlab/sndlab-ref
#
# Paths must be inside the repository (it is what the container mounts).
#
set -e
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BIN="$R/build/sndlab/sndlab"
if [ "$1" = "-b" ]; then BIN="$(realpath "$2")"; shift 2; fi
[ $# -ge 3 ] || { sed -n '3,16p' "$0" >&2; exit 1; }
mkdir -p "$1"
OUT="$(realpath "$1")"; SCRIPT="$(realpath "$2")"; VARIANTS="$(realpath "$3")"; shift 3
WAD="${SNDLAB_WAD:-$R/doom1.wad}"

exec podman run --rm --init --ulimit core=0 -v "$R:$R:z" -w "$OUT" \
    -e BIN="$BIN" -e WAD="$WAD" -e SCRIPT="$SCRIPT" -e OUT="$OUT" -e EXTRA="$*" pager-qemu \
    sh -c 'grep -v "^[[:space:]]*\(#\|$\)" "$1" | sed "s/[[:space:]]*$//" | xargs -P 8 -L 1 sh -c '\''
        name="$0"
        qemu-mipsel-static -cpu 24KEc "$BIN" -wad "$WAD" -script "$SCRIPT" -wav "$OUT/$name.wav" \
            $EXTRA "$@" > "$OUT/$name.log" 2>&1 || echo "FAILED: $name (see $OUT/$name.log)"
    '\''' sh "$VARIANTS"
