#!/bin/bash
#
# record-buzzer.sh - record this computer's microphone while the Pager plays
# something with sndlab (tools/sndlab.c, installed on the Pager by
# tools/install-sound-lab.sh).
#
# This RECORDS FROM THE MICROPHONE and MAKES NOISE on the Pager: run it
# yourself, when you mean to. Put the Pager 10-20 cm from the microphone
# and do not move it between recordings that are to be compared.
#
# If the microphone's input volume is at zero, it is raised to 100% for the
# recording and put back afterwards, however the script ends.
#
# Needs PipeWire's pw-record and pactl here, and ssh access to the Pager.
#
# Usage: tools/record-buzzer.sh [-H user@host] OUT.wav SNDLAB-ARGS...
#        tools/record-buzzer.sh [-H user@host] -c OUT.wav COMMAND
#   scene:NAME among the arguments stands for
#     -wad <the WAD on the Pager> -script <the lab's scenes>/NAME.txt
#   -c records while COMMAND (anything else that makes sound) runs on the
#   Pager, instead of sndlab.
#
#   tools/record-buzzer.sh /tmp/a.wav -beeps 2700 3 250 -level 100
#   tools/record-buzzer.sh /tmp/b.wav scene:combat -gamevol 15 -sndgain 400
#   tools/record-buzzer.sh -c /tmp/c.wav 'RINGTONE "x:d=4,o=5,b=200:c,e,g"; sleep 2'
#
set -e
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
. "$R/tools/pager-lib.sh"
HOST=root@172.16.52.1
CMD=
if [ "$1" = "-H" ]; then HOST="$2"; shift 2; fi
if [ "$1" = "-c" ]; then CMD=1; shift; fi
[ $# -ge 2 ] || { sed -n '3,26p' "$0" >&2; exit 1; }
REC="$1"; shift
SSH="$PAGER_SSH -n"
LAB=/root/payloads/user/games/doom-sound-lab
G=/root/payloads/user/games

command -v pw-record >/dev/null && command -v pactl >/dev/null \
    || { echo "pw-record and pactl (PipeWire) are needed for recording." >&2; exit 1; }
pager_reachable "$HOST" || { echo "Cannot reach $HOST." >&2; exit 1; }
if [ -z "$CMD" ]; then
    $SSH "$HOST" "[ -x $LAB/sndlab ]" || { echo "sndlab is not on the Pager: tools/install-sound-lab.sh" >&2; exit 1; }
fi
if pager_busy "$HOST"; then
    echo "DOOM or the Sound Lab is running on the Pager - quit it first." >&2; exit 1
fi

args=""
for a in "$@"; do
    case "$a" in
        scene:*) args="$args -wad \$(ls $LAB/*.wad $G/doom/*.wad $G/doom-lab-1/*.wad 2>/dev/null | head -1) -script $LAB/scenes/${a#scene:}.txt" ;;
        *)       args="$args $a" ;;
    esac
done

# the microphone: note its volume, raise it if it is off, restore on the way
# out. The volume goes back first, and no step of this may stop the rest
# (under set -e a failing kill would end the trap before the volume line).
MICVOL=$(pactl get-source-volume @DEFAULT_SOURCE@ 2>/dev/null | grep -o '[0-9]*%' | head -1) || true
PID=""
stop_recording() {
    if [ -n "$PID" ]; then
        kill "$PID" 2>/dev/null || true
        wait "$PID" 2>/dev/null || true
        PID=""
    fi
}
restore() {
    trap - EXIT
    if [ "$MICVOL" = "0%" ]; then
        pactl set-source-volume @DEFAULT_SOURCE@ 0% || echo "COULD NOT put the microphone back to 0%: do it by hand." >&2
    fi
    stop_recording
}
trap restore EXIT
trap 'exit 1' HUP INT TERM
if [ "$MICVOL" = "0%" ]; then pactl set-source-volume @DEFAULT_SOURCE@ 100%; fi

mkdir -p "$(dirname "$REC")"
rm -f "$REC"
pw-record --rate 48000 --channels 1 --format s16 "$REC" &
PID=$!
# wait until it is really recording (it can take over a second to start),
# then leave half a second of room noise before the Pager begins
started=""
for _ in $(seq 50); do
    if [ "$(stat -c %s "$REC" 2>/dev/null || echo 0)" -gt 20000 ]; then started=1; break; fi
    sleep 0.1
done
if [ -z "$started" ]; then
    # no noise for a recording that is not being made
    rm -f "$REC"
    echo "The recording did not start (pw-record wrote nothing in 5 s). Nothing was played." >&2
    exit 1
fi
sleep 0.5
if [ -n "$CMD" ]; then remote="$*"; else remote="./sndlab $args"; fi
if ! err=$($SSH "$HOST" "cd $LAB && { $remote ; } 2>&1 >/dev/null"); then
    stop_recording
    rm -f "$REC"
    echo "failed on the Pager: $(echo "$err" | tail -1)" >&2
    exit 1
fi
sleep 0.5
stop_recording
