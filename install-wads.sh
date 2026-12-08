#!/bin/bash
# Install custom WADs to the WiFi Pineapple Pager
# Creates a separate payload for each WAD configuration
#
# Usage:
#   ./install-wads.sh [list|install|deploy|clean|identify]
#
# Place WAD files in the wads/ directory, then run:
#   ./install-wads.sh install
#   ./install-wads.sh deploy
#
# The payloads run the engine of the base "doom" payload, which has to be
# on the Pager already (each has a link to ../doom/doomgeneric).

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
WADS_DIR="$SCRIPT_DIR/wads"
PAYLOADS_DIR="$SCRIPT_DIR/payloads/user/games"
PAGER="${PAGER:-root@172.16.52.1}"
PAGER_DEST="/root/payloads/user/games"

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
    
    # SIGIL II: Episode 6. For an engine that does not know that episode,
    # install also converts it (tools/make-sigil2-compat.py).
    ["ab75c9352d1ae8fedb581014ec47eb09c28933a6a66e367424dff8ee2810e825"]="sigil2.wad|PWAD|doom|addon|1.0|SIGIL II v1.0 by John Romero"
    ["9cadd239ea960ad40eeb655757941313cc8cb4f5f1c07a701ac986be4710a359"]="sigil2.wad|PWAD|doom|addon|1.1|SIGIL II v1.1 by John Romero"
)

# ============================================================================
# WAD payload configurations
# Format: payload_name|iwad_pattern|pwad_pattern|title|description|hint
#   hint: a line for the payload's opening screen (may be empty; SIGIL and
#         SIGIL II have their own, see payload_choice)
# What of a PWAD goes into its payload is decided by pwad_parts, below.
# ============================================================================
declare -a WAD_CONFIGS=(
    # Base games (IWADs only)
    # Note: doom-shareware skipped - base "doom" payload already has doom1.wad
    "doom-registered|doom.wad||Ultimate DOOM|The Ultimate DOOM (Episodes 1-4)|"
    "doom2|doom2.wad||DOOM II|DOOM II: Hell on Earth|"
    "doom-tnt|tnt.wad||TNT: Evilution|Final DOOM: TNT Evilution|"
    "doom-plutonia|plutonia.wad||Plutonia|Final DOOM: Plutonia Experiment|"
    
    # Add-ons (IWAD + PWAD)
    "doom2-nerve|doom2.wad|nerve.wad|No Rest for the Living|No Rest for the Living (DOOM II expansion)|Maps 1-9 of DOOM II"
    "doom2-master|doom2.wad|masterlevels.wad|Master Levels|Master Levels for DOOM II|Maps 1-21 of DOOM II"
    "doom-sigil|doom.wad|sigil.wad|SIGIL|SIGIL by John Romero (an episode of its own in New Game)|"
    "doom-sigil2|doom.wad|sigil2.wad|SIGIL II|SIGIL II by John Romero (an episode of its own in New Game)|"
)

# What of an add-on goes into its payload: a line for each file,
#   "<name in the payload> <copy|convert> <the file in wads/>"
# and nothing when the add-on is not in wads/.
#
# SIGIL and SIGIL II can be there twice. The engine knows them as Episodes
# 5 and 6 since it took over Crispy Doom's handling of the two; its file
# then holds the words "SIGIL: Episode 5" and "SIGIL II: Episode 6", and
# the payload looks for those when it starts (the engine is the base
# payload's: it may be older or newer than this script).
#   sigil.wad          the regular SIGIL (it has E5M1): Episode 5
#   sigil-compat.wad   SIGIL_COMPAT of the same download (it has E3M1):
#                      takes the place of Episode 3, plays on any engine
#   sigil2.wad         SIGIL II as released: Episode 6
#   sigil2-compat.wad  a copy that takes the place of Episode 1, written
#                      by tools/make-sigil2-compat.py, for an older engine
# Both of SIGIL II are merged into the IWAD (-merge): it adds a flat and
# patches that plain -file does not find.
pwad_parts() {
    local pwad="$1" path
    case "$pwad" in
        sigil.wad)
            if path=$(find_sigil E5M1); then echo "sigil.wad copy $path"; fi
            if path=$(find_sigil E3M1); then echo "sigil-compat.wad copy $path"; fi
            ;;
        sigil2.wad)
            if path=$(find_wad "$pwad"); then
                echo "sigil2.wad copy $path"
                echo "sigil2-compat.wad convert $path"
            fi
            ;;
        *)
            if path=$(find_wad "$pwad"); then echo "$(basename "$path") copy $path"; fi
            ;;
    esac
    return 0
}

