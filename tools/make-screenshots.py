#!/usr/bin/env python3
"""make-screenshots.py [outdir] - shareable stills of the DOOM Lab display
options (Labs 1-11: resolution, field of view, status bar; the sky has
tools/make-sky-compare.py).

Renders the same game moments in each display variant with the headless
test builds under qemu-user (tools/pager-emu), so every picture is exactly
what the Pager's 480x222 panel would be sent. Writes, under outdir
(default: screenshots/):

  <scene>/labNN-<name>.png      one variant, enlarged 3x (1440x666)
  compare-statusbar-<scene>.png the three status bar options, labelled A/B/C
  compare-all-<scene>.png       the old stretched build above those three
  compare-picture-<scene>.png   old / native 90 / native wide, labelled

Lab 5 has no still of its own: it looks like Lab 4 unless a door is moving.

Needs the headless builds (HEADLESS=1) of the current tree:
  tools/pager-make OBJDIR=build-sbar-hl    OUTPUT=doomgeneric-sbar-hl    HEADLESS=1
  tools/pager-make OBJDIR=build-sbar-hl-lo OUTPUT=doomgeneric-sbar-hl-lo HEADLESS=1 HIRES=0
and Pillow 10.1 or later (for sized default fonts).
"""
import os
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(R, 'build/doomgeneric/doomgeneric')
HI = os.path.join(SRC, 'doomgeneric-sbar-hl')
LO = os.path.join(SRC, 'doomgeneric-sbar-hl-lo')
WAD = os.path.join(R, 'doom1.wad')
OUT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(R, 'screenshots')

# where each scene comes from: a recorded demo (same tic = same game state
# in every build) or the first moments of a level
SOURCES = {
    'e1m1':      ['-skill', '2', '-warp', '1', '1'],
    'demo1':     ['-timedemo', 'demo1'],
    'demo2':     ['-timedemo', 'demo2'],
    'demo3':     ['-timedemo', 'demo3'],
    # the first demo again, with the automap opened shortly before the shot.
    # -playdemo, not -timedemo: while timing a demo any key opens the menu.
    'demo1-map': ['-playdemo', 'demo1', '-nointerp', '-keys', '2950:9:2'],
}

# (name, source, game tic)
SCENES = [
    ('hangar',     'e1m1',      50),
    ('pinky',      'demo1',     1200),
    ('sergeant',   'demo3',     800),
    ('courtyard',  'demo2',     2800),
    ('blue-armour', 'demo1',    1600),
    ('low-health', 'demo1',     2400),
    ('automap',    'demo1-map', 3000),
]

# (file name, binary, flags)
VARIANTS = [
    ('lab01-old',         LO, []),
    ('lab02-old-smooth',  LO, ['-smoothscale']),
    ('lab03-native-90',   HI, ['-fov', '90']),
    ('lab04-native-wide', HI, []),
    ('lab08-dither',      HI, ['-dither']),
    ('lab10-bar',         HI, ['-sbar', '1x']),
    ('lab11-hud',         HI, ['-sbar', 'hud']),
]

# variants that mean nothing on the automap
MAP_SKIP = ('lab02-old-smooth', 'lab03-native-90', 'lab08-dither')

STATUSBAR = [
    ('lab04-native-wide', 'A', 'Status bar stretched to the full width (current)'),
    ('lab10-bar',         'B', 'Status bar at native size, centred'),
    ('lab11-hud',         'C', 'No bar: numbers over a full-height view'),
]
STATUSBAR_MAP_C = 'No bar during play; the bar comes back with the map'

OLD = ('lab01-old', 'Old', 'Before: drawn at 320x200, everything stretched to fit')

PICTURE = [
    ('lab01-old',         'A', 'Old: drawn at 320x200, stretched to the panel'),
    ('lab03-native-90',   'B', 'Native 480x222, same framing as old'),
    ('lab04-native-wide', 'C', 'Native 480x222, true proportions (117 degrees)'),
]


NOTE = 'DOOM on the WiFi Pineapple Pager. The panel is 480x222 pixels; shown here at twice its size.'


