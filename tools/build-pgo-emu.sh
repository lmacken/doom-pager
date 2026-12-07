#!/bin/bash
#
# build-pgo-emu.sh - profile-guided build of the native-resolution binary,
# with the profile gathered under emulation instead of on the Pager.
#
#   1. build an instrumented HEADLESS binary (-fprofile-generate)
#   2. play the built-in demos through it under qemu-user at the Pager's pace
#      (40 ms frames, interpolation on) plus two one-frame-per-tic runs
#   3. rebuild the real binary with -fprofile-use      -> doomgeneric-hires-pgo
#      and a headless one from the same profile, for    -> doomgeneric-hl-hi-pgo
#      checking that it still renders the same frames
#      (with HIRES=0: doomgeneric-sdk-pgo and doomgeneric-hl-lo-pgo)
#
# The framebuffer backend (doomgeneric_linuxvt.c) is not in the profile; it
# is compiled as usual. Takes about ten minutes. Stops at the first build
# that fails, and leaves no binary of an earlier run behind to be mistaken
# for this one's.
#
# Usage: tools/build-pgo-emu.sh [extra make variables]
#        (default HIRES=1, the native build; pass HIRES=0 for 320x200)
#
set -e
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$R/build/doomgeneric/doomgeneric"
VARS="${*:-HIRES=1}"
D2="$R/payloads/user/games/doom2/doom2.wad"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
case " $VARS " in
    *" HIRES=0 "*) DEV=doomgeneric-sdk-pgo;   HL=doomgeneric-hl-lo-pgo ;;
    *)             DEV=doomgeneric-hires-pgo; HL=doomgeneric-hl-hi-pgo ;;
esac

# build MAKE-ARGS...: quiet when it works, the end of the log when it does not
build() {
    if ! "$R/tools/pager-make" "$@" >"$TMP/build.log" 2>&1; then
        grep -v "runas.so\|^\[Compiling" "$TMP/build.log" | tail -25
        echo "BUILD FAILED: pager-make $*" >&2
        exit 1
    fi
}

cd "$SRC"
rm -rf build-pgo build-pgo-hl
rm -f doomgeneric-pgo-gen "$DEV" "$HL"
echo "== instrumented build"
build OBJDIR=build-pgo OUTPUT=doomgeneric-pgo-gen HEADLESS=1 $VARS \
    EXTRA_CFLAGS="-fprofile-generate -fprofile-update=single"

echo "== profiling runs"
run() {
    # (-timedemo reports its result through I_Error, so it "fails" by design)
    if ( cd "$TMP" && PAGER_EMU_TIMEOUT=900 PAGER_EMU_DIR="$TMP" "$R/tools/pager-emu" \
            "$SRC/doomgeneric-pgo-gen" -nosound "$@" >"$TMP/out.txt" 2>&1 ) \
       || grep -aq "timed [0-9]* gametics" "$TMP/out.txt"; then
        echo "   ok   ${*#-iwad }" | sed "s|$R/||"
    else
        echo "   FAILED: $*"; tail -3 "$TMP/out.txt"; exit 1
    fi
}
for dm in demo1 demo2 demo3; do
    run -iwad "$R/doom1.wad" -playdemo $dm -frametime 40
    [ -f "$D2" ] && run -iwad "$D2" -playdemo $dm -frametime 40
done
run -iwad "$R/doom1.wad" -timedemo demo3
[ -f "$D2" ] && run -iwad "$D2" -timedemo demo2
echo "   $(ls build-pgo/*.gcda | wc -l) profile files"

echo "== optimized builds"
USE="-fprofile-use -fprofile-correction -Wno-missing-profile"
mkdir -p build-pgo-hl && cp build-pgo/*.gcda build-pgo-hl/
rm -f build-pgo/*.o
build OBJDIR=build-pgo OUTPUT="$DEV" $VARS EXTRA_CFLAGS="$USE"
build OBJDIR=build-pgo-hl OUTPUT="$HL" HEADLESS=1 $VARS EXTRA_CFLAGS="$USE"
ls -la "$DEV" "$HL" | awk '{print "   " $5, $9}'
