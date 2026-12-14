#!/bin/bash
#
# build.sh - DOOM for the WiFi Pineapple Pager: build it, test it and put
# it on the Pager.
#
#   ./build.sh            build, then deploy if a Pager is connected
#   ./build.sh build      build the engine and put it into the payloads
#   ./build.sh test       run the regression suite on the engine's source;
#                         what follows goes to tests/run (./build.sh test --full)
#   ./build.sh deploy     copy the payloads to the Pager, without building
#   ./build.sh all        build, test, and deploy if every test passed
#   ./build.sh status     the source, the build and what is on the Pager
#   ./build.sh rollback   on the Pager, put back the engine that the last
#                         deploy replaced
#   ./build.sh update     fetch the engine's branch and move up to it
#   ./build.sh clean      remove what the build made (the SDK and the
#                         engine's source stay)
#
# The engine is the doomgeneric-pager fork, in build/doomgeneric. It is
# cloned when it is not there, and built as it is when it is: this script
# never resets it, so work in progress there is what gets built. Only
# "update" moves it, and only forwards.
#
# A VAR=value after the command goes to make: ./build.sh build HIRES=0
#
# The build is profile-guided: the compiler is told which code runs often,
# from the engine playing the shareware demos under emulation
# (tools/pgo-profile.sh has the particulars). That costs some minutes
# whenever the engine's sources have changed, and nothing while they have
# not. PGO=0 builds without it (./build.sh build PGO=0), which is quicker
# while working on the engine; so does a host that has no emulator (podman
# and the images of tools/setup.sh), and says so. PGO=1 insists. The tests
# follow the same rule (./build.sh test PGO=0), and what is packaged for
# release should be a profiled build: it is the one CI builds and tests.
#
# deploy copies the base payloads (doom, doom-deathmatch), and then the WAD
# payloads that install-wads.sh makes of what is in wads/. It copies only
# what differs, checks each copy, and refuses while DOOM runs on the Pager.
#
# Environment:
#   PAGER        where the Pager is (root@172.16.52.1)
#   DOOM_BRANCH  the branch of the fork to clone (pager)
#
# engine.rev names the engine commit that this repository goes with: the
# one the packaged binary was built from, and the one that CI tests
# (.github/workflows/tests.yml). "build" writes it; commit it with the
# payloads, and push the engine's branch first, so that GitHub has it.
#
set -e

R="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD="$R/build"
ENGINE="$BUILD/doomgeneric"         # the fork's clone
PIN="$R/engine.rev"                 # the engine commit this repository goes with
SRC="$ENGINE/doomgeneric"           # its sources and Makefile.mipsel
OUT="$BUILD/pager"                  # objects, the binary, the log
BINARY="$OUT/doomgeneric"
GAMES="$R/payloads/user/games"
PAGER="${PAGER:-${PAGER_HOST:-root@172.16.52.1}}"
DEST="/root/payloads/user/games"

SDK="$BUILD/openwrt-sdk"
SDK_URL="https://downloads.openwrt.org/releases/24.10.0/targets/ramips/mt76x8/openwrt-sdk-24.10.0-ramips-mt76x8_gcc-13.3.0_musl.Linux-x86_64.tar.zst"
TC="$SDK/staging_dir/toolchain-mipsel_24kc_gcc-13.3.0_musl/bin"
REPO="https://github.com/lmacken/doomgeneric-pager.git"
BRANCH="${DOOM_BRANCH:-pager}"

. "$R/tools/pager-lib.sh"

say() { echo "==> $*"; }
die() { echo "ERROR: $*" >&2; exit 1; }
usage() { awk 'NR > 2 { if (!/^#/) exit; print substr($0, 3) }' "$0"; }

# "<bytes> bytes, sha256 <start>" of a file
describe() {
    if [ -f "$1" ]; then
        echo "$(stat -c%s "$1") bytes, sha256 $(sha256sum "$1" | cut -c1-16)"
    else
        echo "not there"
    fi
}

# ----------------------------------------------------------------------------
# What a build needs
# ----------------------------------------------------------------------------

get_sdk() {
    if [ -x "$TC/mipsel-openwrt-linux-musl-gcc" ]; then
        return 0
    fi
    say "Downloading the OpenWrt SDK (24.10, GCC 13.3), about 400 MB"
    local tool
    for tool in curl zstd tar; do
        command -v "$tool" >/dev/null || die "$tool is needed to fetch the SDK"
    done
    mkdir -p "$BUILD"
    rm -rf "$SDK"
    curl -L --fail "$SDK_URL" -o "$BUILD/sdk.tar.zst"
    zstd -d "$BUILD/sdk.tar.zst" -o "$BUILD/sdk.tar"
    tar -xf "$BUILD/sdk.tar" -C "$BUILD"
    rm "$BUILD/sdk.tar.zst" "$BUILD/sdk.tar"
    mv "$BUILD"/openwrt-sdk-* "$SDK"
}

