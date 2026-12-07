#!/bin/bash
#
# buzzer-model.sh - what a rendered sound scene (a WAV file from
# tools/sndlab-render.sh) would be like out of the Pager's buzzer, without
# the Pager: the file is passed through the buzzer's measured frequency
# response and measured the way tools/buzzer-compare.sh measures a real
# recording.
#
#   LUFS    predicted loudness at the microphone position of 2026-11-28
#   peak    predicted level in 3.6-4.6 kHz, the resonance
#   body    predicted level in 1.3-3.4 kHz, the stretch below it
#   shrill  peak minus body: how far the resonance stands out. The first
#           setup the game had measured about 4, one that was "very tinny"
#           about 15.
#
# The model: the small-signal response (the quarter-scale sweep), then the
# resonance band saturating the way the recordings of 2026-11-28 showed it
# to (its level stops rising about 8 dB above the level a firefight at
# volume 8 reaches). For the 17 clips recorded that day the predicted LUFS
# is within 1.3 of the measured one. One unit, one position: good for
# ranking setups, not for absolute levels.
#
# Needs ffmpeg.
#
# Usage: tools/buzzer-model.sh FILE.wav...
#        tools/buzzer-model.sh -o OUT.wav FILE.wav     write the modelled sound
#
RESP='entry(300,-90);entry(700,-70);entry(1000,-55);entry(1233,-44);entry(1363,-36.2);entry(1507,-28.9);entry(1666,-24.1);entry(1842,-25.8);entry(2036,-25);entry(2251,-24.2);entry(2488,-25.6);entry(2751,-27.5);entry(3000,-24.6);entry(3224,-24.3);entry(3302,-22.6);entry(3383,-19.4);entry(3549,-16.7);entry(3724,-15.2);entry(3814,-14.4);entry(3907,-11.3);entry(4002,-9);entry(4099,0);entry(4198,-0.9);entry(4300,-0.7);entry(4405,-1);entry(4512,-6.1);entry(4621,-13.1);entry(4734,-23.6);entry(4967,-20.8);entry(5211,-18.7);entry(5337,-20.7);entry(5600,-19.4);entry(6137,-20.3);entry(6784,-26.7);entry(7500,-30.8);entry(9000,-40);entry(11000,-50)'
MODEL="aresample=48000,firequalizer=gain_entry='$RESP':delay=0.02"
if [ "$1" = "-o" ]; then
    exec ffmpeg -hide_banner -loglevel error -y -i "$3" -af "$MODEL" "$2"
fi

rms() {
    ffmpeg -hide_banner -nostats -i "$1" -af "$MODEL,$2,astats=measure_perchannel=none:measure_overall=RMS_level" -f null - 2>&1 \
        | awk '/RMS level/ {print $NF}'
}
band() { echo "firequalizer=gain='if(gte(f,$1)*lte(f,$2),0,-80)':delay=0.02"; }

printf '%-26s %7s %7s %7s %7s\n' file LUFS peak body shrill
for f in "$@"; do
    lufs=$(ffmpeg -hide_banner -nostats -i "$f" -af "$MODEL,highpass=f=1000:p=2,ebur128" -f null - 2>&1 \
           | awk '/Integrated loudness/ {s=1} s && $1=="I:" {print $2; exit}')
    p=$(rms "$f" "$(band 3600 4600)"); b=$(rms "$f" "$(band 1300 3400)")
    # c: what the saturating resonance takes off, from the linear peak level
    awk -v n="$(basename "$f" .wav)" -v l="$lufs" -v p="$p" -v b="$b" 'BEGIN {
        c = 7.69 * log(1 + exp(log(10) * 0.13 * (p + 17.5))) / log(10)
        printf "%-26s %7.1f %7.1f %7.1f %7.1f\n", n, l - 25.0 - c, p - 25.5 - c, b - 24.5, (p - 25.5 - c) - (b - 24.5) }'
done
