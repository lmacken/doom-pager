#!/bin/bash
#
# pgo-profile.sh - the profile for the profile-guided build of the engine.
#
# A compiler that knows which code runs often arranges it better: the hot
# paths in a row, the rest out of the way (-fprofile-use). What it is told
# here comes from playing. The engine is built once with counters in it
# (-fprofile-generate, with the test backend) and plays the shareware
# IWAD's three demos under qemu-user at the Pager's pace (40 ms frames,
# interpolating), the third once more as fast as it goes, and two maps
# with keys pressed at random (-monkey: dying, restarting, the menus and
# the automap, which no demo has). The counts are the profile.
#
#   tools/pgo-profile.sh [VAR=value ...]
#       make the profile if it is not there yet; print its folder
#   tools/pgo-profile.sh --into OBJDIR [VAR=value ...]
#       the same, then put it where a build into OBJDIR finds it, and print
#       the compiler options for that build (make's EXTRA_CFLAGS). The
#       objects there are removed when they were made with other counts.
#   tools/pgo-profile.sh --check LOG [FUNCTION ...]
#       after such a build: fail if its log says that the profile did not
#       fit a function other than the ones named (see below)
#   tools/pgo-profile.sh --available
#       succeed if this host can make a profile (podman and its images)
#
# VAR=value are make variables of the build the profile is for (HIRES=0).
#
# A profile is kept in build/pgo/<key>/. The key names all that the counts
# depend on: the engine's sources, the compiler, the make variables, the
# IWAD and this script. While the key is the same the profile is used as
# it is, so only a change to one of those costs the instrumented build and
# the demos again (some minutes). The three newest profiles are kept.
#
# What to know about it:
#   - Emulated runs repeat exactly, so two builds of the same sources come
#     out the same, byte for byte, here and on GitHub's runners. (The
#     .gcda files themselves differ in a time stamp.)
#   - -fprofile-partial-training: code that the demos never reach (menus,
#     the automap, DEHACKED, the other IWADs' monsters, all of the sound
#     code, since the demos play with -nosound) is compiled as it would be
#     without a profile. Left to itself the compiler would shrink it for
#     size, and it does get slower: up to 9% a frame in the suite's
#     random-input runs.
#   - The profile is of the test build, which pads its lumps (LUMP_SLACK),
#     and the device build does not. W_CacheLumpNum therefore has other
#     code than its counts describe and is compiled without them. --check
#     is told so; anything else it finds means the profile is not the
#     sources' own.
#
set -e
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$R/build/doomgeneric/doomgeneric"
SDK="$R/build/openwrt-sdk"
P="$R/build/pgo"
IWAD="$R/doom1.wad"
USE="-fprofile-use -fprofile-partial-training -fprofile-correction -Wno-missing-profile -Wno-error=coverage-mismatch"
KEEP=3

TMP=""
trap '[ -z "$TMP" ] || rm -rf "$TMP"' EXIT

say() { echo "    pgo: $*" >&2; }
die() { echo "pgo-profile.sh: $*" >&2; exit 1; }

available() {
    command -v podman >/dev/null \
        && podman image exists pager-xgcc 2>/dev/null \
        && podman image exists pager-qemu 2>/dev/null
}

# ---- --available, --check ------------------------------------------------------

case "${1:-}" in
--available)
    available
    exit
    ;;
--check)
    log="$2"; shift 2
    [ -f "$log" ] || die "no build log $log"
    bad=""
    for f in $(grep -- '-Wcoverage-mismatch' "$log" | grep -o "function '[^']*'" | cut -d"'" -f2 | sort -u); do
        case " $* " in
            *" $f "*) ;;
            *) bad="$bad $f" ;;
        esac
    done
    if [ -n "$bad" ]; then
        die "the profile does not fit:$bad (see $log). It was made from other sources than were built."
    fi
    exit 0
    ;;
esac

# ---- the key -------------------------------------------------------------------

INTO=""
if [ "${1:-}" = "--into" ]; then
    [ -n "${2:-}" ] || die "--into needs a folder"
    INTO="$2"; shift 2
fi
VARS=()
for v in "$@"; do
    case "$v" in
        PGO=*) ;;
        HEADLESS=*|OBJDIR=*|OUTPUT=*|EXTRA_CFLAGS=*|HOST=*|SANITIZE=*)
            die "$v: a profile is for the Pager's build, and sets ${v%%=*} itself" ;;
        [A-Z]*=*) VARS+=("$v") ;;
        *) die "what is '$v'? (see the top of this script)" ;;
    esac
done

[ -f "$SRC/Makefile.mipsel" ] || die "no engine source in $SRC (./build.sh fetches it)"
[ -f "$IWAD" ] || die "$IWAD is missing (the shareware IWAD)"
toolchain="$(cd "$SDK/staging_dir" 2>/dev/null && ls -d toolchain-* 2>/dev/null | head -1)"
[ -n "$toolchain" ] || die "no SDK in $SDK (./build.sh fetches it)"