get_source() {
    if [ -d "$ENGINE/.git" ]; then
        return 0
    fi
    if [ -e "$ENGINE" ]; then
        die "$ENGINE is there but is not a clone of the engine: move it away"
    fi
    command -v git >/dev/null || die "git is needed to fetch the engine"
    say "Cloning the engine (branch $BRANCH)"
    mkdir -p "$BUILD"
    git clone -b "$BRANCH" --depth 1 "$REPO" "$ENGINE"
}

# "<branch> <commit>", and "+changes" when tracked files differ from it
engine_id() {
    local id
    id="$(git -C "$ENGINE" symbolic-ref -q --short HEAD || echo detached)"
    id+=" $(git -C "$ENGINE" rev-parse --short HEAD)"
    if [ -n "$(git -C "$ENGINE" status --porcelain --untracked-files=no)" ]; then
        id+=" +changes"
    fi
    echo "$id"
}

# make for the engine, with the SDK's compiler: here where this host has
# make and can run that compiler (an x86-64 program), in the pager-xgcc
# podman image otherwise.
make_engine() {
    if command -v make >/dev/null && "$TC/mipsel-openwrt-linux-musl-gcc" --version >/dev/null 2>&1; then
        (
            # The SDK's compiler wrappers preload runas.so, an x86-64
            # library that a host running them through qemu cannot load.
            # It only sets the program name in error messages.
            unset LD_PRELOAD
            export STAGING_DIR="$SDK/staging_dir"
            export PATH="$TC:$PATH"
            make -C "$SRC" -f Makefile.mipsel CC=mipsel-openwrt-linux-musl-gcc -j"$(nproc)" "$@"
        )
    elif command -v podman >/dev/null; then
        "$R/tools/pager-make" "$@"
    else
        die "nothing to build with: this host has neither a make that can run the SDK's compiler nor podman (README: Build from Source)"
    fi
}

# ----------------------------------------------------------------------------
# build
# ----------------------------------------------------------------------------

# The binary into the base payload, and the checksums of both base payloads.
# (payload.sh of each is kept by hand, there: nothing generates it.)
package() {
    local dir="$GAMES/doom" dm="$GAMES/doom-deathmatch" f
    [ -f "$dir/doom1.wad" ] || die "$dir/doom1.wad is missing"
    [ -f "$dir/payload.sh" ] || die "$dir/payload.sh is missing"
    if ! cmp -s "$BINARY" "$dir/doomgeneric"; then
        cp "$BINARY" "$dir/doomgeneric.new"
        mv "$dir/doomgeneric.new" "$dir/doomgeneric"
    fi
    chmod 755 "$dir/doomgeneric" "$dir/payload.sh"
    (cd "$dir" && sha256sum doomgeneric doom1.wad payload.sh > SHA256SUMS)

    # The deathmatch payload runs the same engine on the same WAD
    if [ -f "$dm/payload.sh" ]; then
        for f in doomgeneric doom1.wad; do
            if [ "$(readlink "$dm/$f" 2>/dev/null)" != "../doom/$f" ]; then
                rm -f "$dm/$f"
                ln -s "../doom/$f" "$dm/$f"
            fi
        done
        chmod 755 "$dm/payload.sh"
        (cd "$dm" && sha256sum payload.sh > SHA256SUMS)
    fi
    git -C "$ENGINE" rev-parse HEAD > "$PIN"
    say "Packaged: payloads/user/games/doom/doomgeneric ($(describe "$dir/doomgeneric"))"
    if [ -n "$(git -C "$ENGINE" status --porcelain --untracked-files=no)" ]; then
        echo "    the engine has changes not committed: engine.rev names $(git -C "$ENGINE" rev-parse --short HEAD) without them"
    fi
}

# Whether this build is profile-guided: PGO=1 or PGO=0 as asked, and
# otherwise yes where a profile can be made.
want_pgo() {
    case "$PGO" in
        0) return 1 ;;
        1) return 0 ;;
    esac
    if "$R/tools/pgo-profile.sh" --available; then
        return 0
    fi
    say "No emulator on this host (podman and the images of tools/setup.sh): building without a profile."
    echo "    The engine works the same and is some 5% slower at drawing a frame. It is not the build that CI tests."
    return 1
}

