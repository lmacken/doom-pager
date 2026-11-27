#!/bin/bash
#
# install-lab-payloads.sh - copy the DOOM Lab test payloads to the Pager.
#
# Copies files only: it does not stop any service or touch the screen, and
# it refuses to run while DOOM is running on the device. Generate the
# payloads first with tools/make-lab-payloads.sh.
#
# Usage: tools/install-lab-payloads.sh [user@host]     (default root@172.16.52.1)
#
set -e
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOST="${1:-root@172.16.52.1}"
G=/root/payloads/user/games
L="$R/payloads/user/games"
SSH="ssh -o BatchMode=yes -o ConnectTimeout=8"

[ -x "$L/doom-lab-1/doom-native" ] && [ -x "$L/doom-lab-1/doom-320" ] || {
    echo "Binaries missing in $L/doom-lab-1 - run tools/make-lab-payloads.sh first." >&2; exit 1; }

$SSH "$HOST" true || { echo "Cannot reach $HOST." >&2; exit 1; }

if [ "$($SSH "$HOST" 'ps | grep -E -c "[d]oom-native|[d]oom-320|[.]/doomgeneric"')" != 0 ]; then
    echo "DOOM is running on the Pager - quit it first." >&2; exit 1
fi

echo "Free space on the Pager:"
$SSH "$HOST" "df -h $G | tail -1"

dirs=$(cd "$L" && ls -d doom-lab-* | tr '\n' ' ')
$SSH "$HOST" "cd $G && mkdir -p $dirs"

# binaries: copy under a temporary name, then rename, so a half-copied file
# is never the one that gets run
BINS="doom-320 doom-native"
[ -x "$L/doom-lab-1/doom-native-pgo" ] && BINS="$BINS doom-native-pgo"

for b in $BINS; do
    scp -q "$L/doom-lab-1/$b" "$HOST:$G/doom-lab-1/$b.new"
    $SSH "$HOST" "cd $G/doom-lab-1 && chmod +x $b.new && mv $b.new $b"
done

for d in $dirs; do
    scp -q "$L/$d/payload.sh" "$HOST:$G/$d/payload.sh"
done
$SSH "$HOST" "cd $G && chmod +x doom-lab-*/payload.sh"

# a WAD, only if the device has none where the payloads look
if [ "$($SSH "$HOST" "ls $G/doom-lab-1/*.wad $G/doom-feel-a/*.wad $G/doom/*.wad 2>/dev/null | wc -l")" = 0 ]; then
    echo "No WAD on the Pager; copying doom1.wad"
    scp -q "$R/doom1.wad" "$HOST:$G/doom-lab-1/doom1.wad"
fi

echo "Installed (md5 device / local):"
for b in $BINS; do
    dev=$($SSH "$HOST" "md5sum $G/doom-lab-1/$b" | cut -c1-32)
    loc=$(md5sum "$L/doom-lab-1/$b" | cut -c1-32)
    [ "$dev" = "$loc" ] && s=ok || s=MISMATCH
    echo "  $b  $dev  $s"
done
$SSH "$HOST" "ls -d $G/doom-lab-* | wc -l" | sed 's/^/  payload folders on device: /'
