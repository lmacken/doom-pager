#!/bin/bash
#
# build-sndlab.sh - build tools/sndlab, the player for DOOM sound scenes.
#
#   tools/build-sndlab.sh            -> build/sndlab/sndlab
#   tools/build-sndlab.sh ref FILE.c -> build/sndlab/sndlab-ref, from an
#                                       earlier copy of the game's
#                                       i_pagersound.c (one that needs no
#                                       music code beside it), to compare the
#                                       current module's output against:
#                                         git -C build/doomgeneric show REV:doomgeneric/i_pagersound.c > old.c
#
# Both are static MIPS binaries for the Pager. On a host that cannot run
# them, tools/sndlab-render.sh renders scenes to WAV files under qemu-user.
#
# sndlab links the game's own sound code, so rebuild it whenever
# i_pagersound.c or the music code changes.
#
set -e
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
D="$R/build/doomgeneric/doomgeneric"
O="$R/build/sndlab"
mkdir -p "$O"

MUSIC=("$D/opl_pager.c" "$D/dbopl.c" "$D/opl_queue.c" "$D/i_oplmusic.c" "$D/midifile.c" "$D/mus2mid.c" "$D/memio.c")
FLAGS=(-O2 -Wall -DFEATURE_PAGER_SOUND -DNORMALUNIX -DLINUX -D_DEFAULT_SOURCE "-I$D" -march=24kec)

case "${1:-pager}" in
ref)
    [ -f "$2" ] || { echo "usage: $0 ref FILE.c   (an earlier i_pagersound.c)" >&2; exit 1; }
    case "$(realpath "$2")" in
        "$R"/*) ;;
        *) echo "$2 must be inside $R (it is what the compiler's container sees)." >&2; exit 1 ;;
    esac
    "$R/tools/pager-cc" "${FLAGS[@]}" -o "$O/sndlab-ref" "$R/tools/sndlab.c" "$(realpath "$2")" -lm
    echo "built $O/sndlab-ref"
    ;;
pager)
    "$R/tools/pager-cc" "${FLAGS[@]}" -o "$O/sndlab" "$R/tools/sndlab.c" \
        "$D/i_pagersound.c" "${MUSIC[@]}" -lm
    echo "built $O/sndlab"
    ;;
asan)
    # For this machine, with the address and undefined-behaviour sanitizers:
    # what a WAD's lumps can do to the code that reads them (tests/run
    # --asan). The compiler of the test suite's image.
    podman run --rm --init -v "$R:$R:z" -w "$R" pager-test gcc -O1 -g -fno-omit-frame-pointer \
        -fsanitize=address,undefined "${FLAGS[@]:0:${#FLAGS[@]}-1}" -o "$O/sndlab-asan" \
        "$R/tools/sndlab.c" "$D/i_pagersound.c" "${MUSIC[@]}" -lm -lpthread
    echo "built $O/sndlab-asan"
    ;;
*)
    echo "usage: $0 [pager | asan | ref FILE.c]" >&2
    exit 1
    ;;
esac
