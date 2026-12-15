#!/bin/bash
#
# install-sound-lab.sh - copy the DOOM sound test payloads to the Pager.
#
# Copies files, and removes the doom-snd-N folders on the Pager that
# tools/make-sound-lab.sh no longer generates. It plays nothing, does not
# stop any service or touch the screen, and refuses to run while DOOM, a
# sound clip or one of these payloads is running on the device. What the
# lab recorded on the device so far (results.txt, best.flags, stats.txt,
# next) is left alone. Generate the payloads first with
# tools/make-sound-lab.sh.
#
# Usage: tools/install-sound-lab.sh [user@host]     (default root@172.16.52.1)
#        tools/install-sound-lab.sh --results [user@host]   print what the
#                                                           lab recorded
#
set -e
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SHOW=
if [ "$1" = "--results" ]; then SHOW=1; shift; fi
HOST="${1:-root@172.16.52.1}"
G=/root/payloads/user/games
L="$R/payloads/user/games"
. "$R/tools/pager-lib.sh"
SSH="$PAGER_SSH -n"

pager_reachable "$HOST" || { echo "Cannot reach $HOST." >&2; exit 1; }

if [ -n "$SHOW" ]; then
    $SSH "$HOST" "cd $G/doom-sound-lab 2>/dev/null && for f in results.txt best.flags next stats.txt; do echo \"== \$f\"; cat \$f 2>/dev/null; done; for f in /tmp/doom-snd-[0-9].log; do [ -f \$f ] && { echo \"== \$f\"; cat \$f; }; done; true"
    exit 0
fi

[ -x "$L/doom-sound-lab/sndlab" ] && [ -x "$L/doom-sound-lab/doom-snd" ] || {
    echo "Binaries missing in $L/doom-sound-lab - run tools/make-sound-lab.sh first." >&2; exit 1; }

if pager_busy "$HOST"; then
    echo "DOOM or the Sound Lab is running on the Pager - quit it first." >&2; exit 1
fi

dirs=$(cd "$L" && ls -d doom-sound-lab doom-snd-* | tr '\n' ' ')
$SSH "$HOST" "cd $G && mkdir -p $dirs doom-sound-lab/scenes"

# sound variants on the Pager that are no longer generated here (only
# names of the shape this tool makes: nothing else is ever removed)
for d in $($SSH "$HOST" "cd $G && ls -d doom-snd-* 2>/dev/null"); do
    case "$d" in doom-snd-*[!0-9]*|doom-snd-) continue ;; esac
    case " $dirs " in
        *" $d "*) ;;
        *) echo "Removing dropped variant $d from the Pager"; $SSH "$HOST" "rm -r '$G/$d'" ;;
    esac
done

# every file is copied under another name and renamed (pager_put), so
# that neither a half-copied binary nor half a script is ever run
for b in sndlab doom-snd; do
    pager_put "$HOST" "$L/doom-sound-lab/$b" "$G/doom-sound-lab/$b" 755
done
$PAGER_SCP "$L"/doom-sound-lab/scenes/*.txt "$HOST:$G/doom-sound-lab/scenes/"
for d in $dirs; do
    pager_put "$HOST" "$L/$d/payload.sh" "$G/$d/payload.sh" 755
done

# a WAD, only if the device has none where the payloads look
if [ "$($SSH "$HOST" "ls $G/doom-sound-lab/*.wad $G/doom/wads/doom1.wad $G/doom/*.wad $G/doom-lab-1/*.wad 2>/dev/null | wc -l")" = 0 ]; then
    echo "No WAD on the Pager; copying doom1.wad"
    $PAGER_SCP "$R/doom1.wad" "$HOST:$G/doom-sound-lab/doom1.wad"
fi

echo "Installed (md5 device / local):"
for b in sndlab doom-snd; do
    dev=$($SSH "$HOST" "md5sum $G/doom-sound-lab/$b" | cut -c1-32)
    loc=$(md5sum "$L/doom-sound-lab/$b" | cut -c1-32)
    [ "$dev" = "$loc" ] && s=ok || s=MISMATCH
    echo "  $b  $dev  $s"
done
$SSH "$HOST" "cd $G && ls -d doom-sound-lab doom-snd-* | tr '\n' ' '" | sed 's/^/  on device: /'
echo
