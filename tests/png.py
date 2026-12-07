"""
png.py - just enough PNG for the reference frames, with no dependencies.

The test backend dumps frames as binary PPM. The reference copies kept in
tests/golden/frames/ are PNG: palette images when a frame has 256 colours
or fewer (it nearly always has; the game draws through a palette), plain
RGB otherwise. Written the same way on every machine, so that blessing a
frame that has not changed does not change its file.

Reads back only what it writes: 8 bits deep, not interlaced, no row filter.
"""
import struct
import zlib

SIGNATURE = b"\x89PNG\r\n\x1a\n"


def read_ppm(path):
    """-> (width, height, RGB bytes)"""
    with open(path, "rb") as f:
        data = f.read()
    fields, pos = [], 0
    while len(fields) < 4:                  # P6 width height maxval
        while data[pos:pos + 1].isspace():
            pos += 1
        end = pos
        while not data[end:end + 1].isspace():
            end += 1
        fields.append(data[pos:end])
        pos = end
    if fields[0] != b"P6" or fields[3] != b"255":
        raise ValueError(f"{path}: not a binary 8-bit PPM")
    w, h = int(fields[1]), int(fields[2])
    rgb = data[pos + 1:pos + 1 + 3 * w * h]
    if len(rgb) != 3 * w * h:
        raise ValueError(f"{path}: short file")
    return w, h, rgb


def _chunk(kind, body):
    return (struct.pack(">I", len(body)) + kind + body
            + struct.pack(">I", zlib.crc32(kind + body)))


def write(path, w, h, rgb):
    colours = sorted({rgb[i:i + 3] for i in range(0, len(rgb), 3)})
    if len(colours) <= 256:
        index = {c: bytes([i]) for i, c in enumerate(colours)}
        pixels = b"".join(index[rgb[i:i + 3]] for i in range(0, len(rgb), 3))
        kind, step = 3, w
        extra = _chunk(b"PLTE", b"".join(colours))
    else:
        pixels, kind, step, extra = rgb, 2, 3 * w, b""
    rows = b"".join(b"\0" + pixels[y * step:(y + 1) * step] for y in range(h))
    with open(path, "wb") as f:
        f.write(SIGNATURE
                + _chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, kind, 0, 0, 0))
                + extra
                + _chunk(b"IDAT", zlib.compress(rows, 9))
                + _chunk(b"IEND", b""))


def read(path):
    """-> (width, height, RGB bytes)"""
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != SIGNATURE:
        raise ValueError(f"{path}: not a PNG")
    pos, idat, palette, head = 8, [], None, None
    while pos < len(data):
        size, kind = struct.unpack_from(">I4s", data, pos)
        body = data[pos + 8:pos + 8 + size]
        pos += 12 + size
        if kind == b"IHDR":
            head = struct.unpack(">IIBBBBB", body)
        elif kind == b"PLTE":
            palette = body
        elif kind == b"IDAT":
            idat.append(body)
    w, h, depth, kind, _, _, interlace = head
    if depth != 8 or kind not in (2, 3) or interlace:
        raise ValueError(f"{path}: not one of this suite's own PNGs")
    step = w if kind == 3 else 3 * w
    raw = zlib.decompress(b"".join(idat))
    out = []
    for y in range(h):
        row = raw[y * (step + 1):(y + 1) * (step + 1)]
        if row[0] != 0:
            raise ValueError(f"{path}: filtered rows are not supported")
        out.append(row[1:])
    pixels = b"".join(out)
    if kind == 3:
        pixels = b"".join(palette[3 * i:3 * i + 3] for i in pixels)
    return w, h, pixels


def diff(a, b):
    """
    Two RGB byte strings of one size -> (pixels that differ, an image of
    where: the first one dimmed, differences in magenta).
    """
    count = 0
    out = bytearray(len(a))
    for i in range(0, len(a), 3):
        if a[i:i + 3] != b[i:i + 3]:
            count += 1
            out[i:i + 3] = b"\xff\x00\xff"
        else:
            out[i], out[i + 1], out[i + 2] = a[i] // 3, a[i + 1] // 3, a[i + 2] // 3
    return count, bytes(out)
