#!/bin/bash
# The WADs for DOOM on the WiFi Pineapple Pager.
#
# Every WAD in wads/ here goes into the wads/ folder of the DOOM payload on
# the Pager, and that is all there is to installing one: the payload lists
# what it finds there (payloads/user/games/doom/payload.sh), under the
# game's name if it is one everybody knows and under the file's name if it
# is not. A WAD nobody has heard of is copied like any other.
#
# Nobody needs this script for that: a WAD copied into that folder by hand
# is installed just as well,
#   scp sunlust.wad root@172.16.52.1:/root/payloads/user/games/doom/wads/
# What the script adds: all of wads/ in one go, only what is not there yet,
# each copy checked, and an older install folded in.
#
# Usage:
#   ./install-wads.sh list             what is in wads/, and what becomes of each
#   ./install-wads.sh deploy           copy them to the Pager: only what is not
#                                      there yet, each copy checked
#   ./install-wads.sh identify [FILE]  say what a WAD is (all of wads/ without FILE)
#
# An install from before there was one payload had a payload for each WAD
# (DOOM II, Plutonia, ...) and one for deathmatch. deploy moves their WADs
# and saved games into the DOOM payload and removes those payloads: all of
# them are in the DOOM payload's list now.
#
# Environment:
#   PAGER   where the Pager is (root@172.16.52.1)

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
WADS_DIR="$SCRIPT_DIR/wads"
PAGER="${PAGER:-root@172.16.52.1}"
DOOM_DEST="/root/payloads/user/games/doom"

. "$SCRIPT_DIR/tools/pager-lib.sh"

# ============================================================================
# Known WAD SHA256 checksums for identification
# Format: checksum -> "filename|type|game|edition|version|description"
# ============================================================================
declare -A WAD_DATABASE=(
    # DOOM 1 Shareware (multiple versions)
    ["1d7d43be501e67d927e415e0b8f3e29c3bf33075e859721816f652a526cac771"]="doom1.wad|IWAD|doom|shareware|1.9|DOOM Shareware v1.9"
    ["81e4c66a61893e9f1eecf6b7a51c9a04b78b27b36f6e8f3a51d0c8a0b27d5b7e"]="doom1.wad|IWAD|doom|shareware|1.8|DOOM Shareware v1.8"
    
    # The Ultimate DOOM (v1.9ud)
    ["9b07b02ab3c275a6a7570c3f73cc20d63a0e3833c409c6f8b4edae4f5af78bf0"]="doom.wad|IWAD|doom|ultimate|1.9ud|The Ultimate DOOM v1.9ud"
    
    # DOOM Registered v1.9
    ["af5aa9b40a3fbde9d8df1a6e5dbcca96e98c5b095e726f4ba3e2c4cd7c8f3c9c"]="doom.wad|IWAD|doom|registered|1.9|DOOM Registered v1.9"
    
    # DOOM BFG/Unity Edition
    ["03103e82064a960b548a98eb9656f1f30545458eb437d99475a962053b1f8fcd"]="doom.wad|IWAD|doom|bfg|BFG|DOOM (BFG/Unity Edition)"
    
    # DOOM II v1.9
    ["c3bea40570c23e511a7ed3ebcd9865f0eb91f6dbc8d7b0df57c25bdeea35c694"]="doom2.wad|IWAD|doom2|commercial|1.9|DOOM II: Hell on Earth v1.9"
    
    # DOOM II BFG/Unity Edition
    ["31740ef23994b3959800134b41aaf86b04a2847336d328af8c4ae890450630ab"]="doom2.wad|IWAD|doom2|bfg|BFG|DOOM II (BFG/Unity Edition)"
    
    # Final DOOM: TNT Evilution (Unity/modern)
    ["83c9457676380b2366e7a9f25c728a63c0688389fc3d98e8182ddfa695bb20d8"]="tnt.wad|IWAD|tnt|commercial|Unity|Final DOOM: TNT Evilution"
    ["2e9e92a07e8e50290b2dc2be5bdd45963c94d8cc3c62d0eb2a2e8e4da5e7f2dd"]="tnt.wad|IWAD|tnt|commercial|1.9|Final DOOM: TNT Evilution v1.9"
    
    # Final DOOM: Plutonia Experiment (Unity/modern)
    ["ff2bf34e2f2ec2a85e151bce0575ecb4146082b23ee6f872943aecd517a39c5a"]="plutonia.wad|IWAD|plutonia|commercial|Unity|Final DOOM: Plutonia Experiment"
    ["e37af9b41a0c87caa1e43c8ad23ad6a748ad4e4c7492f5cd30b15ebab83c26a4"]="plutonia.wad|IWAD|plutonia|commercial|1.9|Final DOOM: Plutonia Experiment v1.9"
    
    # NERVE.WAD (No Rest for the Living - BFG Edition bonus)
    ["e2eb4bd5b0e8252fa1198b2c34b5da7602015e2fe5d702a91209bc11d1fbb9f8"]="nerve.wad|PWAD|doom2|addon|1.0|No Rest for the Living"
    
    # Master Levels for DOOM II
    ["3e42d71e316a3e3e53d47860509998d63a0758eafd846171c77f218b0043eaef"]="masterlevels.wad|PWAD|doom2|addon|1.0|Master Levels for DOOM II"
    
    # SIGIL (multiple releases): the regular file, Episode 5
    ["ddc7fc24ee98b4ea1c1c24e73bd4a8a752c17bf3c19c3bfd8a18e0a5f1d0c3aa"]="sigil.wad|PWAD|doom|addon|1.21|SIGIL v1.21 by John Romero"
    ["5c58e6e024d6dd408a4b6e886340a2759283f218984b7527749a6b52788d77e8"]="sigil.wad|PWAD|doom|addon|1.23|SIGIL v1.23 by John Romero"
    ["29c3b8400657be4546eab1878e2883ffc50771c6be575677b1be5a0d0430f55d"]="sigil.wad|PWAD|doom|addon|1.23|SIGIL v1.23 by John Romero"
    
    # SIGIL Compat (takes the place of Episode 3: plays on any engine)
    ["c64c059a79e2ec68ab9ca0d5ae5ef7ef0eaba0e5c6adbef8b2ce91f05ee09f33"]="sigil_compat.wad|PWAD|doom|addon|1.21|SIGIL Compat v1.21 (Shareware)"
    ["a79416b5e1a64b2946c09dcc5704f5d1448728b1afa2d761ccc067cd9ecce2b5"]="sigil.wad|PWAD|doom|addon|1.23|SIGIL Compat v1.23 by John Romero"
    
    # SIGIL II: Episode 6, which the engine knows
    ["ab75c9352d1ae8fedb581014ec47eb09c28933a6a66e367424dff8ee2810e825"]="sigil2.wad|PWAD|doom|addon|1.0|SIGIL II v1.0 by John Romero"
    ["9cadd239ea960ad40eeb655757941313cc8cb4f5f1c07a701ac986be4710a359"]="sigil2.wad|PWAD|doom|addon|1.1|SIGIL II v1.1 by John Romero"
)