cmd_build() {
    get_sdk
    get_source
    local id pgo="" extra="" args=() a use
    id=$(engine_id)
    say "Building the engine: $id${MAKE_ARGS[*]:+  (${MAKE_ARGS[*]})}"
    mkdir -p "$OUT"
    # An engine from before its Makefile kept track of headers and settings
    # is built from scratch each time.
    if ! grep -q -e '-MMD' "$SRC/Makefile.mipsel"; then
        rm -rf "$OUT/obj"
    fi
    # make's EXTRA_CFLAGS is one variable: what was asked for and what the
    # profile needs go into it together
    for a in "${MAKE_ARGS[@]}"; do
        case "$a" in
            EXTRA_CFLAGS=*) extra="${a#EXTRA_CFLAGS=}" ;;
            *) args+=("$a") ;;
        esac
    done
    if want_pgo; then
        use=$("$R/tools/pgo-profile.sh" --into "$OUT/obj" "${args[@]}") \
            || die "no profile: see above (./build.sh build PGO=0 builds without one)"
        extra="$use${extra:+ $extra}"
        pgo=$(cat "$OUT/obj/.pgo")
    else
        rm -f "$OUT/obj/.pgo"
    fi
    echo "    about two minutes from scratch; the log is build/pager/build.log"
    if ! make_engine OBJDIR="$OUT/obj" OUTPUT="$BINARY" "${args[@]}" ${extra:+"EXTRA_CFLAGS=$extra"} > "$OUT/build.log" 2>&1; then
        tail -n 30 "$OUT/build.log" >&2
        die "the build failed: all of it is in $OUT/build.log"
    fi
    [ -s "$BINARY" ] || die "the build left no binary: see $OUT/build.log"
    if [ -n "$pgo" ]; then
        # (W_CacheLumpNum: see tools/pgo-profile.sh)
        "$R/tools/pgo-profile.sh" --check "$OUT/build.log" W_CacheLumpNum
    fi
    echo "$id${MAKE_ARGS[*]:+ ${MAKE_ARGS[*]}}" > "$OUT/engine"
    if [ -n "$pgo" ]; then
        echo "$pgo" > "$OUT/profile"
    else
        rm -f "$OUT/profile"
    fi
    say "Built: $(describe "$BINARY")${pgo:+, profile-guided}"
    package
}

# ----------------------------------------------------------------------------
# test
# ----------------------------------------------------------------------------

cmd_test() {
    get_sdk
    get_source
    say "Testing the engine: $(engine_id)"
    # (tests/run reads PGO from the environment: 0 tests builds without a profile)
    PGO="$PGO" "$R/tests/run" "$@"
}

# ----------------------------------------------------------------------------
# deploy, rollback
# ----------------------------------------------------------------------------

pager_ready() {
    pager_reachable "$PAGER" || die "no Pager at $PAGER (connect it, or set PAGER)"
    if pager_busy "$PAGER"; then
        die "DOOM is running on the Pager, or one of its payloads is open. Quit it first: its files would be replaced under it."
    fi
}

# put FILE REMOTE-DIR LISTING MODE
put() {
    local rc=0
    pager_sync_file "$PAGER" "$1" "$2" "$3" "$4" || rc=$?
    if [ "$rc" = 1 ]; then
        die "$(basename "$2") is not complete on the Pager"
    fi
}

