#!/bin/bash
#
# measure-buzzer.sh - measure the Pager buzzer's frequency response with
# this computer's microphone.
#
# Plays stepped sine tones on the Pager (tools/sndlab -steps, straight to the
# buzzer with no shaping) while recording here (tools/record-buzzer.sh), then prints
# how loud each tone arrived (tools/buzzer-response.py). About 15 seconds of
# beeping. Put the Pager 10-20 cm from the microphone, in a quiet room.
#
# This RECORDS FROM THE MICROPHONE and MAKES NOISE on the Pager: run it
# yourself, when you mean to. The recording stays in build/sound-work/buzzer/.
#
# Usage: tools/measure-buzzer.sh [-l LEVEL_PCT] [user@host]
#          LEVEL_PCT  tone level, percent of full scale (default 50)
#
set -e -o pipefail
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LEVEL=50
if [ "$1" = "-l" ]; then LEVEL="$2"; shift 2; fi
HOST="${1:-root@172.16.52.1}"
HZ0=500 HZ1=7500 COUNT=28 MS=220

O="$R/build/sound-work/buzzer"
mkdir -p "$O"
REC="$O/rec-$(date +%Y%m%d-%H%M%S)-l$LEVEL.wav"

echo "Recording to $REC"
"$R/tools/record-buzzer.sh" -H "$HOST" "$REC" -steps $HZ0 $HZ1 $COUNT $MS -level $LEVEL

python3 "$R/tools/buzzer-response.py" "$REC" $HZ0 $HZ1 $COUNT $MS | tee "${REC%.wav}.txt"