# ============================================================================
# What becomes of a file
# ============================================================================

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; NC='\033[0m'
log_ok() { echo -e "${GREEN}✓${NC} $1"; }
log_warn() { echo -e "${YELLOW}⚠${NC} $1"; }
log_error() { echo -e "${RED}✗${NC} $1"; }

get_sha256() { sha256sum "$1" 2>/dev/null | cut -d' ' -f1; }

format_size() {
    if command -v numfmt >/dev/null 2>&1; then numfmt --to=iec "$1"; else echo "$1 bytes"; fi
}

# wad_info FILE: "name on the Pager|what it is", or "|why it stays here".
# A WAD the table knows gets the name the payload knows it by; any other
# keeps its own.
wad_info() {
    local file="$1" base info name desc
    base=$(basename "$file")
    info=${WAD_DATABASE[$(get_sha256 "$file")]:-}
    if [ -n "$info" ]; then
        name=$(echo "$info" | cut -d'|' -f1)
        desc=$(echo "$info" | cut -d'|' -f6)
    else
        name=$base
        case "$(head -c 4 "$file")" in
            IWAD) desc="a game of its own (IWAD), not one this script knows" ;;
            PWAD) desc="an add-on (PWAD), not one this script knows" ;;
            *)    echo "|not a WAD"; return ;;
        esac
    fi
    case "$(echo "$name $desc" | tr 'A-Z' 'a-z')" in
        doom1.wad*) echo "|the shareware game: the DOOM payload brings it" ;;
        *compat*)   echo "|a copy for engines that know four episodes: this one does not need it" ;;
        *)          echo "$name|$desc" ;;
    esac
}