# The part of a payload that picks the add-on's file, for payload.sh. It
# sets PWAD (the file), HINT (a line for the opening screen) and SAVES (a
# directory for saved games, when not the usual one).
#   payload_choice plain FILE HINT
#   payload_choice sigil-both | sigil-e5 | sigil-e3 | sigil2
payload_choice() {
    case "$1" in
        plain)
            cat << CHOICE
PWAD="$2"
HINT="$3"
SAVES=""
CHOICE
            ;;
        sigil-both)
            cat << 'CHOICE'
# SIGIL is here twice: the regular file, Episode 5, for an engine that
# knows that episode (its file then holds these words), and SIGIL_COMPAT,
# which takes the place of Episode 3, for an older one. A game saved in
# the one is not a game of the other: each has its own directory.
if grep -q "SIGIL: Episode 5" ./doomgeneric; then
    PWAD="sigil.wad"
    HINT="New Game > SIGIL (5th episode)"
    SAVES=".savegame-episode5"
else
    PWAD="sigil-compat.wad"
    HINT="New Game > SIGIL (3rd episode)"
    SAVES=""
fi
CHOICE
            ;;
        sigil-e5)
            cat << 'CHOICE'
# This is the regular SIGIL, Episode 5: for an engine that knows that
# episode (its file then holds these words).
if ! grep -q "SIGIL: Episode 5" ./doomgeneric; then
    LOG red "ERROR: the DOOM engine here is too old"
    LOG red "for SIGIL as Episode 5. Install a newer"
    LOG red "DOOM payload, or SIGIL_COMPAT."
    exit 1
fi
PWAD="sigil.wad"
HINT="New Game > SIGIL (5th episode)"
SAVES=".savegame-episode5"
CHOICE
            ;;
        sigil-e3)
            cat << 'CHOICE'
# This is SIGIL_COMPAT, which takes the place of Episode 3.
PWAD="sigil-compat.wad"
HINT="New Game > SIGIL (3rd episode)"
SAVES=""
CHOICE
            ;;
        sigil2)
            cat << 'CHOICE'
# SIGIL II is here twice: as released, Episode 6, for an engine that knows
# that episode (its file then holds these words), and a copy that takes
# the place of Episode 1, for an older one. A game saved in the one is not
# a game of the other: each has its own directory.
if grep -q "SIGIL II: Episode 6" ./doomgeneric; then
    PWAD="sigil2.wad"
    HINT="New Game > SIGIL II (5th episode)"
    SAVES=".savegame-episode6"
else
    PWAD="sigil2-compat.wad"
    HINT="New Game > SIGIL II (1st episode)"
    SAVES=""
fi
CHOICE
            ;;
    esac
}

# ============================================================================
# Helper Functions
# ============================================================================

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

log_info() { echo -e "${BLUE}ℹ${NC} $1"; }
log_ok() { echo -e "${GREEN}✓${NC} $1"; }
log_warn() { echo -e "${YELLOW}⚠${NC} $1"; }
log_error() { echo -e "${RED}✗${NC} $1"; }

# Get SHA256 of a file
get_sha256() {
    sha256sum "$1" 2>/dev/null | cut -d' ' -f1
}

# Find WAD file (case-insensitive)
find_wad() {
    local wad="$1"
    # Try exact match first
    if [ -f "$WADS_DIR/$wad" ]; then
        echo "$WADS_DIR/$wad"
        return 0
    fi
    # Try case-insensitive
    local found=$(find "$WADS_DIR" -maxdepth 1 -iname "$wad" -print -quit 2>/dev/null)
    if [ -n "$found" ]; then
        echo "$found"
        return 0
    fi
    return 1
}

# Identify a WAD file by its checksum
identify_wad() {
    local wad_path="$1"
    local sha256=$(get_sha256 "$wad_path")
    
    if [ -n "${WAD_DATABASE[$sha256]:-}" ]; then
        echo "${WAD_DATABASE[$sha256]}"
        return 0
    fi
    
    # Unknown WAD - return basic info from filename
    local basename=$(basename "$wad_path")
    echo "$basename|UNKNOWN|unknown|unknown|unknown|Unknown WAD file"
    return 1
}

