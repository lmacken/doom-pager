#!/bin/bash
#
# install-lab-payloads.sh - copy the DOOM Lab test payloads to the Pager.
#
# Copies files, and removes the doom-lab-N folders on the Pager that
# tools/make-lab-payloads.sh no longer generates. It does not stop any
# service or touch the screen, and it refuses to run while DOOM or one of
# these payloads is running on the device. Generate the payloads first
# with tools/make-lab-payloads.sh.
#
# Usage: tools/install-lab-payloads.sh [user@host]     (default root@172.16.52.1)
#
set -e
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOST="${1:-root@172.16.52.1}"
G=/root/payloads/user/games
L="$R/payloads/user/games"
. "$R/tools/pager-lib.sh"
SSH="$PAGER_SSH -n"

[ -x "$L/doom-lab-1/doom-native" ] && [ -x "$L/doom-lab-1/doom-320" ] || {
    echo "Binaries missing in $L/doom-lab-1 - run tools/make-lab-payloads.sh first." >&2; exit 1; }

pager_reachable "$HOST" || { echo "Cannot reach $HOST." >&2; exit 1; }

if pager_busy "$HOST"; then
    echo "DOOM is running on the Pager - quit it first." >&2; exit 1
fi

echo "Free space on the Pager:"
$SSH "$HOST" "df -h $G | tail -1"

dirs=$(cd "$L" && ls -d doom-lab-* | tr '\n' ' ')
$SSH "$HOST" "cd $G && mkdir -p $dirs"

# Lab folders on the Pager that are no longer generated here (variants that
# were dropped): remove them, they would run a binary without their option
# (only names of the shape this tool makes: nothing else is ever removed)
for d in $($SSH "$HOST" "cd $G && ls -d doom-lab-* 2>/dev/null"); do
    case "$d" in doom-lab-*[!0-9]*|doom-lab-) continue ;; esac
    case " $dirs " in
        *" $d "*) ;;
        *) echo "Removing dropped variant $d from the Pager"; $SSH "$HOST" "rm -r '$G/$d'" ;;
    esac
done

# every file is copied under another name and renamed (pager_put), so
# that neither a half-copied binary nor half a script is ever run
BINS="doom-320 doom-native"
[ -x "$L/doom-lab-1/doom-native-pgo" ] && BINS="$BINS doom-native-pgo"

for b in $BINS; do
    pager_put "$HOST" "$L/doom-lab-1/$b" "$G/doom-lab-1/$b" 755
done

for d in $dirs; do
    pager_put "$HOST" "$L/$d/payload.sh" "$G/$d/payload.sh" 755
done

# a WAD, only if the device has none where the payloads look
if [ "$($SSH "$HOST" "ls $G/doom-lab-1/*.wad $G/doom/wads/doom1.wad $G/doom/*.wad 2>/dev/null | wc -l")" = 0 ]; then
    echo "No WAD on the Pager; copying doom1.wad"
    $PAGER_SCP "$R/doom1.wad" "$HOST:$G/doom-lab-1/doom1.wad"
fi

echo "Installed (md5 device / local):"
for b in $BINS; do
    dev=$($SSH "$HOST" "md5sum $G/doom-lab-1/$b" | cut -c1-32)
    loc=$(md5sum "$L/doom-lab-1/$b" | cut -c1-32)
    [ "$dev" = "$loc" ] && s=ok || s=MISMATCH
    echo "  $b  $dev  $s"
done
$SSH "$HOST" "ls -d $G/doom-lab-* | wc -l" | sed 's/^/  payload folders on device: /'