# The WADs of wads/, a line each: "file|name on the Pager|what it is". Of
# two files that are the same WAD, the first.
wad_plan() {
    local file info name seen=" "
    for file in "$WADS_DIR"/*.[wW][aA][dD]; do
        [ -f "$file" ] || continue
        info=$(wad_info "$file")
        name=${info%%|*}
        if [ -n "$name" ]; then
            case "$seen" in *" $name "*) info="|the same WAD as another file here ($name)" ;; esac
            seen="$seen$name "
        fi
        echo "$file|$info"
    done
}

# ============================================================================
# Commands
# ============================================================================

cmd_identify() {
    local file sum info
    [ $# -gt 0 ] || set -- "$WADS_DIR"/*.[wW][aA][dD]
    for file in "$@"; do
        [ -f "$file" ] || { log_error "$file: not there"; continue; }
        sum=$(get_sha256 "$file")
        info=${WAD_DATABASE[$sum]:-}
        echo "$(basename "$file")  $(format_size "$(stat -c%s "$file")")  $sum"
        if [ -n "$info" ]; then
            echo "    $(echo "$info" | cut -d'|' -f6)  ($(echo "$info" | cut -d'|' -f2), $(echo "$info" | cut -d'|' -f4))"
        else
            echo "    not in this script's table: $(head -c 4 "$file" | tr -cd 'A-Z')"
        fi
    done
}

cmd_list() {
    local line file rest name desc
    [ -d "$WADS_DIR" ] || { log_warn "there is no wads/ folder here: put WADs into $WADS_DIR"; return 0; }
    echo "In $WADS_DIR:"
    wad_plan | while IFS= read -r line; do
        file=${line%%|*}; rest=${line#*|}; name=${rest%%|*}; desc=${rest#*|}
        if [ -n "$name" ]; then
            printf "  %-22s -> wads/%-18s %s\n" "$(basename "$file")" "$name" "$desc"
        else
            printf "  %-22s    %-23s %s\n" "$(basename "$file")" "(stays here)" "$desc"
        fi
    done
}

# What an older install left on the Pager, into the DOOM payload: run there.
tidy_script() {
cat <<'REMOTE'
G=/root/payloads/user/games
D=$G/doom
mkdir -p $D/wads $D/saves || exit 1

# a WAD of a payload of its own into wads/, unless one of that name is there
wad() {
    [ -f "$G/$1" ] && [ ! -L "$G/$1" ] || return 0
    if [ -e "$D/wads/$2" ]; then return 0; fi
    mv "$G/$1" "$D/wads/$2" && echo "    $2: moved from ${1%/*}"
}
wad doom-registered/doom.wad doom.wad
wad doom2/doom2.wad doom2.wad
wad doom-tnt/tnt.wad tnt.wad
wad doom-plutonia/plutonia.wad plutonia.wad
wad doom-sigil/sigil.wad sigil.wad
wad doom-sigil2/sigil2.wad sigil2.wad
wad doom2-nerve/nerve.wad nerve.wad
wad doom2-master/masterlevels.wad masterlevels.wad

# The shareware game, which earlier releases kept beside the engine, with a
# payload that looks into wads/ first: moved there where wads/ has none,
# and gone from beside the engine when wads/ has the same file
if [ -f $D/doom1.wad ] && [ ! -L $D/doom1.wad ] && grep -q 'PAYLOAD_DIR"/wads/' $D/payload.sh; then
    if [ ! -e $D/wads/doom1.wad ]; then
        mv $D/doom1.wad $D/wads/doom1.wad && echo "    doom1.wad: moved into wads/"
    elif cmp -s $D/doom1.wad $D/wads/doom1.wad; then
        rm -f /root/payloads/user/games/doom/doom1.wad && echo "    doom1.wad: wads/ has it, the second copy beside the engine is gone"
    fi
fi

# the games saved there, into that game's folder under saves/
saves() {
    [ -d "$G/$1" ] || return 0
    for f in "$G/$1"/*; do
        [ -f "$f" ] || continue
        mkdir -p "$D/saves/$2"
        [ -e "$D/saves/$2/${f##*/}" ] || { mv "$f" "$D/saves/$2/" && echo "    saves/$2/${f##*/}: moved from ${1%%/*}"; }
    done
}
saves doom-registered/.savegame doom
saves doom2/.savegame doom2
saves doom-tnt/.savegame tnt
saves doom-plutonia/.savegame plutonia
saves doom-sigil/.savegame sigil
saves doom-sigil2/.savegame-episode6 sigil2
saves doom2-nerve/.savegame nerve
saves doom2-master/.savegame masterlevels
# (a game saved from the deathmatch payload: kept, though nothing loads it)
saves doom-deathmatch/.savegame deathmatch

