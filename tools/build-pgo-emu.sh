#!/bin/bash
#
# build-pgo-emu.sh - a profile-guided build of the engine beside the plain
# one, for comparing the two on the Pager (tools/make-lab-payloads.sh takes
# it as doom-native-pgo, tools/bench-lab.sh times it).
#
# ./build.sh build is profile-guided itself now and does not need this.
# The profile is the same one: tools/pgo-profile.sh makes it and has the
# particulars. This leaves, in the engine's folder:
#
#   doomgeneric-hires-pgo    the device binary
#   doomgeneric-hl-hi-pgo    the same code with the test backend, to check
#                            under emulation that it draws the same frames
#   (with HIRES=0: doomgeneric-sdk-pgo and doomgeneric-hl-lo-pgo)
#
# Usage: tools/build-pgo-emu.sh [extra make variables]
#        (default HIRES=1, the native build; pass HIRES=0 for 320x200)
#
set -e
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$R/build/doomgeneric/doomgeneric"
VARS="$*"                           # (none: the native build, as ./build.sh builds it)
case " $VARS " in
    *" HIRES=0 "*) DEV=doomgeneric-sdk-pgo;   HL=doomgeneric-hl-lo-pgo ;;
    *)             DEV=doomgeneric-hires-pgo; HL=doomgeneric-hl-hi-pgo ;;
esac

# build LOG MISFITS MAKE-ARGS...: quiet when it works, the end of the log
# when it does not
build() {
    local log="$1" misfits="$2"; shift 2
    if ! "$R/tools/pager-make" "$@" > "$log" 2>&1; then
        grep -v "runas.so\|^\[Compiling" "$log" | tail -25
        echo "BUILD FAILED: pager-make $*" >&2
        exit 1
    fi
    # shellcheck disable=SC2086
    "$R/tools/pgo-profile.sh" --check "$log" $misfits
}

cd "$SRC"
# no binary of an earlier run is left to be mistaken for this one's
rm -f "$DEV" "$HL"
# shellcheck disable=SC2086
USE="$("$R/tools/pgo-profile.sh" --into "$SRC/build-pgo" $VARS)"
# shellcheck disable=SC2086
"$R/tools/pgo-profile.sh" --into "$SRC/build-pgo-hl" $VARS > /dev/null
echo "== profile-guided builds"
# shellcheck disable=SC2086
build "$SRC/build-pgo/build.log" W_CacheLumpNum OBJDIR=build-pgo OUTPUT="$DEV" $VARS EXTRA_CFLAGS="$USE"
# shellcheck disable=SC2086
build "$SRC/build-pgo-hl/build.log" "" OBJDIR=build-pgo-hl OUTPUT="$HL" HEADLESS=1 $VARS EXTRA_CFLAGS="$USE"
ls -la "$DEV" "$HL" | awk '{print "   " $5, $9}'
