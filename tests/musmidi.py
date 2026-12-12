"""
MIDI files for the tests of the pulse voices' MIDI reader (i_pagersound.c).

mus_to_midi turns a MUS score into a standard MIDI file that says the same
thing event for event, at the same times: division 70 at MIDI's default
tempo is MUS's 140 ticks a second. Played through the pulse voices the two
must give the same samples, which is what the suite checks.

midi_file writes any MIDI file from lists of events, for the cases that
are about the format itself: running status, tempo, several tracks.
"""
import struct


def vlq(n):
    """A number of variable length: seven bits to the byte."""
    out = [n & 127]
    while n > 127:
        n >>= 7
        out.append(0x80 | (n & 127))
    return bytes(reversed(out))


def track(events, end=None, running=False):
    """
    One MTrk chunk from (tick, bytes) pairs, in the order given for equal
    ticks. With running=True a status byte that repeats is left out, as a
    sequencer writes it.
    """
    body, now, status = bytearray(), 0, None
    for tick, data in events:
        data = bytes(data)
        body += vlq(tick - now)
        now = tick
        if running and data[0] == status and data[0] < 0xF0:
            body += data[1:]
        else:
            body += data
        status = data[0] if data[0] < 0xF0 else None
    body += vlq((end if end is not None else now) - now) + b"\xff\x2f\x00"
    return b"MTrk" + struct.pack(">I", len(body)) + bytes(body)


def midi_file(division, tracks, fmt=None):
    """tracks: MTrk chunks as track() makes them."""
    fmt = fmt if fmt is not None else (0 if len(tracks) == 1 else 1)
    return b"MThd" + struct.pack(">IHHH", 6, fmt, len(tracks), division) + b"".join(tracks)


def tempo(us):
    return b"\xff\x51\x03" + struct.pack(">I", us)[1:]


def mus_events(mus):
    """
    The events of a MUS score as (tick, MIDI bytes), and the tick at which
    the score ends. Read the way the engine reads it (MusRunEvents): what it
    ignores is left out, and it stops where the engine stops.
    """
    length, start = struct.unpack_from("<HH", mus, 4)
    p, end = start, min(start + length, len(mus))
    out, now, vel = [], 0, [127] * 16
    while p + 4 <= end:
        desc = mus[p]
        p += 1
        kind, ch = (desc >> 4) & 7, desc & 15
        mch = {15: 9, 9: 15}.get(ch, ch)        # the drums change places
        ev = None
        if kind == 0:
            ev = (0x80 | mch, mus[p] & 127, 0)
            p += 1
        elif kind == 1:
            b = mus[p]
            p += 1
            if b & 0x80:
                vel[ch] = mus[p] & 127
                p += 1
            ev = (0x90 | mch, b & 127, vel[ch])
        elif kind == 2:
            bend = mus[p] << 6                  # 0..255 becomes 14 bits
            p += 1
            ev = (0xE0 | mch, bend & 127, bend >> 7)
        elif kind == 3:
            b = mus[p]
            p += 1
            if b in (10, 11):
                ev = (0xB0 | mch, 120 if b == 10 else 123, 0)
        elif kind == 4:
            if mus[p] == 3:
                ev = (0xB0 | mch, 7, min(mus[p + 1], 127))
            p += 2
        elif kind == 6:
            break
        elif kind == 7:
            p += 1
        if ev:
            out.append((now, ev))
        if desc & 0x80:
            delay = 0
            while p < end:
                b = mus[p]
                p += 1
                delay = delay * 128 + (b & 127)
                if not b & 0x80:
                    break
            now += delay
    return out, now


def mus_to_midi(mus, by_channel=False):
    """
    The score as a MIDI file: one track (format 0), or with by_channel a
    track for the tempo and one for each channel (format 1), which is how
    sequencers save.
    """
    events, end = mus_events(mus)
    if not by_channel:
        return midi_file(70, [track(events, end)])
    tracks = [track([(0, tempo(500000))], end)]
    for ch in sorted({ev[0] & 15 for _, ev in events}):
        tracks.append(track([(t, ev) for t, ev in events if ev[0] & 15 == ch], end, running=True))
    return midi_file(70, tracks)


def in_track_order(events):
    """
    The events in the order a file with a track for each channel is played
    in: what falls on the same tick goes by track, not as it was written.
    """
    chans = sorted({ev[0] & 15 for _, ev in events})
    return sorted(events, key=lambda e: (e[0], chans.index(e[1][0] & 15)))