KEY="$( {
    echo "$toolchain"
    echo "${VARS[*]}"
    ( cd "$SRC" && LC_ALL=C sha256sum Makefile.mipsel ./*.c ./*.h )
    sha256sum < "$IWAD"
    sha256sum < "${BASH_SOURCE[0]}"
} | sha256sum | cut -c1-16)"
PROFILE="$P/$KEY"

# ---- make it -------------------------------------------------------------------

make_profile() {
    available || die "making a profile takes podman and the images of tools/setup.sh (the engine is played under qemu-user). PGO=0 builds without a profile."
    local tmp log="$P/build.log" t0=$SECONDS n=0 dm
    TMP="$(mktemp -d)"
    tmp="$TMP"

    say "no profile yet for these sources ($KEY): making one, some minutes"
    say "the engine with counters in it (the log is build/pgo/build.log)"
    if ! "$R/tools/pager-make" OBJDIR="$P/obj" OUTPUT="$P/doom-gen" HEADLESS=1 "${VARS[@]}" \
            EXTRA_CFLAGS="-fprofile-generate -fprofile-update=single" > "$log" 2>&1; then
        grep -v "runas.so\|^\[Compiling" "$log" | tail -n 25 >&2
        die "the instrumented build failed: all of it is in $log"
    fi
    # counts of an earlier run would be added to
    rm -f "$P"/obj/*.gcda

    # (-timedemo reports its result through I_Error, so it "fails" by design)
    run() {
        n=$((n + 1))
        if ( cd "$tmp" && PAGER_EMU_TIMEOUT=900 PAGER_EMU_DIR="$tmp" "$R/tools/pager-emu" \
                "$P/doom-gen" -iwad "$IWAD" -nosound "$@" > "$tmp/out.txt" 2>&1 ) \
           || grep -aq "timed [0-9]* gametics" "$tmp/out.txt"; then
            say "played $*"
        else
            tail -n 5 "$tmp/out.txt" >&2
            die "the instrumented engine failed on: $*"
        fi
    }
    for dm in demo1 demo2 demo3; do
        run -playdemo $dm -frametime 40
    done
    run -timedemo demo3
    run -warp 1 3 -skill 4 -monkey 33 -frames 3000
    run -warp 1 6 -skill 3 -monkey 66 -frames 3000
    # ... and the view drawn straight into the panel's image, whose loops
    # the runs above never enter
    run -playdemo demo1 -frametime 40 -direct
    run -timedemo demo3 -direct
    run -timedemo demo3 -direct -truelight -translucent -brightmaps

    ls "$P"/obj/*.gcda >/dev/null 2>&1 || die "the runs left no counts in $P/obj"
    rm -rf "$PROFILE.new"
    mkdir "$PROFILE.new"
    cp "$P"/obj/*.gcda "$PROFILE.new/"
    {
        echo "key        $KEY"
        echo "made       $(date -u '+%Y-%m-%d %H:%M UTC')"
        echo "engine     $(git -C "$SRC" rev-parse --short HEAD 2>/dev/null || echo '?')$([ -n "$(git -C "$SRC" status --porcelain --untracked-files=no 2>/dev/null)" ] && echo ' +changes')"
        echo "compiler   $toolchain"
        echo "variables  ${VARS[*]:-(none)}"
        echo "runs       $n: the shareware demos at 40 ms a frame, demo3 as a timedemo, two maps with random keys; demo1 and demo3 again with -direct, demo3 with the looks on"
        echo "files      $(ls "$PROFILE.new" | wc -l)"
    } > "$PROFILE.new/profile.txt"
    mv "$PROFILE.new" "$PROFILE"
    say "$(ls "$PROFILE"/*.gcda | wc -l) files of counts in build/pgo/$KEY ($((SECONDS - t0)) s)"

    # the older ones go
    ls -dt "$P"/[0-9a-f][0-9a-f][0-9a-f][0-9a-f]*/ 2>/dev/null | tail -n +$((KEEP + 1)) | while read -r old; do
        case "$old" in "$P"/*) rm -rf "$old" ;; esac
    done
}

mkdir -p "$P"
# one at a time: two builds that start together want the same profile
exec 9> "$P/.lock"
flock 9
if [ ! -f "$PROFILE/profile.txt" ]; then
    make_profile
fi
touch "$PROFILE"

# ---- hand it out ---------------------------------------------------------------

if [ -z "$INTO" ]; then
    echo "$PROFILE"
    exit 0
fi

mkdir -p "$INTO"
if [ "$(cat "$INTO/.pgo" 2>/dev/null)" != "$KEY" ]; then
    # objects compiled with other counts, or with none, are not this build's
    rm -f "$INTO"/*.o "$INTO"/*.gcda
    cp "$PROFILE"/*.gcda "$INTO/"
    echo "$KEY" > "$INTO/.pgo"
fi
echo "$USE"
