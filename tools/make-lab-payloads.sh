#!/bin/bash
#
# make-lab-payloads.sh - generate the "DOOM Lab" test payloads.
#
# One payload per display variant, so they can be compared on the Pager one
# after another. All of them share two binaries, kept in doom-lab-1/:
#
#   doom-320      the game drawn at 320x200 and stretched to the panel
#   doom-native   the game drawn at the panel's own 480x222 (HIRES=1)
#   doom-native-pgo  (optional) doom-native rebuilt with profile-guided
#                 optimization, tools/build-pgo-emu.sh. Looks the same; it
#                 is there for tools/bench-lab.sh to time.
#
# and differ only in command-line flags. Sound is off so that only the
# picture is being judged; every run leaves its frame-rate log in
# /tmp/doom-fps-labN.log.
#
# Usage: tools/make-lab-payloads.sh
#   then tools/install-lab-payloads.sh to copy them to the Pager.
#
set -e
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$R/build/doomgeneric/doomgeneric"
OUT="$R/payloads/user/games"

# n | binary | flags | title suffix | one-line description | what to look for
VARIANTS='
1|doom-320|-nosectorinterp|Old|320x200 stretched (as before)|Baseline. What you have been playing.
2|doom-320|-nosectorinterp -smoothscale|Old smooth|320x200, blended stretch|Softer picture, no uneven pixels.
3|doom-native|-fov 90 -nosectorinterp|Native 90|480x222, same framing as Old|Same view as Lab 1, but sharp.
4|doom-native|-nosectorinterp|Native wide|480x222, true proportions|Wider view, nothing stretched.
5|doom-native||Doors|Lab 4 + gliding doors and lifts|Open a door, ride a lift.
6|doom-native|-smoothlight|Light|Lab 5 + finer light levels|Dark corridors, light fall-off.
7|doom-native|-fastturn|Turn|Lab 5 + instant turning|Tap and hold turn. Any snap?
8|doom-native|-dither|Dither|Lab 5 + dithered colour|Dark walls and sky gradients.
9|doom-native|-motionblur|Blur|Lab 5 + frame blending|Experiment. Turn quickly.
'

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
# Display test variant $n of 9 (see tools/make-lab-payloads.sh, which
# generated this file). Binaries live in doom-lab-1/.
#
#   binary: $bin
#   flags:  ${flags:-(none)}

BIN_DIR="/root/payloads/user/games/doom-lab-1"
cd "\$BIN_DIR" || { LOG red "ERROR: \$BIN_DIR not found"; exit 1; }
[ -x ./$bin ] || { LOG red "ERROR: $bin not found"; exit 1; }
WAD_FILE=\$(ls "\$BIN_DIR"/*.wad /root/payloads/user/games/doom-feel-a/*.wad /root/payloads/user/games/doom/*.wad 2>/dev/null | head -1)
[ -z "\$WAD_FILE" ] && { LOG red "ERROR: No .wad file found"; exit 1; }

LOG "DOOM Lab $n: $name"
LOG "$desc"
LOG "$look"
LOG ""
LOG "Red+Green=Quit"
LOG "Press any button to start..."
sleep 0.1
WAIT_FOR_INPUT >/dev/null 2>&1

/etc/init.d/bluetoothd stop 2>/dev/null
/etc/init.d/pineapplepager stop 2>/dev/null
/etc/init.d/pineapd stop 2>/dev/null
sleep 0.5

./$bin -iwad "\$WAD_FILE" -skill 2 -warp 1 2 -nosound -fpslog $flags >/tmp/doom.log 2>&1
cp /tmp/doom-fps.log /tmp/doom-fps-lab$n.log 2>/dev/null
cp /tmp/doom.log /tmp/doom-lab$n.log 2>/dev/null

/etc/init.d/bluetoothd start 2>/dev/null &
/etc/init.d/pineapplepager start 2>/dev/null &
/etc/init.d/pineapd start 2>/dev/null &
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
        echo "WARNING: $src not built (tools/pager-make OBJDIR=... OUTPUT=${pair%%:*})" >&2
    fi
done
