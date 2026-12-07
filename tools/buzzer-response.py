#!/usr/bin/env python3
"""buzzer-response.py - the Pager buzzer's frequency response, from a recording
of the stepped tones `sndlab -steps` plays (see tools/measure-buzzer.sh).

  tools/buzzer-response.py REC.wav HZ0 HZ1 COUNT MS

The recording must hold the whole sequence: a 150 ms marker at 4 kHz, 350 ms
of silence, then COUNT tones from HZ0 to HZ1 (even steps in pitch), each MS
long and followed by MS of silence. For every tone this prints its level
relative to the loudest one and to the recording's full scale (for comparing
recordings made at different levels), how far it stands above the room noise measured
in the gap after it, and the level of its 2nd and 3rd harmonics (what the
buzzer adds by itself). Plain Python, no numpy.
"""
import math
import struct
import sys
import wave


def load(path):
    w = wave.open(path)
    n, ch, width, rate = w.getnframes(), w.getnchannels(), w.getsampwidth(), w.getframerate()
    raw = w.readframes(n)
    if width == 2:
        data = struct.unpack('<%dh' % (n * ch), raw)
        scale = 32768.0
    elif width == 4:
        data = struct.unpack('<%di' % (n * ch), raw)
        scale = 2147483648.0
    else:
        sys.exit('unsupported sample width %d' % width)
    return rate, [data[i] / scale for i in range(0, n * ch, ch)]


def power(x, rate, hz, a, b):
    """Goertzel: mean-square level of the component at hz in x[a:b]."""
    a, b = max(a, 0), min(b, len(x))
    if b - a < 16 or hz >= rate / 2:
        return 0.0
    w = 2.0 * math.pi * hz / rate
    c = 2.0 * math.cos(w)
    s1 = s2 = 0.0
    n = b - a
    for i in range(a, b):
        # Hann window, so a tone does not leak into its neighbours
        s0 = x[i] * (0.5 - 0.5 * math.cos(2.0 * math.pi * (i - a) / n)) + c * s1 - s2
        s2, s1 = s1, s0
    return (s1 * s1 + s2 * s2 - c * s1 * s2) / (n * n / 4.0) / 2.0 * 4.0


def db(p):
    return 10.0 * math.log10(p) if p > 0 else -200.0


def main():
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    rate, x = load(sys.argv[1])
    hz0, hz1 = float(sys.argv[2]), float(sys.argv[3])
    count, ms = int(sys.argv[4]), int(sys.argv[5])

    # the marker: the first 20 ms hop where 4 kHz stands well clear of the rest
    hop = rate // 50
    levels = [power(x, rate, 4000.0, i, i + hop) for i in range(0, len(x) - hop, hop // 2)]
    top = max(levels) if levels else 0.0
    if top <= 0.0:
        sys.exit('%s: no sound in it (too short, or the microphone was muted)' % sys.argv[1])
    first = next(i for i, p in enumerate(levels) if p > top / 8)
    # refine to about a millisecond
    start = max(first * (hop // 2) - hop, 0)
    fine = rate // 1000
    for i in range(start, start + 2 * hop, fine):
        if power(x, rate, 4000.0, i, i + hop // 2) > top / 8:
            start = i
            break
    print('marker at %.3f s (4 kHz, %.1f dB re full scale)' % (start / rate, db(top)))

    rows = []
    for k in range(count):
        hz = hz0 * (hz1 / hz0) ** (k / (count - 1) if count > 1 else 0)
        t = start + int(rate * (500 + k * 2 * ms) / 1000)
        n = int(rate * ms / 1000)
        edge = n // 8                       # stay clear of the fades
        tone = power(x, rate, hz, t + edge, t + n - edge)
        noise = power(x, rate, hz, t + n + edge, t + 2 * n - edge)
        h2 = power(x, rate, 2 * hz, t + edge, t + n - edge)
        h3 = power(x, rate, 3 * hz, t + edge, t + n - edge)
        rows.append((hz, tone, noise, h2, h3))

    best = max(r[1] for r in rows)
    print('%8s %8s %8s %8s %8s %8s' % ('Hz', 'level', 'dBFS', 'vs noise', '2nd', '3rd'))
    for hz, tone, noise, h2, h3 in rows:
        rel = db(tone) - db(best)
        bar = '#' * max(0, int(round((rel + 40) / 2)))
        print('%8.0f %7.1f  %7.1f  %7.1f  %7.1f  %7.1f  %s' % (
            hz, rel, db(tone), db(tone) - db(noise), db(h2) - db(tone) if h2 > 0 else float('nan'),
            db(h3) - db(tone) if h3 > 0 else float('nan'), bar))
    peak = max(rows, key=lambda r: r[1])[0]
    print('loudest at about %.0f Hz' % peak)


if __name__ == '__main__':
    main()
