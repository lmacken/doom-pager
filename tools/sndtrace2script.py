#!/usr/bin/env python3
"""sndtrace2script.py - turn what a demo asked the sound code for into a scene
for tools/sndlab.

  doomgeneric ... -timedemo demo1 -sndtrace demo1.trace     (any build; headless
                                                             under tools/pager-emu works)
  tools/sndtrace2script.py demo1.trace [--wad doom1.wad] [--from TIC] [--tics N]
                                       [--music LUMP | --no-music] [--busiest SECONDS]

The trace has game tics (35 per second); the scene has milliseconds from its
own start. --from/--tics cut a window out of it. Effects already playing when
the window opens are left out. The trace names music by lump length; --wad
lets this look the lump up (--music overrides it, --no-music leaves music out).
--busiest N only prints the N-second windows with the most going on.

The trace also has each change of the music setup ("musicmode", the Pager
extras) and of the music slider ("musvol"). Those are left out: a scene is
what the game asked for, to be played in whatever setup and at whatever
volume sndlab is given (a scene says "musvol 64", the slider at 8).
"""
import argparse
import struct
import sys

TICRATE = 35


def music_lumps(wad):
    d = open(wad, 'rb').read()
    n, o = struct.unpack('<ii', d[4:12])
    out = {}
    for i in range(n):
        pos, size = struct.unpack('<ii', d[o + 16 * i:o + 16 * i + 8])
        name = d[o + 16 * i + 8:o + 16 * i + 16].rstrip(b'\0').decode('latin-1')
        if name.startswith('D_'):
            out.setdefault(size, name)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('trace')
    ap.add_argument('--wad')
    ap.add_argument('--from', dest='start', type=int, default=0)
    ap.add_argument('--tics', type=int, default=0)
    ap.add_argument('--music')
    ap.add_argument('--no-music', action='store_true')
    ap.add_argument('--busiest', type=int, default=0)
    a = ap.parse_args()

    events = []
    for line in open(a.trace):
        f = line.split()
        if len(f) >= 2 and f[0].lstrip('-').isdigit():
            events.append((int(f[0]), f[1], f[2:]))
    if not events:
        sys.exit('no events in ' + a.trace)

    if a.busiest:
        span = a.busiest * TICRATE
        starts = [t for t, kind, _ in events if kind == 'sfx']
        if not starts:
            sys.exit('no sound effects in ' + a.trace)
        best = []
        for s in range(0, starts[-1], TICRATE):
            inside = [(t, r[1]) for t, kind, r in events if kind == 'sfx' and s <= t < s + span]
            best.append((len(inside), len({n for _, n in inside}), s))
        for count, kinds, s in sorted(best, reverse=True)[:8]:
            print('from tic %5d (%4.0f s): %3d effects, %2d different' % (s, s / TICRATE, count, kinds))
        return

    end = a.start + a.tics if a.tics else events[-1][0] + 1
    lumps = music_lumps(a.wad) if a.wad else {}
    ms = lambda tic: (tic - a.start) * 1000 // TICRATE
    live = set()            # channels started inside the window
    out = ['# from %s, tics %d-%d' % (a.trace.split('/')[-1], a.start, end)]

    # the music that is playing when the window opens
    song = None
    for t, kind, r in events:
        if kind == 'music' and t <= a.start:
            song = None if r[0] == 'stop' else r
    if not a.no_music:
        if a.music:
            out.append('0 music %s 1' % a.music)
        elif song:
            name = lumps.get(int(song[0]))
            out.append('0 music %s %s' % (name, song[1]) if name else '# 0 music ? (lump of %s bytes)' % song[0])

    for t, kind, r in events:
        if not a.start <= t < end:
            continue
        if kind == 'sfx':
            live.add(r[0])
            out.append('%d sfx %s %s %s' % (ms(t), r[0], r[1], r[2]))
        elif kind in ('vol', 'stop') and r[0] in live:
            out.append('%d %s %s' % (ms(t), kind, ' '.join(r)))
            if kind == 'stop':
                live.discard(r[0])
        elif kind == 'music' and t > a.start and not a.no_music and not a.music:
            if r[0] == 'stop':
                out.append('%d musstop' % ms(t))
            else:
                name = lumps.get(int(r[0]))
                if name:
                    out.append('%d music %s %s' % (ms(t), name, r[1]))
    out.append('%d end' % ms(end))
    print('\n'.join(out))


if __name__ == '__main__':
    main()
