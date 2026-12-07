#!/usr/bin/env python3
"""
make-sigil2-compat.py - SIGIL II as an episode of doom.wad, for an engine
that knows four episodes (ours, doomgeneric-pager, before it knew six).

SIGIL II keeps its maps in Episode 6 slots (E6M1-E6M9) and tells the engine
through a UMAPINFO lump that there is an episode 6, what its levels are
called, which sky they have and where the secret exit leads. An engine that
reads none of that, and does not know SIGIL II itself, cannot reach the maps.
This tool writes a copy of the WAD in which SIGIL II takes the place of one
of the episodes such an engine does know, and carries over as much of the
UMAPINFO as a WAD alone can say.

Our engine has since taken over Crispy Doom's handling of SIGIL and SIGIL II
and plays the WAD as it is released, as Episode 6. The copy is for the
engines before that: install-wads.sh puts both into the payload, which looks
at the engine it finds when it starts.

Which episode: 1 (the default). Where a secret exit leads and where the
secret level leads back to is fixed in the engine, per episode:

    episode 1   secret exit of map 3 -> map 9 -> map 4
    episode 2   secret exit of map 5 -> map 9 -> map 6
    episode 3   secret exit of map 6 -> map 9 -> map 7
    episode 4   secret exit of map 2 -> map 9 -> map 3

SIGIL II has its secret exit on map 3 and comes back to map 4, which is what
episode 1 does. In episode 3 the secret level would lead on to map 7 and
maps 4, 5 and 6 would be skipped. Episode 1 fits at the end as well: map 8
ends at its exit line and not when a boss dies (in episode 3 the level would
end the moment the spider mastermind dies), and the picture after the closing
text is the CREDIT lump, which is the picture SIGIL II asks for.

What is changed:

    E6Mx      -> ExMx       the maps
    D_E6Mx    -> D_ExMx     their music
    M_EPI6    -> M_EPIx     the name in the episode menu
    WILV5x    -> WILVyx     the level names on the intermission screen
    SIGILIN2  -> WIMAPy     (a second name for it) the intermission picture;
                            the animations and "you are here" marks that the
                            engine draws over episode x's own picture are
                            replaced by empty pictures
    SKYx                    the texture is made of SIGIL II's sky patch
    DEMO1-4                 the episode in their headers: 6 -> x
    DEHACKED                "par 6 N" -> "par x N" (for an engine that reads
                            the lump; the one this copy is made for does not)

    (x: the episode, y: x - 1)

What a WAD cannot change, and so stays as in episode x of DOOM: the level
names on the automap and the closing text; and, for an engine that does not
read DEHACKED lumps, the par times and the spider mastermind's health (the
lump sets it to 9000; there it is the usual 3000).

Load the result with -merge, not -file: SIGIL II adds a flat and patches
between its own markers, and only -merge puts those among the IWAD's. With
-file the flat is not found and the engine reads outside its tables.

Usage: make-sigil2-compat.py [--episode N] [--sky PATCH] SIGIL_II.WAD OUT.wad
"""
import argparse
import struct
import sys

# frames of the intermission animations the engine loads for episodes 1-3
# (wi_stuff.c: WIA<episode-1><animation><frame>)
WI_ANIMS = {
    1: [(a, f) for a in range(10) for f in range(3)],
    2: [(a, 0) for a in range(7)] + [(7, f) for f in range(3)],
    3: [(a, f) for a in range(6) for f in range(3)],
}

# a picture of one column with nothing in it
EMPTY_PATCH = struct.pack("<hhhhI", 1, 1, 0, 0, 12) + b"\xff"


def read_wad(path):
    with open(path, "rb") as f:
        d = f.read()
    kind, count, diroff = struct.unpack_from("<4sII", d, 0)
    if kind != b"PWAD":
        sys.exit(f"{path}: expected a PWAD, found {kind!r}")
    lumps = []
    for i in range(count):
        pos, size, name = struct.unpack_from("<II8s", d, diroff + 16 * i)
        lumps.append([name.split(b"\0")[0].decode("latin1"), d[pos:pos + size]])
    return lumps