# Parse WAD info string
parse_wad_info() {
    local info="$1"
    local field="$2"
    
    case "$field" in
        filename) echo "$info" | cut -d'|' -f1 ;;
        type)     echo "$info" | cut -d'|' -f2 ;;
        game)     echo "$info" | cut -d'|' -f3 ;;
        edition)  echo "$info" | cut -d'|' -f4 ;;
        version)  echo "$info" | cut -d'|' -f5 ;;
        desc)     echo "$info" | cut -d'|' -f6 ;;
    esac
}

# Is there a lump of this name in the WAD?
wad_has_lump() {
    python3 - "$1" "$2" <<'PY'
import struct, sys
d = open(sys.argv[1], "rb").read()
n, off = struct.unpack_from("<II", d, 4)
names = {d[off + 16 * i + 8:off + 16 * i + 16].split(b"\0")[0].decode("latin1").upper()
         for i in range(n)}
sys.exit(0 if sys.argv[2].upper() in names else 1)
PY
}

# The SIGIL file in wads/ that has this map: E5M1 for the regular one, E3M1
# for SIGIL_COMPAT. As sigil.wad or sigil_compat.wad, or under the names of
# the download. Without python3 there is no looking inside: sigil.wad is
# then taken for SIGIL_COMPAT, as this script always did.
find_sigil() {
    local lump="$1" pattern f
    if ! command -v python3 >/dev/null; then
        [ "$lump" = E3M1 ] && find_wad sigil.wad
        return
    fi
    for pattern in sigil.wad sigil_compat.wad 'sigil_v*.wad' 'sigil_compat_v*.wad'; do
        while IFS= read -r f; do
            if wad_has_lump "$f" "$lump"; then
                echo "$f"
                return 0
            fi
        done < <(find "$WADS_DIR" -maxdepth 1 -type f -iname "$pattern" 2>/dev/null | sort)
    done
    return 1
}

# Why an add-on that is in wads/ cannot be installed; prints nothing when
# it can. (The argument is the name the configurations know it by.)
pwad_problem() {
    local pwad="$1" path
    command -v python3 >/dev/null || return 0      # cannot look: let it through
    case "$pwad" in
        sigil.wad)
            if path=$(find_wad "$pwad") && ! wad_has_lump "$path" E5M1 && ! wad_has_lump "$path" E3M1; then
                echo "neither the regular SIGIL (no E5M1) nor SIGIL_COMPAT (no E3M1)"
            fi
            ;;
        sigil2.wad)
            if path=$(find_wad "$pwad") && ! wad_has_lump "$path" E6M1; then
                echo "not SIGIL II as released (no E6M1)"
            fi
            ;;
    esac
    return 0
}

# A line about one file of an add-on's payload, for the list.
pwad_part_note() {
    local file="$1" src="$2" what
    what="$(basename "$src") (v$(parse_wad_info "$(identify_wad "$src")" version))"
    case "$file" in
        sigil.wad)         echo "$what: Episode 5, with an engine that knows it" ;;
        sigil-compat.wad)  echo "$what: in the place of Episode 3, with any engine" ;;
        sigil2.wad)        echo "$what: Episode 6, with an engine that knows it" ;;
        sigil2-compat.wad) echo "$what, converted: in the place of Episode 1, with an older engine" ;;
        *)                 echo "$what" ;;
    esac
}

# cp, unless the file is there already and the same. A link in the way goes
# first: cp would write through it, into the file of another payload.
copy_if_changed() {
    [ -L "$2" ] && rm -f "$2"
    cmp -s "$1" "$2" 2>/dev/null || cp "$1" "$2"
}

# Format file size
format_size() {
    local size=$1
    if command -v numfmt &>/dev/null; then
        numfmt --to=iec "$size"
    else
        echo "$size bytes"
    fi
}

# ============================================================================
# Commands
# ============================================================================

