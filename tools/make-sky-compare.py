#!/usr/bin/env python3
"""
make-sky-compare.py - one picture of the sky projections (-sky vanilla,
linear, cyl), taken while turning on the spot in front of a window.

The turn is a demo made here: DEMO1 (E1M5) up to the tic where the player
stands in the room with the big window, then 150 tics of nothing but
turning left. It is played by the headless test build under qemu-user
(tools/pager-emu), so the frames are exactly what the Pager would draw.
Each row of the picture is one projection; the columns show the window at
the left edge, in the middle and at the right edge of the view.

Needs the headless build of the current tree:
  tools/pager-make OBJDIR=build-sbar-hl OUTPUT=doomgeneric-sbar-hl HEADLESS=1
and Pillow 10.1 or later (for sized default fonts).

Usage: tools/make-sky-compare.py [OUT.png]     (default screenshots/compare-sky.png)
"""
import os
import struct
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WAD = os.path.join(R, 'doom1.wad')
BIN = os.path.join(R, 'build/doomgeneric/doomgeneric/doomgeneric-sbar-hl')
OUT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(R, 'screenshots/compare-sky.png')

CUT = 900                       # tics of DEMO1 to keep
TICS = (952, 960, 968)          # window at the left edge, middle, right edge
MODES = (('vanilla', 'vanilla (as it is): stretched sideways towards the edges'),
         ('linear', 'linear: one scale all the way across'),
         ('cyl', 'cyl: a distant cylinder, growing towards the edges as the walls do'))
ZOOM = 2


def demo_lump():
    """DEMO1 out of the WAD, cut short, with a turn on the spot added."""
    w = open(WAD, 'rb').read()
    count, start = struct.unpack('<ii', w[4:12])
    for i in range(count):
        pos, size, name = struct.unpack('<ii8s', w[start + 16 * i:start + 16 * i + 16])
        if name.rstrip(b'\0') == b'DEMO1':
            demo = w[pos:pos + size]
            break
    else:
        sys.exit('no DEMO1 in ' + WAD)
    # 13 bytes of header, then 4 per tic: forward, side, turn, buttons
    turn = bytes([0, 0, 4, 0]) * 150            # 5.6 degrees a tic to the left
    return demo[:13 + 4 * CUT] + turn + b'\x80'


def main():
    font = ImageFont.load_default(14)
    rows = []
    with tempfile.TemporaryDirectory() as work:
        for mode, caption in MODES:
            d = os.path.join(work, mode)
            os.makedirs(d)
            open(os.path.join(d, 'skyspin.lmp'), 'wb').write(demo_lump())
            log = open(os.path.join(d, 'log.txt'), 'w')
            subprocess.run([os.path.join(R, 'tools/pager-emu'), BIN, '-iwad', WAD, '-nosound',
                            '-timedemo', 'skyspin', '-dump', ','.join(map(str, TICS)),
                            '-sky', mode],
                           env=dict(os.environ, PAGER_EMU_DIR=d), stdout=log, stderr=subprocess.STDOUT)
            shots = []
            for t in TICS:
                f = os.path.join(d, 'frame_%05d.ppm' % t)
                if not os.path.exists(f):
                    sys.exit('no frame %d for -sky %s:\n%s' % (t, mode, open(log.name).read()[-600:]))
                im = Image.open(f).convert('RGB')
                shots.append(im.resize((im.width * ZOOM, im.height * ZOOM), Image.NEAREST))
            rows.append((caption, shots))
            print('rendered', mode)

    gap, bar = 6, 24
    w = sum(s.width for s in rows[0][1]) + gap * (len(TICS) - 1)
    h = sum(bar + r[1][0].height for r in rows) + gap * (len(rows) - 1)
    sheet = Image.new('RGB', (w, h), (24, 24, 24))
    draw = ImageDraw.Draw(sheet)
    y = 0
    for caption, shots in rows:
        draw.text((6, y + 4), '-sky ' + caption, fill=(235, 235, 235), font=font)
        y += bar
        x = 0
        for s in shots:
            sheet.paste(s, (x, y))
            x += s.width + gap
        y += shots[0].height + gap
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    sheet.save(OUT)
    print(OUT)


if __name__ == '__main__':
    main()