# who one was in deathmatch
[ -f $G/doom-deathmatch/server.conf ] && [ ! -e $D/server.conf ] \
    && mv $G/doom-deathmatch/server.conf $D/server.conf && echo "    server.conf: moved from doom-deathmatch"

# The payloads themselves, when they are the ones this script or the
# release made, and no WAD and no saved game is left in them
for d in doom-registered doom2 doom-tnt doom-plutonia doom-sigil doom-sigil2 doom2-nerve doom2-master doom-deathmatch; do
    old="/root/payloads/user/games/${d:?}"
    [ -f "$old/payload.sh" ] || continue
    # (v6.0 and earlier made them without that line: its own header, then)
    grep -q "Generated by install-wads.sh\|^# Title: DOOM Deathmatch" "$old/payload.sh" \
        || { grep -q "^# Author: @lmacken" "$old/payload.sh" \
             && grep -q "^PAYLOAD_DIR=\"/root/payloads/user/games/$d\"" "$old/payload.sh"; } \
        || continue
    # (a copy of the shareware WAD there is not one to keep: wads/ has it)
    share=
    [ -f $D/wads/doom1.wad ] && share='! -iname doom1.wad'
    left=$(find "$old" -type f \( -iname '*.wad' -o -name '*.dsg' \) ! -iname '*compat*' $share | head -1)
    if [ -n "$left" ]; then
        echo "    $d: kept, there is still $left in it"
        continue
    fi
    rm -rf "/root/payloads/user/games/${d:?}" && echo "    $d: its payload is gone, the DOOM payload lists it"
done
true
REMOTE
}

cmd_deploy() {
    local line file rest name desc listing sum failed=0 copied=0 same=0
    pager_reachable "$PAGER" || { log_error "cannot reach $PAGER"; return 1; }
    if pager_busy "$PAGER"; then
        log_error "DOOM is running on the Pager: quit it first"
        return 1
    fi
    $PAGER_SSH -n "$PAGER" "[ -f $DOOM_DEST/payload.sh ]" \
        || { log_error "the DOOM payload is not on the Pager: ./build.sh deploy puts it there"; return 1; }

    echo "An older install, if there is one:"
    tidy_script | $PAGER_SSH "$PAGER" sh || { log_error "could not tidy up on the Pager"; return 1; }

    echo "wads/ on the Pager:"
    listing=$(pager_listing "$PAGER" "$DOOM_DEST/wads") || { log_error "cannot read $DOOM_DEST/wads"; return 1; }
    while IFS= read -r line; do
        file=${line%%|*}; rest=${line#*|}; name=${rest%%|*}; desc=${rest#*|}
        [ -n "$name" ] || continue
        sum=$(get_sha256 "$file")
        if echo "$listing" | grep -qxF "$sum  $name"; then
            echo "    $name: unchanged"
            same=$((same + 1))
        elif pager_put "$PAGER" "$file" "$DOOM_DEST/wads/$name" 644 \
             && [ "$($PAGER_SSH -n "$PAGER" "sha256sum '$DOOM_DEST/wads/$name'" 2>/dev/null | cut -d' ' -f1)" = "$sum" ]; then
            echo "    $name: copied ($(format_size "$(stat -c%s "$file")"))  $desc"
            copied=$((copied + 1))
        else
            log_error "$name: the copy failed, or is not the file that is here"
            failed=$((failed + 1))
        fi
    done < <(wad_plan)

    [ $failed = 0 ] || { log_error "$failed WAD(s) did not get there"; return 1; }
    log_ok "$copied copied, $same there already. They are in the DOOM payload's list: Payloads > Games > DOOM"
}

case "${1:-}" in
    list)      cmd_list ;;
    deploy)    cmd_deploy ;;
    identify)  shift; cmd_identify "$@" ;;
    install)   echo "There is nothing to make any more: ./install-wads.sh deploy copies the WADs to the Pager." ;;
    *)         sed -n '2,28p' "$0" | sed 's/^# \{0,1\}//' ;;
esac