usage() {
    cat << EOF
DOOM WAD Installation Tool for WiFi Pineapple Pager

Usage: $0 <command>

Commands:
  list      Show available WAD configurations and their status
  identify  Scan and identify all WADs in the wads/ directory
  install   Create payload directories for available WAD combinations
  deploy    Copy the installed payloads to the Pager (SSH): only files that
            differ, each checked afterwards. Run it again to check an install.
  clean     Remove all generated WAD payload directories

The Pager is \$PAGER (now: $PAGER).

WAD Directory: $WADS_DIR

Supported IWADs:
  doom1.wad     - DOOM Shareware (Episode 1 only)
  doom.wad      - The Ultimate DOOM / DOOM Registered (Episodes 1-4)
  doom2.wad     - DOOM II: Hell on Earth
  tnt.wad       - Final DOOM: TNT Evilution
  plutonia.wad  - Final DOOM: Plutonia Experiment

Supported PWADs:
  nerve.wad        - No Rest for the Living (requires doom2.wad)
  masterlevels.wad - Master Levels (requires doom2.wad)
  sigil.wad        - SIGIL (requires doom.wad): the regular file, SIGIL_COMPAT
                     (as sigil_compat.wad) or both; the names of the download
                     (SIGIL_V1_23.wad, SIGIL_COMPAT_V1_23.wad) are found too
  sigil2.wad       - SIGIL II (requires doom.wad)

Notes:
  - The payloads run the engine of the base "doom" payload on the Pager, and
    look at it when they start. A newer engine knows SIGIL and SIGIL II as
    Episodes 5 and 6 and No Rest for the Living as a game of its own; an
    older one knows four episodes and DOOM II. 'deploy' says which is there.
  - SIGIL: the regular file is Episode 5, for the newer engine. SIGIL_COMPAT
    takes the place of Episode 3 and plays on any. With both in wads/ the
    payload has both and picks.
  - SIGIL II is Episode 6 with the newer engine. For an older one the payload
    also has a copy converted to take the place of Episode 1
    (tools/make-sigil2-compat.py says why Episode 1, and what stays DOOM's).
  - Games saved in SIGIL or SIGIL II as an episode of its own are kept apart
    from those of the copy in another episode's place (.savegame-episode5
    and .savegame-episode6 in the payload, beside .savegame).
  - No Rest for the Living and the Master Levels take the place of the first
    maps of DOOM II. The newer engine knows No Rest for the Living by its
    file name (nerve.wad) and gives it its own level names, par times, music,
    skies, secret level (from map 4) and ending (after map 8). With an older
    engine, and for the Master Levels, what happens between maps is DOOM II's.
EOF
}