def font(size):
    for path in ('/usr/share/fonts/adwaita-sans-fonts/AdwaitaSans-Regular.ttf',
                 '/usr/share/fonts/abattis-cantarell-vf-fonts/Cantarell-VF.otf',
                 '/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf'):
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


def render(work):
    """Run every (source, variant) once; returns {(scene, variant): Image}."""
    shots = {}
    for src, args in SOURCES.items():
        tics = sorted(t for _, s, t in SCENES if s == src)
        for vname, binary, flags in VARIANTS:
            if src == 'demo1-map' and vname in MAP_SKIP:
                continue
            d = os.path.join(work, src + '-' + vname)
            os.makedirs(d)
            cmd = [os.path.join(R, 'tools/pager-emu'), binary, '-iwad', WAD, '-nosound',
                   *args, '-dump', ','.join(map(str, tics)), *flags]
            log = open(os.path.join(d, 'log.txt'), 'w')
            subprocess.run(cmd, env=dict(os.environ, PAGER_EMU_DIR=d), stdout=log,
                           stderr=subprocess.STDOUT)
            for scene, s, t in SCENES:
                if s != src:
                    continue
                f = os.path.join(d, 'frame_%05d.ppm' % t)
                if not os.path.exists(f):
                    # the log goes with the work folder: show its end here
                    log.close()
                    sys.exit('no frame for %s / %s; the run ended with:\n%s'
                             % (scene, vname, open(log.name).read()[-600:]))
                shots[scene, vname] = Image.open(f).convert('RGB')
            print('rendered', src, vname)
    return shots


def sheet(title, rows, path, scale=2):
    """Stack labelled pictures: rows = [(letter, caption, image)]."""
    w, h = rows[0][2].size
    w, h = w * scale, h * scale
    pad, head, label = 16, 76, 40
    img = Image.new('RGB', (w + 2 * pad, head + len(rows) * (label + h + pad)), (20, 22, 24))
    d = ImageDraw.Draw(img)
    d.text((pad, 12), title, font=font(26), fill=(232, 236, 233))
    d.text((pad, 46), NOTE, font=font(16), fill=(152, 165, 156))
    y = head
    for letter, caption, im in rows:
        bw = 30 if len(letter) == 1 else 18 + 12 * len(letter)
        d.rounded_rectangle((pad, y + 4, pad + bw, y + 34), 5,
                            fill=(226, 172, 66) if len(letter) == 1 else (152, 165, 156))
        d.text((pad + bw / 2, y + 19), letter, font=font(22), fill=(20, 22, 24), anchor='mm')
        d.text((pad + bw + 12, y + 19), caption, font=font(20), fill=(232, 236, 233), anchor='lm')
        img.paste(im.resize((w, h), Image.NEAREST), (pad, y + label))
        y += label + h + pad
    img.save(path, optimize=True)


def main():
    for b in (HI, LO, WAD):
        if not os.path.exists(b):
            sys.exit('missing ' + b + ' (see the top of this script)')
    work = tempfile.mkdtemp(prefix='shots-', dir=os.path.join(R, 'build'))
    try:
        shots = render(work)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    os.makedirs(OUT, exist_ok=True)
    for (scene, vname), im in shots.items():
        d = os.path.join(OUT, scene)
        os.makedirs(d, exist_ok=True)
        im.resize((im.width * 3, im.height * 3), Image.NEAREST).save(
            os.path.join(d, vname + '.png'), optimize=True)

    for scene, _, _ in SCENES:
        rows = [(l, STATUSBAR_MAP_C if scene == 'automap' and l == 'C' else c, shots[scene, v])
                for v, l, c in STATUSBAR]
        sheet('Which status bar?', rows,
              os.path.join(OUT, 'compare-statusbar-%s.png' % scene))
        sheet('Which status bar?', [(OLD[1], OLD[2], shots[scene, OLD[0]])] + rows,
              os.path.join(OUT, 'compare-all-%s.png' % scene))
        if scene != 'automap':
            rows = [(l, c, shots[scene, v]) for v, l, c in PICTURE]
            sheet('Which picture?', rows,
                  os.path.join(OUT, 'compare-picture-%s.png' % scene))
    print('wrote', len(shots), 'stills and the comparison sheets to', OUT)


if __name__ == '__main__':
    main()