def mus_to_midi_merged(mus):
    """One track again, in the order mus_to_midi(by_channel=True) plays."""
    events, end = mus_events(mus)
    return midi_file(70, [track(in_track_order(events), end)])


def wide_bend(k):
    """
    A pitch wheel event's two data bytes for k/64 of a semitone where the
    wheel has been set to reach 12 semitones: the reader divides, rounding
    towards the middle, and this is a value it turns into exactly k.
    """
    x = -(-abs(k) * 128 // 12)
    v = 8192 + (x if k >= 0 else -x)
    return v & 127, v >> 7


def mus_to_midi_rich(mus):
    """
    The score with everything a sequencer adds and a player has to get
    past, none of which may change a sample: status bytes left out where
    they repeat, the second half at twice the tempo with its times doubled,
    the pitch wheel set to 12 semitones and its events scaled to that,
    volume as expression on every other channel, releases as notes of no
    velocity, system exclusive messages, texts, program changes, pressure,
    and controllers that mean nothing here.
    """
    events, end = mus_events(mus)
    half = end // 2
    late = lambda t: t if t <= half else half + 2 * (t - half)
    chans = sorted({ev[0] & 15 for _, ev in events})

    out = [(0, b"\xff\x03\x04rich"), (0, b"\xf0\x05\x7e\x7f\x09\x01\xf7"),
           (0, b"\xff\x58\x04\x04\x02\x18\x08"), (0, tempo(500000))]
    for ch in chans:
        out += [(0, (0xB0 | ch, 121, 0)), (0, (0xB0 | ch, 0, 0)), (0, (0xB0 | ch, 32, 0)),
                (0, (0xC0 | ch, 30 + ch)), (0, (0xB0 | ch, 10, 64)),
                (0, (0xB0 | ch, 101, 0)), (0, (0xB0 | ch, 100, 0)), (0, (0xB0 | ch, 6, 12)),
                (0, (0xB0 | ch, 38, 0)),
                # another parameter altogether: its data entry is not the wheel's
                (0, (0xB0 | ch, 99, 1)), (0, (0xB0 | ch, 98, 8)), (0, (0xB0 | ch, 6, 5)),
                (0, (0xB0 | ch, 101, 127)), (0, (0xB0 | ch, 100, 127)), (0, (0xB0 | ch, 6, 7))]
        if ch & 1:
            out += [(0, (0xB0 | ch, 7, 127)), (0, (0xB0 | ch, 11, 100))]

    junk = [b"\xff\x01\x05hello", b"\xf0\x03\x43\x10\xf7", b"\xf7\x02\x01\x02", b"\xff\x06\x03one",
            b"\xff\x59\x02\x00\x00", b"\xff\x7f\x03\x00\x00\x41"]
    n = 0
    for tick, ev in events:
        kind, ch = ev[0] & 0xF0, ev[0] & 15
        n += 1
        if n % 97 == 0:
            out.append((late(tick), junk[n // 97 % len(junk)]))
        if n % 61 == 0:
            out.append((late(tick), (0xD0 | ch, n & 127)))
            out.append((late(tick), (0xA0 | ch, 60, n & 127)))
            out.append((late(tick), (0xB0 | ch, (1, 64, 91, 93)[n // 61 % 4], n & 127)))
        if kind == 0x80 and n & 1:
            ev = (0x90 | ch, ev[1], 0)
        elif kind == 0xE0:
            ev = (ev[0],) + wide_bend((ev[2] << 7 | ev[1]) // 64 - 128)
        elif kind == 0xB0 and ev[1] == 7 and ch & 1:
            ev = (ev[0], 11, ev[2])
        out.append((late(tick), ev))
    out.append((half, tempo(250000)))
    out.sort(key=lambda e: e[0])            # (stable: the order on a tick stays)
    return midi_file(70, [track(out, late(end), running=True)])


def bend_pair():
    """
    Two files that must sound the same: notes bent by more than the two
    semitones a MUS score can ask for (the wheel set to 12), and the notes
    those are, bent by what is left over.
    """
    def one(wide):
        ev = [(0, (0xB0, 101, 0)), (0, (0xB0, 100, 0)), (0, (0xB0, 6, 12 if wide else 2))]
        # (bend in 1/64 semitones, the same as whole semitones and a rest)
        for i, (k, semis, rest) in enumerate(((192, 3, 0), (-384, -6, 0), (-400, -7, 48),
                                              (700, 10, 60), (-768, -12, 0), (130, 2, 2))):
            t = i * 70
            if wide:
                ev.append((t, (0xE0,) + wide_bend(k)))
                note = 60
            else:
                v = 8192 + rest * 64
                ev.append((t, (0xE0, v & 127, v >> 7)))
                note = 60 + semis
            ev += [(t, (0x90, note, 100)), (t + 60, (0x80, note, 0))]
        return midi_file(70, [track(ev, 6 * 70)])
    return one(True), one(False)


class Rnd:
    """Numbers for damaged(): the same ones wherever this runs."""
    def __init__(self, seed):
        self.x = seed

    def below(self, n):
        self.x = (self.x * 6364136223846793005 + 1442695040888963407) & (2 ** 64 - 1)
        return (self.x >> 33) % n if n > 0 else 0

    def of(self, seq):
        return seq[self.below(len(seq))]


def damaged(bases, count, seed=20261211):
    """
    MIDI files as a WAD may hold them and nobody meant them: cut short,
    lengths that lie, bytes at random. A player has to get through every
    one, playing what can be read.
    """
    rnd = Rnd(seed)
    fixed = [b"MThd", b"MThd" + b"\0" * 10, b"MThd\0\0\0\6\0\1\0\1\0\x46",
             b"MThd\0\0\0\6\0\1\0\1\0\x46MTrk\0\0\0\0",
             b"MThd\0\0\0\6\0\0\0\1\0\x01MTrk\0\0\0\4\0\xff\x2f\0",
             # a tick long, and looping: must not keep the player busy for good
             b"MThd\0\0\0\6\0\0\0\1\0\x01MTrk\0\0\0\x08\0\x90\x40\x40\x01\xff\x2f\0",
             # the slowest tempo at the coarsest division
             b"MThd\0\0\0\6\0\0\0\1\0\x01MTrk\0\0\0\x0f\0\xff\x51\x03\xff\xff\xff\0\x90\x40\x40\x01\xff\x2f\0",
             # the fastest at the finest
             b"MThd\0\0\0\6\0\0\0\1\x7f\xffMTrk\0\0\0\x0f\0\xff\x51\x03\0\0\x01\0\x90\x40\x40\x01\xff\x2f\0"]
    out = []
    for i in range(count):
        if i < len(fixed):
            out.append(fixed[i])
            continue
        d = bytearray(rnd.of(bases))
        how = rnd.below(12)
        if how == 0:
            d = d[:rnd.below(len(d))]
        elif how == 1:
            d = d[:rnd.below(40)]
        elif how == 2:
            for _ in range(1 + rnd.below(30)):
                d[rnd.below(len(d))] = rnd.below(256)
        elif how == 3:
            for _ in range(1 + rnd.below(10)):
                d[rnd.below(len(d))] = 0xFF
        elif how == 4:
            struct.pack_into(">H", d, 12, rnd.of((0, 1, 0x7FFF, 0x8000, 0xE728, 0xFFFF, 2, 3)))
        elif how == 5:
            struct.pack_into(">I", d, 4, rnd.of((0, 5, 7, 100, len(d), 0xFFFFFFFF, len(d) - 8, len(d) - 7)))
        elif how == 6:
            at = d.find(b"MTrk", rnd.below(len(d)))
            if at >= 0:
                struct.pack_into(">I", d, at + 4, rnd.of((0, 1, 2, 3, 0xFFFFFFFF, 0x7FFFFFFF, len(d))))
        elif how == 7:
            at = 22 + rnd.below(len(d) - 22)
            d[at:at] = b"\xff\x51\x03" + bytes(rnd.of(((0, 0, 0), (0, 0, 1), (255, 255, 255), (0, 1, 0))))
        elif how == 8:
            at = 22 + rnd.below(len(d) - 22)
            d[at:at] = b"\x8f" * (1 + rnd.below(5))
        elif how == 9:
            struct.pack_into(">HH", d, 8, rnd.of((2, 3, 0xFFFF)), rnd.of((0, 1, 0xFFFF)))
        elif how == 10:
            at = 22 + rnd.below(len(d) - 22)
            d[at:at] = bytes(rnd.below(256) for _ in range(1 + rnd.below(200)))
        else:
            for _ in range(1 + rnd.below(200)):
                d[14 + rnd.below(len(d) - 14)] = rnd.of((0, 0x80, 0xFF, 0xF0, 0xF7, 0x2F, 0x51, 0xE0,
                                                         0xB0, 0x65, 0x64, 6, 127))
        out.append(bytes(d) or b"\0")
    return out
