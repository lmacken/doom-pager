#!/usr/bin/env python3
"""ppm2png.py [-s SCALE] file.ppm... : convert headless frame dumps to PNG (nearest-neighbour upscaled)."""
import sys
from PIL import Image
scale = 1
args = sys.argv[1:]
if args and args[0] == '-s':
    scale = int(args[1]); args = args[2:]
for f in args:
    im = Image.open(f)
    if scale != 1:
        im = im.resize((im.width * scale, im.height * scale), Image.NEAREST)
    out = f.rsplit('.', 1)[0] + '.png'
    im.save(out)
    print(out, im.size)
