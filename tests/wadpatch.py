"""
wadpatch.py - make test maps out of the shareware WAD.

The game refuses -file with the shareware IWAD, so a situation a test needs
(an exit a few steps from the start, a secret under the player's feet) is
staged by changing a copy of doom1.wad in place: same lumps, same sizes, a
few fields different. Nothing here is stored in the repository; tests/run
writes the copies to build/test/wads/ when it needs them.

Only what the tests use is implemented: reading a map's lumps, finding the
lines ahead of the player's start and the sector it is in, and setting line
specials, sector specials and the way the start faces.
"""
import math
import struct


class Wad:
    def __init__(self, path):
        with open(path, "rb") as f:
            self.data = bytearray(f.read())
        ident, count, diroff = struct.unpack_from("<4sii", self.data, 0)
        if ident not in (b"IWAD", b"PWAD"):
            raise ValueError(f"{path}: not a WAD")
        self.lumps = []                     # (name, offset, size)
        for i in range(count):
            off, size, name = struct.unpack_from("<ii8s", self.data, diroff + 16 * i)
            self.lumps.append((name.rstrip(b"\0").decode("ascii"), off, size))

    def save(self, path):
        with open(path, "wb") as f:
            f.write(self.data)

    def lump(self, name):
        """A lump's bytes: the last of that name, which is the one a game finds."""
        for n, off, size in reversed(self.lumps):
            if n == name:
                return bytes(self.data[off:off + size])
        raise KeyError(name)

    def add_lump(self, name, data):
        """One more lump, after all the others."""
        _, count, diroff = struct.unpack_from("<4sii", self.data, 0)
        directory = bytes(self.data[diroff:diroff + 16 * count])
        self.data += b"\0" * (-len(self.data) % 4)
        off = len(self.data)
        self.data += data + b"\0" * (-len(data) % 4)
        struct.pack_into("<ii", self.data, 4, count + 1, len(self.data))
        self.data += directory + struct.pack("<ii8s", off, len(data), name.encode("ascii"))
        self.lumps.append((name, off, len(data)))

    def map(self, name):
        return Map(self, name)


class Map:
    """One map's lumps, read and patched in place in the WAD's bytes."""

    def __init__(self, wad, name):
        self.wad = wad
        self.name = name
        names = [l[0] for l in wad.lumps]
        if name not in names:
            raise KeyError(name)
        at = names.index(name)
        self.lump = {n: (off, size) for n, off, size in wad.lumps[at + 1:at + 11]}

    def _records(self, lump, fmt):
        off, size = self.lump[lump]
        n = struct.calcsize(fmt)
        return [struct.unpack_from(fmt, self.wad.data, off + i * n) for i in range(size // n)]

    # x, y, angle, type, flags
    def things(self):
        return self._records("THINGS", "<hhhhh")

    def vertexes(self):
        return self._records("VERTEXES", "<hh")

    # v1, v2, flags, special, tag, right side, left side
    def linedefs(self):
        return self._records("LINEDEFS", "<hhhhhhh")

    def sidedefs(self):
        return self._records("SIDEDEFS", "<hh8s8s8sh")

    def sectors(self):
        return self._records("SECTORS", "<hh8s8shhh")

    def start(self, player=1):
        """(x, y, angle in degrees) of a player's start."""
        for x, y, angle, kind, _ in self.things():
            if kind == player:
                return x, y, angle
        raise ValueError(f"{self.name}: no start for player {player}")

    def sector_at(self, x, y):
        """Index of the sector a point is in, the way the game finds it."""
        nodes = self._records("NODES", "<hhhh8hHH")
        ssectors = self._records("SSECTORS", "<hh")
        segs = self._records("SEGS", "<hhhhhh")
        lines = self.linedefs()
        sides = self.sidedefs()
        n = len(nodes) - 1
        while not n & 0x8000:
            nx, ny, dx, dy = nodes[n][:4]
            # R_PointOnSide: 0 = right ("front") of the partition line
            left = (y - ny) * dx - (x - nx) * dy > 0
            n = nodes[n][13 if left else 12]
        _, firstseg = ssectors[n & 0x7fff]
        _, _, _, line, side, _ = segs[firstseg]
        return sides[lines[line][5 + side]][5]

    def lines_ahead(self, reach=1024, heading=None):
        """
        Lines a player walking straight on from the start would meet, nearest
        first: (distance, line index, two-sided?, special). heading: walk
        this way (degrees) instead of the way the start faces.
        """
        x, y, angle = self.start()
        if heading is not None:
            angle = heading
        dx, dy = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        verts = self.vertexes()
        hits = []
        for i, (v1, v2, flags, special, _, _, left) in enumerate(self.linedefs()):
            ax, ay = verts[v1]
            bx, by = verts[v2]
            ex, ey = bx - ax, by - ay
            den = dx * ey - dy * ex
            if den == 0:
                continue
            t = ((ax - x) * ey - (ay - y) * ex) / den       # along the walk
            u = ((ax - x) * dy - (ay - y) * dx) / den       # along the line
            if 0 < t <= reach and 0.0 <= u <= 1.0:
                hits.append((t, i, left != -1, special))
        return sorted(hits)

    def set_start_angle(self, degrees, player=1):
        off, size = self.lump["THINGS"]
        for i in range(size // 10):
            if struct.unpack_from("<h", self.wad.data, off + 10 * i + 6)[0] == player:
                struct.pack_into("<h", self.wad.data, off + 10 * i + 4, degrees)
                return
        raise ValueError(f"{self.name}: no start for player {player}")

    def set_line_special(self, line, special, tag=None):
        off = self.lump["LINEDEFS"][0] + 14 * line
        struct.pack_into("<h", self.wad.data, off + 6, special)
        if tag is not None:
            struct.pack_into("<h", self.wad.data, off + 8, tag)

    def set_sector_special(self, sector, special):
        off = self.lump["SECTORS"][0] + 26 * sector
        struct.pack_into("<h", self.wad.data, off + 22, special)

