#!/bin/bash
#
# make-lab-payloads.sh - generate the "DOOM Lab" test payloads.
#
# One payload per display variant, so they can be compared on the Pager one
# after another. All of them share two binaries, kept in doom-lab-1/:
#
#   doom-320      the game drawn at 320x200 and stretched to the panel
#                 (HIRES=0; built as doomgeneric-sdk)
#   doom-native   the game drawn at the panel's own 480x222, the default
#                 build (built as doomgeneric-hires)
#   doom-native-pgo  (optional) doom-native rebuilt with profile-guided
#                 optimization, tools/build-pgo-emu.sh. Looks the same; it
#                 is there for tools/bench-lab.sh to time.
#
# and differ only in command-line flags. (Labs 6, 7 and 9 - finer light,
# per-frame turning and frame blending - were tried and dropped, and their
# options removed from the source; the numbers are not reused.) Sound is
# off in the display variants, so that only the picture is being judged;
# Lab 15 has it. Every run leaves its frame-rate log in
# /tmp/doom-fps-labN.log.
#
# Usage: tools/make-lab-payloads.sh
#   then tools/install-lab-payloads.sh to copy them to the Pager.
#
set -e
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
. "$R/tools/pager-lib.sh"
SRC="$R/build/doomgeneric/doomgeneric"
OUT="$R/payloads/user/games"

# n | binary | flags | title suffix | one-line description | what to look for
# The flags go ahead of the common ones (-skill 2 -warp 1 2 -fpslog) and the
# game takes the first of each option it finds, so a variant can start on
# a map of its own: the sky ones are on E1M1, whose window room shows it.
# The display variants were compared when the status bar and DOOM's own sky
# were the defaults, and say so ($OLD) now that the HUD and the linear sky
# are. -nosound is each variant's own, so that one can have sound: Lab 15 has,
# to go with the "Pager extras" (pager_extras.c) it switches on. What is
# changed there in the game's Options menu is kept in doom-lab-1/extras.cfg.
OLD="-sbar stretch -sky vanilla"
VARIANTS="
1|doom-320|-nosectorinterp $OLD -nosound|Old|320x200 stretched (as before)|Baseline. What you have been playing.
2|doom-320|-nosectorinterp -smoothscale $OLD -nosound|Old smooth|320x200, blended stretch|Softer picture, no uneven pixels.
3|doom-native|-fov 90 -nosectorinterp $OLD -nosound|Native 90|480x222, same framing as Old|Same view as Lab 1, but sharp.
4|doom-native|-nosectorinterp $OLD -nosound|Native wide|480x222, true proportions|Wider view, nothing stretched.
5|doom-native|$OLD -nosound|Doors|Lab 4 + gliding doors and lifts|Open a door, ride a lift.
8|doom-native|-dither $OLD -nosound|Dither|Lab 5 + dithered colour|Dark walls and sky gradients.
10|doom-native|-sbar 1x -sky vanilla -nosound|Bar|Lab 5 + status bar at native size|Bar centred, crisp. Readable?
11|doom-native|-sbar hud -sky vanilla -nosound|HUD|Lab 5 + full-height view, no bar|Health, armour left. Ammo right.
12|doom-native|-warp 1 1 -sky linear -nosound|Sky linear|E1M1, sky at one scale (default)|Turn on the spot by a window.
13|doom-native|-warp 1 1 -sky cyl -nosound|Sky cyl|E1M1, sky as a far cylinder|Turn on the spot by a window.
14|doom-native|-warp 1 1 -sky vanilla -nosound|Sky vanilla|E1M1, the sky as DOOM draws it|Turn on the spot by a window.
15|doom-native|-warp 1 1 -nomusic -sndres 3400 -sndboost 12 -gamevol 15 -sndrate 22050 -sndpc 1 -sndpcgain 200 -autouse 1 -autosave 1 -secrets 1 -vibrate 2 -leds 1 -features extras.cfg|Extras|E1M1, extras on except run and crosshair|Switch them: Options, Pager extras
"

# folders of variants this script no longer generates (they hold nothing
# but their payload.sh): left behind, install-lab-payloads.sh would take
# them for current ones
for d in "$OUT"/doom-lab-[0-9]*; do
    n="${d##*/doom-lab-}"
    case "$VARIANTS" in *"
$n|"*) continue ;; esac
    if [ -d "$d" ] && [ "$(ls -A "$d")" = "payload.sh" ]; then
        echo "removing $d (dropped variant)"
        rm -r "$d"
    fi
done

echo "$VARIANTS" | while IFS='|' read -r n bin flags name desc look; do
    [ -z "$n" ] && continue
    d="$OUT/doom-lab-$n"
    mkdir -p "$d"
    cat > "$d/payload.sh" <<PAYLOAD
#!/bin/bash
# Title: DOOM Lab $n $name
# Description: $desc
# Author: @lmacken
# Version: 1.0
# Category: Games
#
# Display test variant $n (see tools/make-lab-payloads.sh, which
# generated this file). Binaries live in doom-lab-1/.
#
#   binary: $bin
#   flags:  ${flags:-(none)}

BIN_DIR="/root/payloads/user/games/doom-lab-1"
cd "\$BIN_DIR" || { LOG red "ERROR: \$BIN_DIR not found"; exit 1; }
[ -x ./$bin ] || { LOG red "ERROR: $bin not found"; exit 1; }
WAD_FILE=\$(ls "\$BIN_DIR"/*.wad /root/payloads/user/games/doom/wads/doom1.wad /root/payloads/user/games/doom/*.wad 2>/dev/null | head -1)
[ -z "\$WAD_FILE" ] && { LOG red "ERROR: No .wad file found"; exit 1; }

LOG "DOOM Lab $n: $name"
LOG "$desc"
LOG "$look"
LOG ""
LOG "Red+Green=Quit"
LOG "Press any button to start..."
sleep 0.1
WAIT_FOR_INPUT >/dev/null 2>&1

$(pager_payload_takeover)

./$bin -iwad "\$WAD_FILE" $flags -skill 2 -warp 1 2 -fpslog >/tmp/doom.log 2>&1
cp /tmp/doom-fps.log /tmp/doom-fps-lab$n.log 2>/dev/null
cp /tmp/doom.log /tmp/doom-lab$n.log 2>/dev/null
# restore, above, runs as the script ends
exit 0
PAYLOAD
    chmod +x "$d/payload.sh"
    echo "doom-lab-$n: $bin ${flags:-(default)}"
done

# the two binaries, from the current build tree
for pair in "doomgeneric-sdk:doom-320" "doomgeneric-hires:doom-native" "doomgeneric-hires-pgo:doom-native-pgo"; do
    src="$SRC/${pair%%:*}"; dst="$OUT/doom-lab-1/${pair##*:}"
    if [ -f "$src" ]; then
        cp "$src" "$dst"; chmod +x "$dst"
        echo "$(md5sum < "$dst" | cut -c1-12)  ${pair##*:}  ($(stat -c %s "$dst") bytes)"
    elif [ "${pair##*:}" != doom-native-pgo ]; then
        echo "WARNING: $src not built (tools/pager-make OBJDIR=... OUTPUT=${pair%%:*}; add HIRES=0 for doomgeneric-sdk)" >&2
    fi
done
