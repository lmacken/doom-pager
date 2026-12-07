#!/bin/bash
#
# sndlab-stats.sh - levels of rendered sound scenes (WAV files from
# tools/sndlab-render.sh): peak and RMS of the whole signal, and RMS of what
# falls in the band the Pager's buzzer is loud in (2-5 kHz), which is the
# closest thing to "how loud will this be" without the device.
#
# Usage: tools/sndlab-stats.sh FILE.wav...     (needs ffmpeg)
#
band() { ffmpeg -hide_banner -nostats -i "$1" -af "$2astats=measure_perchannel=none:measure_overall=Peak_level+RMS_level+Flat_factor" -f null - 2>&1 \
         | awk '/Peak level/ {p=$NF} /RMS level/ {r=$NF} /Flat factor/ {f=$NF} END {printf "%s %s %s", p, r, f}'; }
printf '%-22s %8s %8s %8s %10s\n' file peak rms flat "rms 2-5k"
for f in "$@"; do
    set -- $(band "$f" "")
    b=$(band "$f" "highpass=f=2000:p=2,lowpass=f=5000:p=2," | awk '{print $2}')
    printf '%-22s %8s %8s %8s %10s\n' "$(basename "$f" .wav)" "$1" "$2" "$3" "$b"
done