# Identify all WADs in the directory
cmd_identify() {
    echo "=== Scanning WAD Files ==="
    echo ""
    
    local count=0
    local wad
    
    for wad in "$WADS_DIR"/*.wad "$WADS_DIR"/*.WAD; do
        [ -f "$wad" ] || continue
        ((count++)) || true
        
        local basename=$(basename "$wad")
        local size=$(stat -c%s "$wad" 2>/dev/null || stat -f%z "$wad" 2>/dev/null || echo "0")
        local sha256=$(get_sha256 "$wad")
        local info
        info=$(identify_wad "$wad") || true
        
        local type=$(parse_wad_info "$info" type)
        local edition=$(parse_wad_info "$info" edition)
        local version=$(parse_wad_info "$info" version)
        local desc=$(parse_wad_info "$info" desc)
        
        if [ "$type" = "UNKNOWN" ]; then
            log_warn "$basename"
            echo "       Size: $(format_size "$size")"
            echo "       SHA256: ${sha256:0:16}..."
            echo "       Status: Unknown WAD (not in database)"
        else
            log_ok "$basename"
            echo "       Type: $type ($edition)"
            echo "       Version: $version"
            echo "       Description: $desc"
            echo "       SHA256: ${sha256:0:16}..."
        fi
        echo ""
    done
    
    if [ "$count" -eq 0 ]; then
        log_warn "No WAD files found in $WADS_DIR"
        echo ""
        echo "Place your WAD files there, then run: $0 identify"
    else
        echo "Found $count WAD file(s)"
    fi
}

# The configurations, base games (doom-registered, doom2) first: the others
# link to their IWADs.
ordered_configs() {
    local config name
    for config in "${WAD_CONFIGS[@]}"; do
        IFS='|' read -r name _ <<< "$config"
        case "$name" in doom-registered|doom2) echo "$config" ;; esac
    done
    for config in "${WAD_CONFIGS[@]}"; do
        IFS='|' read -r name _ <<< "$config"
        case "$name" in doom-registered|doom2) ;; *) echo "$config" ;; esac
    done
}

# List available configurations
cmd_list() {
    echo "=== WAD Payload Configurations ==="
    echo ""
    
    local config
    for config in "${WAD_CONFIGS[@]}"; do
        IFS='|' read -r name iwad pwad title desc hint <<< "$config"
        
        # Check IWAD
        local iwad_path
        iwad_path=$(find_wad "$iwad") || true
        local iwad_ok=false
        local iwad_info=""
        
        if [ -n "$iwad_path" ]; then
            iwad_ok=true
            iwad_info=$(identify_wad "$iwad_path") || true
        fi
        
        # Check PWAD if needed
        local pwad_ok=true
        local parts=""
        local problem=""
        if [ -n "$pwad" ]; then
            parts=$(pwad_parts "$pwad")
            problem=$(pwad_problem "$pwad")
            [ -n "$parts" ] || pwad_ok=false
        fi
        
        # Display status
        if $iwad_ok && $pwad_ok && [ -z "$problem" ]; then
            log_ok "$title ($name)"
            echo "    $desc"
            
            local iwad_edition=$(parse_wad_info "$iwad_info" edition)
            echo "    IWAD: $iwad ($iwad_edition)"
            
            if [ -n "$pwad" ]; then
                local file how src
                while read -r file how src; do
                    echo "    PWAD: $(pwad_part_note "$file" "$src")"
                done <<< "$parts"
            fi
            
        else
            log_error "$title ($name)"
            if ! $iwad_ok; then
                echo "    Missing IWAD: $iwad"
            fi
            if [ -n "$pwad" ] && ! $pwad_ok; then
                echo "    Missing PWAD: $pwad"
            fi
            if [ -n "$problem" ]; then
                echo "    $pwad: $problem"
            fi
        fi
        echo ""
    done
}

# Create payload for a WAD configuration
create_payload() {
    local name="$1"
    local iwad="$2"
    local pwad="$3"
    local title="$4"
    local desc="$5"
    local hint="$6"
    
    local payload_dir="$PAYLOADS_DIR/$name"
    mkdir -p "$payload_dir"
    
    # Find WAD paths
    local iwad_path
    iwad_path=$(find_wad "$iwad") || return 1
    local iwad_basename=$(basename "$iwad_path")
    
    # The add-on's files (pwad_parts), and how the payload picks among them
    local parts="" pwad_names="" pwad_opt="-file" choice=""
    local file how src
    if [ -n "$pwad" ]; then
        parts=$(pwad_parts "$pwad")
        [ -n "$parts" ] || return 1
        pwad_names=$(echo "$parts" | cut -d' ' -f1)
        case "$pwad_names" in
            sigil2.wad*)                   choice=$(payload_choice sigil2); pwad_opt="-merge" ;;
            "sigil.wad"$'\n'"sigil-compat.wad") choice=$(payload_choice sigil-both) ;;
            sigil.wad)                     choice=$(payload_choice sigil-e5) ;;
            sigil-compat.wad)              choice=$(payload_choice sigil-e3) ;;
            *)                             choice=$(payload_choice plain "$pwad_names" "$hint") ;;
        esac
    fi
    
    # WAD files of an earlier install that this one does not use
    local old
    for old in "$payload_dir"/*.wad "$payload_dir"/*.WAD; do
        [ -e "$old" ] || [ -L "$old" ] || continue
        file=$(basename "$old")
        if [ "$file" != "$iwad_basename" ] && ! echo "$pwad_names" | grep -qxF "$file"; then
            rm -f "$old"
            log_info "$name: removed $file (not used any more)"
        fi
    done
    
    # The engine is the base doom payload's, on the Pager
    ln -sfn ../doom/doomgeneric "$payload_dir/doomgeneric"
    
    # Handle IWAD: symlink to base payloads to save space, or copy if this IS the base
    if [ "$iwad_basename" = "doom.wad" ] && [ "$name" != "doom-registered" ]; then
        # Symlink to doom-registered payload
        ln -sfn ../doom-registered/doom.wad "$payload_dir/doom.wad"
    elif [ "$iwad_basename" = "doom2.wad" ] && [ "$name" != "doom2" ]; then
        # Symlink to doom2 payload
        ln -sfn ../doom2/doom2.wad "$payload_dir/doom2.wad"
    else
        # This is a base payload or unique IWAD - copy the file
        copy_if_changed "$iwad_path" "$payload_dir/$iwad_basename"
    fi
    
    # PWAD files (these are unique per payload)
    while read -r file how src; do
        [ -n "$file" ] || continue
        if [ "$how" = convert ]; then
            local tmp="$payload_dir/.$file.new"
            if ! python3 "$SCRIPT_DIR/tools/make-sigil2-compat.py" "$src" "$tmp" >/dev/null; then
                rm -f "$tmp"
                log_error "$name: could not convert $(basename "$src")"
                return 1
            fi
            copy_if_changed "$tmp" "$payload_dir/$file"
            rm -f "$tmp"
        else
            copy_if_changed "$src" "$payload_dir/$file"
        fi
    done <<< "$parts"
    
    # Generate payload.sh. With an add-on, its first part sets PWAD, HINT
    # and SAVES (payload_choice); these two lines of it use them.
    local check_wads="\"$iwad_basename\"" load=""
    if [ -n "$pwad" ]; then
        check_wads+=' "$PWAD"'
        load=" $pwad_opt \"\$PAYLOAD_DIR/\$PWAD\" \${SAVES:+-savedir \"\$PAYLOAD_DIR/\$SAVES\"}"
    fi
    {
        cat << PAYLOAD
#!/bin/bash
# Title: $title
# Description: $desc
# Author: @lmacken
# Version: 2.0
# Category: Games
#
# Generated by install-wads.sh. The engine is the base DOOM payload's
# (../doom/doomgeneric); games saved here are kept here, in .savegame/.

PAYLOAD_DIR="/root/payloads/user/games/$name"

cd "\$PAYLOAD_DIR" || { LOG red "ERROR: \$PAYLOAD_DIR not found"; exit 1; }
[ -f ./doomgeneric ] || { LOG red "ERROR: doomgeneric not found (is the DOOM payload installed?)"; exit 1; }
chmod +x ./doomgeneric

${choice:-HINT=\"$hint\"}

for wad in $check_wads; do
    [ -f "\$wad" ] || { LOG red "ERROR: \$wad not found"; exit 1; }
done

LOG "$title
\${HINT:+
\$HINT
}
D-pad=Move  Red=Fire  Power=Weapon
Green+Up=Use  Green+L/R=Strafe
Green+Pwr=Save  Red+Pwr=Load
Red+Green=Menu

Press any button to start..."
WAIT_FOR_INPUT >/dev/null 2>&1
LOG "Loading $title..."

PAYLOAD
        pager_payload_takeover
        cat << PAYLOAD

# (extras.cfg: what is changed on the "Pager extras" page of the Options
# menu, kept in one place for every DOOM payload)
./doomgeneric -iwad "\$PAYLOAD_DIR/$iwad_basename"$load -nomusic -features /root/payloads/user/games/doom/extras.cfg >/tmp/doom.log 2>&1
# restore, above, runs as the script ends
exit 0
PAYLOAD
    } > "$payload_dir/payload.sh"
    
    chmod +x "$payload_dir/payload.sh"
    
    # Create SHA256SUMS
    (cd "$payload_dir" && sha256sum *.wad *.WAD payload.sh 2>/dev/null > SHA256SUMS) || true
    
    log_ok "Created: $name"
}

# Install all available configurations
cmd_install() {
    echo "=== Installing WAD Payloads ==="
    echo ""
    
    local installed=0
    local skipped=0
    local failed=0
    local config
    
    while read -r config; do
        IFS='|' read -r name iwad pwad title desc hint <<< "$config"
        
        # Skip base doom payloads (handled by build.sh)
        if [ "$name" = "doom" ] || [ "$name" = "doom-deathmatch" ]; then
            continue
        fi
        
        # Check if WADs exist
        local iwad_path
        iwad_path=$(find_wad "$iwad") || true
        local can_install=true
        
        if [ -z "$iwad_path" ]; then
            can_install=false
        fi
        
        if [ -n "$pwad" ]; then
            local parts problem
            parts=$(pwad_parts "$pwad")
            if [ -z "$parts" ]; then
                can_install=false
            else
                problem=$(pwad_problem "$pwad")
                if [ -n "$problem" ]; then
                    log_warn "$name: $pwad: $problem"
                    can_install=false
                elif echo "$parts" | grep -q " convert " && ! command -v python3 >/dev/null; then
                    log_warn "$name: python3 is needed to convert $pwad"
                    can_install=false
                fi
            fi
        fi
        
        if $can_install; then
            if create_payload "$name" "$iwad" "$pwad" "$title" "$desc" "$hint"; then
                ((installed++)) || true
            else
                ((failed++)) || true
            fi
        else
            ((skipped++)) || true
        fi
    done < <(ordered_configs)
    
    echo ""
    echo "Installed: $installed payload(s)"
    [ "$skipped" -gt 0 ] && echo "Skipped: $skipped (missing or unusable WADs: see '$0 list')"
    [ "$failed" -gt 0 ] && { echo "Failed: $failed"; exit 1; }
    echo ""
    echo "To deploy to Pager: $0 deploy"
}

# deploy_file NAME LOCAL-PATH REMOTE-DIR LISTING: one file of a payload.
# LISTING is what is in REMOTE-DIR already ("<sha256>  <name>" a line).
# Says what it did; fails when the copy on the Pager is not the file.
deploy_file() {
    local file="$1" src="$2" dest="$3" listing="$4"
    local sum mode=644
    sum=$(get_sha256 "$src")
    [ -x "$src" ] && mode=755
    if echo "$listing" | grep -qxF "$sum  $file"; then
        echo "    $file: unchanged"
        return 0
    fi
    if ! pager_put "$PAGER" "$src" "$dest/$file" "$mode"; then
        log_error "$file: copy failed"
        return 1
    fi
    if [ "$($PAGER_SSH -n "$PAGER" "sha256sum '$dest/$file'" 2>/dev/null | cut -d' ' -f1)" != "$sum" ]; then
        log_error "$file: the copy on the Pager is not the same as the file here"
        return 1
    fi
    echo "    $file: copied ($(format_size "$(stat -c%s "$src")"))"
    return 2
}

# How a payload will play with the engine that is on the Pager. KNOWS: the
# words found in that engine's file, a line each (see pwad_parts).
deploy_note() {
    local name="$1" dir="$2" knows="$3"
    case "$name" in
        doom-sigil)
            if [ -e "$dir/sigil.wad" ] && echo "$knows" | grep -qxF "SIGIL: Episode 5"; then
                echo "    with the engine there: Episode 5"
            elif [ -e "$dir/sigil-compat.wad" ]; then
                echo "    with the engine there: in the place of Episode 3"
            else
                log_warn "$name: the engine on the Pager is too old for SIGIL as Episode 5, and the payload will say so. Install a newer DOOM payload, or put SIGIL_COMPAT into $WADS_DIR as well."
            fi
            ;;
        doom-sigil2)
            if echo "$knows" | grep -qxF "SIGIL II: Episode 6"; then
                echo "    with the engine there: Episode 6"
            else
                echo "    with the engine there (an older one): in the place of Episode 1"
            fi
            ;;
        doom2-master)
            # (the order of its maps, their names, skies and music, the
            # secret level and the ending are in the WAD's UMAPINFO lump)
            if echo "$knows" | grep -qxF "UMAPINFO: "; then
                echo "    with the engine there: a game of its own"
            else
                echo "    with the engine there (an older one): as maps 1-21 of DOOM II, with its names and its rules between maps"
            fi
            ;;
        doom2-nerve)
            if echo "$knows" | grep -qxF "No Rest For The Living"; then
                echo "    with the engine there: a game of its own"
            else
                echo "    with the engine there (an older one): as maps 1-9 of DOOM II, with its rules between maps"
            fi
            ;;
    esac
}

# Deploy to Pager
cmd_deploy() {
    echo "=== Deploying WAD Payloads to Pager ==="
    echo ""
    
    if ! pager_reachable "$PAGER"; then
        log_error "Cannot connect to $PAGER"
        echo "Make sure the Pager is connected and accessible."
        exit 1
    fi
    if pager_busy "$PAGER"; then
        log_error "DOOM is running on the Pager, or one of its payloads is open"
        echo "Quit it first: its files would be replaced under it."
        exit 1
    fi
    if ! $PAGER_SSH -n "$PAGER" "[ -f $PAGER_DEST/doom/doomgeneric ]"; then
        log_error "The DOOM payload is not on the Pager ($PAGER_DEST/doom/doomgeneric)"
        echo "The WAD payloads run its engine: install it first."
        exit 1
    fi

    # What that engine knows: the payloads look for the same words when they start
    local knows
    knows=$($PAGER_SSH -n "$PAGER" "for w in 'SIGIL: Episode 5' 'SIGIL II: Episode 6' 'No Rest For The Living' 'UMAPINFO: '; do grep -q \"\$w\" $PAGER_DEST/doom/doomgeneric && echo \"\$w\"; done; true")
    
    local deployed=0
    local copied=0
    local failed=0
    local config
    
    while read -r config; do
        IFS='|' read -r name iwad pwad title desc hint <<< "$config"
        local payload_dir="$PAYLOADS_DIR/$name"
        local dest="$PAGER_DEST/$name"
        
        # Skip if not installed locally
        [ -f "$payload_dir/payload.sh" ] || continue
        
        log_info "Deploying $name..."
        
        # What is there already: a checksum for each file, "link <name> <target>" for each link
        local listing
        if ! listing=$($PAGER_SSH -n "$PAGER" "mkdir -p '$dest' && cd '$dest' && for f in * .[!.]*; do if [ -L \"\$f\" ]; then echo \"link \$f \$(readlink \"\$f\")\"; elif [ -f \"\$f\" ]; then sha256sum \"\$f\"; fi; done"); then
            log_error "$name: cannot read $dest on the Pager"
            ((failed++)) || true
            continue
        fi
        
        # Everything of the payload: files are copied when they differ, links made again
        local bad=0
        local path file
        for path in "$payload_dir"/*.wad "$payload_dir"/*.WAD "$payload_dir/doomgeneric" \
                    "$payload_dir/SHA256SUMS" "$payload_dir/payload.sh"; do
            [ -e "$path" ] || [ -L "$path" ] || continue
            file=$(basename "$path")
            if [ -L "$path" ]; then
                local target
                target=$(readlink "$path")
                if echo "$listing" | grep -qxF "link $file $target"; then
                    echo "    $file: unchanged (link to $target)"
                elif $PAGER_SSH -n "$PAGER" "cd '$dest' && rm -f '$file' && ln -s '$target' '$file'"; then
                    echo "    $file: linked to $target"
                else
                    log_error "$file: could not make the link"
                    bad=1
                fi
                # a link has to lead somewhere
                if ! $PAGER_SSH -n "$PAGER" "[ -f '$dest/$file' ]"; then
                    log_error "$file: $target is not on the Pager"
                    bad=1
                fi
            else
                deploy_file "$file" "$path" "$dest" "$listing"
                case $? in
                    0) ;;
                    2) ((copied++)) || true ;;
                    *) bad=1 ;;
                esac
            fi
        done
        
        # WAD files there that the payload does not use (an earlier install's)
        local stale
        stale=$(echo "$listing" | sed -n 's/^[0-9a-f]\{64\}  \(.*\.[wW][aA][dD]\)$/\1/p' | while read -r file; do
            [ -e "$payload_dir/$file" ] || echo "$file"
        done)
        [ -n "$stale" ] && log_warn "$name: not used and left on the Pager: $(echo $stale)"
        
        if [ "$bad" = 0 ]; then
            log_ok "Deployed $name"
            deploy_note "$name" "$payload_dir" "$knows"
            ((deployed++)) || true
        else
            log_error "$name is not complete on the Pager"
            ((failed++)) || true
        fi
    done < <(ordered_configs)
    
    echo ""
    echo "Deployed $deployed payload(s) to $PAGER ($copied file(s) copied)"
    if [ "$failed" -gt 0 ]; then
        log_error "$failed payload(s) failed"
        exit 1
    fi
    echo ""
    echo "New games should appear in: Payloads > User > Games"
}

# Clean up generated payloads
cmd_clean() {
    echo "=== Cleaning WAD Payloads ==="
    echo ""
    
    local cleaned=0
    local config
    
    for config in "${WAD_CONFIGS[@]}"; do
        IFS='|' read -r name iwad pwad title desc hint <<< "$config"
        local payload_dir="$PAYLOADS_DIR/$name"
        
        # Don't clean base doom payloads
        if [ "$name" = "doom" ] || [ "$name" = "doom-deathmatch" ]; then
            continue
        fi
        
        if [ -d "$payload_dir" ]; then
            rm -rf "$payload_dir"
            log_ok "Removed: $name"
            ((cleaned++)) || true
        fi
    done
    
    echo ""
    echo "Cleaned $cleaned payload(s)"
}

# ============================================================================
# Main
# ============================================================================

# Create wads directory if it doesn't exist
mkdir -p "$WADS_DIR"

case "${1:-}" in
    list)     cmd_list ;;
    identify) cmd_identify ;;
    install)  cmd_install ;;
    deploy)   cmd_deploy ;;
    clean)    cmd_clean ;;
    -h|--help|help)
        usage
        ;;
    "")
        usage
        echo ""
        log_info "Run '$0 list' to see available configurations"
        ;;
    *)
        log_error "Unknown command: $1"
        echo ""
        usage
        exit 1
        ;;
esac