def write_wad(path, lumps):
    out = bytearray(12)
    directory = bytearray()
    for name, data in lumps:
        directory += struct.pack("<II8s", len(out) if data else 0, len(data),
                                 name.encode("latin1"))
        out += data
        out += b"\0" * (-len(out) % 4)
    struct.pack_into("<4sII", out, 0, b"PWAD", len(lumps), len(out))
    with open(path, "wb") as f:
        f.write(out + directory)


def patch_names(lumps):
    for name, data in lumps:
        if name == "PNAMES":
            count, = struct.unpack_from("<I", data, 0)
            return [data[4 + 8 * i:12 + 8 * i].split(b"\0")[0].decode("latin1").upper()
                    for i in range(count)]
    return []


def set_sky(lumps, texture, patch):
    """Make TEXTURE out of PATCH alone. True if it was found and changed."""
    names = patch_names(lumps)
    if patch not in names:
        return False
    for lump in lumps:
        if lump[0] not in ("TEXTURE1", "TEXTURE2"):
            continue
        data = bytearray(lump[1])
        count, = struct.unpack_from("<I", data, 0)
        for off in struct.unpack_from(f"<{count}I", data, 4):
            name, = struct.unpack_from("<8s", data, off)
            if name.split(b"\0")[0].decode("latin1").upper() != texture:
                continue
            patches, = struct.unpack_from("<H", data, off + 20)
            if patches != 1:
                return False
            # originx, originy, patch, stepdir, colormap
            struct.pack_into("<hhH", data, off + 22, 0, 0, names.index(patch))
            lump[1] = bytes(data)
            return True
    return False


def main():
    ap = argparse.ArgumentParser(description="SIGIL II as an episode of doom.wad (see the top of this file)")
    ap.add_argument("--episode", type=int, default=1, choices=(1, 2, 3, 4),
                    help="the episode to replace (default 1: the only one whose secret level fits)")
    ap.add_argument("--sky", default="SKY6_ZD", metavar="PATCH",
                    help="the patch of SIGIL II to use as the sky (default SKY6_ZD, 256x128)")
    ap.add_argument("src")
    ap.add_argument("dst")
    a = ap.parse_args()
    ep, y = a.episode, a.episode - 1

    lumps = read_wad(a.src)

    rename = {"M_EPI6": f"M_EPI{ep}"}
    for m in range(1, 10):
        rename[f"E6M{m}"] = f"E{ep}M{m}"
        rename[f"D_E6M{m}"] = f"D_E{ep}M{m}"
        rename[f"WILV5{m - 1}"] = f"WILV{y}{m - 1}"
    missing = sorted(set(rename) - {name for name, _ in lumps})
    if missing:
        sys.exit(f"{a.src}: not SIGIL II as this tool knows it; missing {', '.join(missing)}")

    demos = 0
    picture = None
    for lump in lumps:
        name, data = lump
        if name in rename:
            lump[0] = rename[name]
        elif name == "SIGILIN2":
            picture = data
        elif name == "DEHACKED":
            lump[1] = data.replace(b"par 6 ", b"par %d " % ep)
        elif name in ("DEMO1", "DEMO2", "DEMO3", "DEMO4"):
            # version 1.9, recorded on episode 6
            if len(data) > 13 and data[0] == 109 and data[2] == 6:
                lump[1] = data[:2] + bytes([ep]) + data[3:]
                demos += 1
    if picture is None:
        sys.exit(f"{a.src}: no SIGILIN2 (the intermission picture)")

    if ep == 4:
        # episode 4 has one picture for everything and nothing drawn over it
        lumps.append(["INTERPIC", picture])
    else:
        lumps.append([f"WIMAP{y}", picture])
        for anim, frame in WI_ANIMS[ep]:
            lumps.append([f"WIA{y}{anim:02d}{frame:02d}", EMPTY_PATCH])
        for name in ("WIURH0", "WIURH1", "WISPLAT"):
            lumps.append([name, EMPTY_PATCH])

    if not set_sky(lumps, f"SKY{ep}", a.sky.upper()):
        sys.exit(f"{a.src}: could not make the texture SKY{ep} out of the patch {a.sky}")

    write_wad(a.dst, lumps)
    print(f"wrote {a.dst}: SIGIL II as episode {ep} ({len(rename)} lumps renamed, "
          f"{demos} demos, sky {a.sky.upper()}). Load it with -merge.")


if __name__ == "__main__":
    main()
