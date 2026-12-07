#!/usr/bin/env python3
"""compare-builds.py A B [label] - do two headless DOOM builds draw the same frames?

A and B are binaries built with HEADLESS=1 (tools/pager-make ... HEADLESS=1).
Both are run under qemu-user (tools/pager-emu) through the same inputs and
their frame dumps compared byte for byte:

  - the three built-in demos, one frame per tic, sampled every 100 tics
  - a demo played back in real time at the Pager's 40 ms a frame, which is
    what exercises interpolation
  - scripted play through screen sizes, low detail, the automap and the menu
  - the -smoothscale and -rows blit options

Use it after any change that should not alter the picture, with the build
from before the change as A. Exit status 0 if everything matched.

  --skip-interp   leave out the real-time playback (for changes that are
                  meant to alter interpolation and nothing else)
  --opts="..."    options for both builds, ahead of each test's own: for
                  when a default has changed between A and B, e.g.
                  --opts="-sbar stretch -sky vanilla"

A test only passes if every frame it asked for was written by both builds.
"""
import os, shutil, subprocess, sys, tempfile

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
args = [a for a in sys.argv[1:] if not a.startswith('--')]
skip_interp = '--skip-interp' in sys.argv
extra = [w for a in sys.argv[1:] if a.startswith('--opts=') for w in a[len('--opts='):].split()]
if len(args) < 2:
    sys.exit(__doc__)
A, B = os.path.abspath(args[0]), os.path.abspath(args[1])
for binary in (A, B):
    if not os.path.isfile(binary):
        sys.exit('no such build: ' + binary)
    if not binary.startswith(R + os.sep):
        sys.exit(binary + ' must be inside ' + R + ' (it is what the emulator\'s container sees)')
label = args[2] if len(args) > 2 else ''
WAD = os.path.join(R, 'doom1.wad')
work = tempfile.mkdtemp(prefix='cmp-', dir=os.path.join(R, 'build'))
ok = True

def run(tag, binary, opts):
    d = os.path.join(work, tag)
    os.makedirs(d, exist_ok=True)
    subprocess.run([os.path.join(R, 'tools/pager-emu'), binary, '-iwad', WAD, '-nosound'] + extra + opts,
                   env=dict(os.environ, PAGER_EMU_DIR=d, PAGER_EMU_TIMEOUT='240'), capture_output=True)
    return d

def same(opts, what):
    global ok
    # every frame the test asks for must be there: a build that crashed
    # half way has not drawn the same as the other
    want = len(opts[opts.index('-dump') + 1].split(','))
    a, b = run('a', A, opts), run('b', B, opts)
    fa = sorted(f for f in os.listdir(a) if f.endswith('.ppm'))
    fb = sorted(f for f in os.listdir(b) if f.endswith('.ppm'))
    n = sum(1 for f in fa if os.path.exists(os.path.join(b, f))
            and open(os.path.join(a, f), 'rb').read() == open(os.path.join(b, f), 'rb').read())
    good = n == want and len(fa) == want and len(fb) == want
    ok &= good
    note = '' if len(fa) == want and len(fb) == want else ' - INCOMPLETE: A wrote %d, B wrote %d' % (len(fa), len(fb))
    print('%s%-46s %s (%d/%d frames identical%s)' % (label + ': ' if label else '', what, 'ok' if good else 'DIFFERENT', n, want, note))
    shutil.rmtree(a); shutil.rmtree(b)

try:
    for demo, last in (('demo1', 5000), ('demo2', 3800), ('demo3', 2100)):
        same(['-timedemo', demo, '-dump', ','.join(map(str, range(100, last + 1, 100)))], demo + ', every 100 tics')
    if not skip_interp:
        same(['-playdemo', 'demo3', '-frametime', '40', '-dump', '200,455,700,1111,1500,1999'],
             'demo3 played back with interpolation')
    # screen size 10 -> 8, low detail on, sizes up to 11, low detail off, automap on/off, menu
    keys = '40:45:2,70:45:2,100:191:2,130:61:2,160:61:2,190:61:2,220:191:2,250:9:2,280:9:2,310:27:2'
    same(['-skill', '2', '-warp', '1', '1', '-nointerp', '-keys', keys,
          '-dump', '30,60,90,120,150,180,210,240,270,300,330'], 'screen sizes, low detail, automap, menu')
    same(['-timedemo', 'demo1', '-dump', '300,1200,2400', '-smoothscale'], '-smoothscale')
    same(['-timedemo', 'demo1', '-dump', '300,1200,2400', '-rows', '328'], '-rows 328')
finally:
    shutil.rmtree(work, ignore_errors=True)
sys.exit(0 if ok else 1)