cmd_deploy() {
    local dir="$GAMES/doom" dm="$GAMES/doom-deathmatch"
    [ -f "$dir/doomgeneric" ] || die "nothing to deploy: ./build.sh build first"
    if ! (cd "$dir" && sha256sum -c SHA256SUMS >/dev/null 2>&1); then
        die "payloads/user/games/doom is not what its SHA256SUMS says: ./build.sh build first"
    fi
    pager_ready

    say "Deploying to $PAGER"
    $PAGER_SSH -n "$PAGER" "mkdir -p $DEST/doom" || die "cannot make $DEST/doom on the Pager"
    local listing new old f
    listing=$(pager_listing "$PAGER" "$DEST/doom") || die "cannot read $DEST/doom on the Pager"

    echo "  doom"
    new=$(sha256sum "$dir/doomgeneric" | cut -d' ' -f1)
    old=$(echo "$listing" | sed -n 's/^\([0-9a-f]\{64\}\)  doomgeneric$/\1/p')
    if [ -n "$old" ] && [ "$old" != "$new" ]; then
        $PAGER_SSH -n "$PAGER" "cp -p $DEST/doom/doomgeneric $DEST/doom/doomgeneric.prev" \
            || die "could not keep the engine that is on the Pager"
        echo "    the engine that was there is kept as doomgeneric.prev (./build.sh rollback)"
    fi
    put "$dir/doomgeneric" "$DEST/doom" "$listing" 755
    put "$dir/doom1.wad" "$DEST/doom" "$listing" 644
    put "$dir/payload.sh" "$DEST/doom" "$listing" 755
    put "$dir/SHA256SUMS" "$DEST/doom" "$listing" 644
    $PAGER_SSH -n "$PAGER" "cd $DEST/doom && sha256sum -c SHA256SUMS >/dev/null" \
        || die "the files in $DEST/doom are not what SHA256SUMS says"

    if [ -f "$dm/payload.sh" ]; then
        echo "  doom-deathmatch"
        $PAGER_SSH -n "$PAGER" "mkdir -p $DEST/doom-deathmatch" || die "cannot make $DEST/doom-deathmatch on the Pager"
        listing=$(pager_listing "$PAGER" "$DEST/doom-deathmatch") || die "cannot read $DEST/doom-deathmatch on the Pager"
        put "$dm/payload.sh" "$DEST/doom-deathmatch" "$listing" 755
        put "$dm/SHA256SUMS" "$DEST/doom-deathmatch" "$listing" 644
        for f in doomgeneric doom1.wad; do
            if echo "$listing" | grep -qxF "link $f ../doom/$f"; then
                echo "    $f: unchanged (link to ../doom/$f)"
            else
                $PAGER_SSH -n "$PAGER" "cd $DEST/doom-deathmatch && rm -f $f && ln -s ../doom/$f $f" \
                    || die "could not link $f on the Pager"
                echo "    $f: linked to ../doom/$f"
            fi
        done
    fi
    say "The base payloads are on the Pager: Payloads > Games > DOOM"

    # The WAD payloads: made again from wads/, so that they are this
    # version's, and copied where they differ.
    if ls "$R"/wads/*.[wW][aA][dD] >/dev/null 2>&1; then
        say "WAD payloads (install-wads.sh)"
        mkdir -p "$OUT"
        PAGER="$PAGER" "$R/install-wads.sh" install > "$OUT/install-wads.log" 2>&1 \
            || { tail -n 20 "$OUT/install-wads.log" >&2; die "install-wads.sh install failed: see $OUT/install-wads.log"; }
        PAGER="$PAGER" "$R/install-wads.sh" deploy
    fi
}

cmd_rollback() {
    pager_ready
    $PAGER_SSH -n "$PAGER" "[ -f $DEST/doom/doomgeneric.prev ]" \
        || die "there is no doomgeneric.prev on the Pager to go back to"
    $PAGER_SSH -n "$PAGER" "cd $DEST/doom && mv doomgeneric doomgeneric.swap && mv doomgeneric.prev doomgeneric && mv doomgeneric.swap doomgeneric.prev" \
        || die "the swap failed: look at $DEST/doom on the Pager"
    say "The Pager runs the engine it had before the last deploy; that one is doomgeneric.prev now."
    echo "    ./build.sh rollback again swaps them back; ./build.sh deploy installs the packaged one."
}

# ----------------------------------------------------------------------------
# status, update, clean
# ----------------------------------------------------------------------------

cmd_status() {
    echo "Engine source   build/doomgeneric"
    if [ -d "$ENGINE/.git" ]; then
        echo "                $(engine_id)"
    else
        echo "                not cloned yet"
    fi

    echo "Pinned          engine.rev"
    if [ -f "$PIN" ]; then
        local pin
        pin=$(cat "$PIN")
        echo "                ${pin:0:7}"
        if [ -d "$ENGINE/.git" ] && [ "$pin" != "$(git -C "$ENGINE" rev-parse HEAD)" ]; then
            echo "                not the engine's source: ./build.sh build writes it"
        fi
        if [ -d "$ENGINE/.git" ] && ! git -C "$ENGINE" branch -r --contains "$pin" 2>/dev/null | grep -q .; then
            echo "                not on GitHub yet, as far as the last fetch knows: CI cannot test it until the engine's branch is pushed"
        fi
    else
        echo "                not there: ./build.sh build writes it"
    fi

    echo "Built           $(describe "$BINARY")"
    if [ -f "$OUT/engine" ]; then
        echo "                from $(cat "$OUT/engine")"
        if [ -d "$ENGINE/.git" ] && [ "$(cat "$OUT/engine")" != "$(engine_id)" ]; then
            echo "                the source has moved since: ./build.sh build"
        fi
        if [ -s "$OUT/profile" ]; then
            echo "                profile-guided (build/pgo/$(cat "$OUT/profile"))"
        else
            echo "                without a profile: not the build that CI tests"
        fi
    fi

    local packaged="$GAMES/doom/doomgeneric"
    echo "Packaged        $(describe "$packaged")"
    if [ -f "$packaged" ] && [ -f "$BINARY" ] && ! cmp -s "$packaged" "$BINARY"; then
        echo "                not what was built last"
    fi

    echo "On the Pager    $PAGER"
    if ! pager_reachable "$PAGER"; then
        echo "                not connected"
        return 0
    fi
    local listing there
    listing=$(pager_listing "$PAGER" "$DEST/doom") || true
    there=$(echo "$listing" | sed -n 's/^\([0-9a-f]\{64\}\)  doomgeneric$/\1/p')
    if [ -z "$there" ]; then
        echo "                no DOOM payload"
    elif [ -f "$packaged" ] && [ "$there" = "$(sha256sum "$packaged" | cut -d' ' -f1)" ]; then
        echo "                the packaged engine"
    else
        echo "                another engine (sha256 ${there:0:16})"
    fi
    if echo "$listing" | grep -q '  doomgeneric\.prev$'; then
        echo "                and the one before it (doomgeneric.prev)"
    fi
    if pager_busy "$PAGER"; then
        echo "                DOOM is running there, or one of its payloads is open"
    fi
}

cmd_update() {
    get_source
    local branch
    branch=$(git -C "$ENGINE" symbolic-ref -q --short HEAD) || die "the engine is not on a branch"
    say "Fetching the engine's branch $branch"
    git -C "$ENGINE" fetch origin "$branch" \
        || die "origin has no branch $branch (a local one, not pushed?)"
    git -C "$ENGINE" merge --ff-only FETCH_HEAD \
        || die "the engine's branch cannot simply move up to origin's: it has work of its own. Nothing was changed."
    say "The engine is at $(engine_id)"
}

cmd_clean() {
    rm -rf "$OUT" "$BUILD/pgo"
    say "Removed build/pager and the profiles in build/pgo. The SDK, the engine's source and the payloads are as they were."
}

# ----------------------------------------------------------------------------

cmd="${1:-}"
if [ $# -gt 0 ]; then
    shift
fi
MAKE_ARGS=()
REST=()
PGO="${PGO:-}"                      # 1, 0, or as the host allows
for arg in "$@"; do
    case "$arg" in
        PGO=0|PGO=1) PGO="${arg#PGO=}" ;;
        PGO=*)    echo "ERROR: $arg: PGO=0 or PGO=1" >&2; exit 2 ;;
        [A-Z]*=*) MAKE_ARGS+=("$arg") ;;
        *)        REST+=("$arg") ;;
    esac
done

case "$cmd" in
    "")
        cmd_build
        if pager_reachable "$PAGER"; then
            cmd_deploy
        else
            say "No Pager at $PAGER: built, not deployed (./build.sh deploy once it is connected)"
        fi
        ;;
    build|--no-deploy)
        cmd_build
        ;;
    test)
        cmd_test "${REST[@]}"
        ;;
    deploy|--deploy-only|--sync)
        cmd_deploy
        ;;
    all)
        cmd_build
        if ! cmd_test "${REST[@]}"; then
            die "the tests failed: nothing was deployed"
        fi
        cmd_deploy
        ;;
    status)   cmd_status ;;
    rollback) cmd_rollback ;;
    update)   cmd_update ;;
    clean|--clean) cmd_clean ;;
    -h|--help|help) usage ;;
    --local|--dev|--no-release|--sync-payloads)
        usage >&2
        echo >&2
        case "$cmd" in
            --local)         die "--local is gone: what is in build/doomgeneric is always what gets built" ;;
            --dev)           die "--dev is gone: clone another branch with DOOM_BRANCH=dev, or check one out in build/doomgeneric" ;;
            --no-release)    die "--no-release is gone: the binary alone is build/pager/doomgeneric" ;;
            --sync-payloads) die "--sync-payloads is gone: ./build.sh deploy copies every payload that differs" ;;
        esac
        ;;
    *)
        usage >&2
        exit 2
        ;;
esac
