#!/bin/bash
#
# buzzer-compare.sh - how loud do sound setups really come out of the buzzer?
#
# Plays one scene on the Pager through each set of options in a VARIANTS
# file (the format tools/sndlab-render.sh takes: a name, then options),
# records each with this computer's microphone (tools/record-buzzer.sh) and
# prints how loud each one arrived:
#
#   LUFS      loudness as the ear weighs it (EBU R128, gated, so pauses do
#             not count), of everything above 1 kHz. 10 LU is about "twice
#             as loud".
#   peak band RMS in 3.6-4.6 kHz, where this buzzer resonates
#   below     RMS in 1.3-3.4 kHz, the flat stretch under the resonance
#   noise     the room before the Pager starts, above 1 kHz
#
# This RECORDS FROM THE MICROPHONE and MAKES NOISE on the Pager. Do not
# move the Pager or the computer while it runs: only recordings made in one
# go, in one position, can be compared.
#
# Needs ffmpeg here, and what tools/record-buzzer.sh needs.
#
# Usage: tools/buzzer-compare.sh OUTDIR SCENE VARIANTS [sndlab args, e.g. -len 5000]
#          SCENE is one of the lab's scenes on the Pager: combat, mix, ...
#        tools/buzzer-compare.sh --stats OUTDIR     the table again, from
#                                                   the recordings there
#
set -e
R="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

rms() {     # FILE FILTERS -> RMS dB
    ffmpeg -hide_banner -nostats -i "$1" -af "$2,astats=measure_perchannel=none:measure_overall=RMS_level" -f null - 2>&1 \
        | awk '/RMS level/ {print $NF}'
}

# a band-pass with steep sides (a linear-phase FIR), so the resonance does
# not leak into the band below it and is not shaved at its own band's edges
band() {
    echo "firequalizer=gain='if(gte(f,$1)*lte(f,$2),0,-80)':delay=0.02"
}

stats() {
    printf '%-26s %7s %10s %7s %7s\n' variant LUFS "peak band" below noise
    for f in "$1"/*.wav; do
        lufs=$(ffmpeg -hide_banner -nostats -i "$f" -af "atrim=start=0.45,highpass=f=1000:p=2,ebur128" -f null - 2>&1 \
               | awk '/Integrated loudness/ {s=1} s && $1=="I:" {print $2; exit}')
        printf '%-26s %7s %10.1f %7.1f %7.1f\n' "$(basename "$f" .wav)" "$lufs" \
            "$(rms "$f" "atrim=start=0.45,$(band 3600 4600)")" \
            "$(rms "$f" "atrim=start=0.45,$(band 1300 3400)")" \
            "$(rms "$f" "atrim=end=0.4,highpass=f=1000:p=2")"
    done
}

if [ "$1" = "--stats" ]; then
    stats "$2"
    exit 0
fi
[ $# -ge 3 ] || { sed -n '3,27p' "$0" >&2; exit 1; }
OUT="$1"; SCENE="$(basename "$2" .txt)"; VARIANTS="$3"; shift 3
mkdir -p "$OUT"

grep -v '^[[:space:]]*\(#\|$\)' "$VARIANTS" | while read -r name opts; do
    echo "playing $name" >&2
    "$R/tools/record-buzzer.sh" "$OUT/$name.wav" "scene:$SCENE" "$@" $opts < /dev/null
done
stats "$OUT"
