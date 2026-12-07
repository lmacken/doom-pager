"""
cases.py - what tests/run runs.

A case is one run of the game under the emulator: options, how the run has
to end, what is recorded of it, and - for the scripted ones - a check of
what must have happened. The references a case is compared with are in
tests/golden/<name>.json (and frames/<name>-*.png); they are written by
tests/run --bless, never by hand.

Keys are doom key codes (doomkeys.h) pressed at a game tic:
    -keys TIC:KEY[:HOLD],...
"""
import math

import os
import subprocess
import sys

from harness import Case, ROOT
import wadpatch
import png

UP, DOWN, LEFT, RIGHT = 173, 175, 172, 174
USE, FIRE, ESC, ENTER, TAB = 162, 163, 27, 13, 9
F1, F2, F3, F4, F5, F7, F8, F11 = 187, 188, 189, 190, 191, 193, 194, 215
MINUS, EQUALS, PAUSE, BACKSPACE = 45, 61, 255, 127

GROUPS = {
    "demo": "the demos in the IWAD have to play tic for tic as they did",
    "render": "what the screen shows, in each display mode",
    "play": "scripted situations: the Pager extras, saving, the menus",
    "stress": "longer and rougher: every map, random input, odd frame pacing",
    "sound": "the sound module, rendered to files",
    "perf": "what a frame costs, in instructions",
    "ext": "the demos of other IWADs, when wads/ has them",
    "wads": "what install-wads.sh installs: every map of every set (tests/run 'wads-*')",
}


def keys(*events):
    """keys((40, UP, 120), (90, USE)) -> '-keys 40:173:120,90:162'"""
    return "-keys " + ",".join(":".join(str(v) for v in e) for e in events)


def typed(tic, text, step=6):
    """A cheat code typed from a tic on, one letter every few tics."""
    return [(tic + i * step, ord(ch)) for i, ch in enumerate(text)]


# Every Pager extra off, so that a case switches on just the one it is about.
# (Goes after the case's own options: the game takes the first it finds.)
PLAIN = "-alwaysrun 0 -autouse 0 -autosave 0 -secrets 0 -crosshair 0 -vibrate 0 -leds 0"


# --------------------------------------------------------------------------
# Test maps: copies of the shareware IWAD with a few fields changed
# --------------------------------------------------------------------------

def _fits(m, line):
    """Can the player walk through a two-sided line? (step, headroom)"""
    _, _, _, _, _, right, left = m.linedefs()[line]
    sides, sectors = m.sidedefs(), m.sectors()
    a, b = sectors[sides[right][5]], sectors[sides[left][5]]
    return abs(a[0] - b[0]) <= 24 and min(a[1], b[1]) - max(a[0], b[0]) >= 56


def exit_ahead(m, walk, use):
    """
    Make the level end a few steps from its start. Turn the start to face
    the nearest plain two-sided line the player can walk through and make
    crossing it the exit (line special `walk`); where no such line is near,
    make the first thing straight ahead - a wall, a door - an exit switch
    (`use`) instead. Whoever plays has to walk forward and press Use.
    """
    x, y, angle = m.start()
    best = None
    for turn in range(0, 360, 45):
        heading = (angle + turn) % 360
        for dist, line, two_sided, had in m.lines_ahead(700, heading):
            if not two_sided or had or not _fits(m, line):
                break
            if dist > 40:
                if best is None or dist < best[0]:
                    best = (dist, line, heading)
                break
    if best:
        m.set_start_angle(best[2])
        m.set_line_special(best[1], walk)
        return ("walk",) + best
    for dist, line, two_sided, had in m.lines_ahead(700):
        if two_sided and not had and _fits(m, line):
            continue
        m.set_line_special(line, use)
        return "use", dist, line, angle
    raise ValueError(f"{m.name}: nothing to put an exit on")


def exit_across(m, walk):
    """
    Like exit_ahead, for maps that are tighter around their start: the
    nearest line the player can walk through that has room behind it for
    the player's middle to get across, most room first.
    """
    x, y, angle = m.start()
    for need in (48, 22):
        best = None
        for turn in range(0, 360, 15):
            heading = (angle + turn) % 360
            ahead = list(m.lines_ahead(900, heading))
            if not ahead:
                continue
            dist, line, two_sided, had = ahead[0]
            if not two_sided or had or not _fits(m, line) or dist < 24:
                continue
            wall = next((d for d, l, ts, _ in ahead[1:] if not ts or not _fits(m, l)), 900)
            if wall - dist >= need and (best is None or dist < best[0]):
                best = (dist, line, heading)
        if best:
            m.set_start_angle(best[2])
            m.set_line_special(best[1], walk)
            return best
    raise ValueError(f"{m.name}: no line to walk across")


def wad_tour(wad):
    """Every map ends a few steps from its start; E1M3 leads to the secret map."""
    for n in range(1, 10):
        if n == 3:
            exit_ahead(wad.map("E1M3"), 124, 51)        # the secret exits
        else:
            exit_ahead(wad.map(f"E1M{n}"), 52, 11)


def wad_secret(wad):
    """E1M1: the sector the player starts in counts as a secret."""
    m = wad.map("E1M1")
    x, y, _ = m.start()
    m.set_sector_special(m.sector_at(x, y), 9)


def wad_exitnear(wad):
    """E1M3: the wall beside the first door is an exit switch."""
    wad.map("E1M3").set_line_special(993, 11)


WAD_RECIPES = {"tour": wad_tour, "secret": wad_secret, "exitnear": wad_exitnear}


# --------------------------------------------------------------------------
# Checks: what must have happened in a scripted run
# --------------------------------------------------------------------------

def moved(tic_a, tic_b, least, most):
    def check(run):
        ax, ay, _ = run.at(tic_a)
        bx, by, _ = run.at(tic_b)
        d = math.hypot(bx - ax, by - ay)
        if not least <= d <= most:
            return [f"moved {d:.0f} units between tics {tic_a} and {tic_b}, "
                    f"expected {least} to {most}"]
    return check


def north_of(tic, y, yes=True):
    """E1M3's first door is the line y = -3200: beyond it or still before it?"""
    def check(run):
        _, py, _ = run.at(tic)
        if (py > y) != yes:
            return [f"at tic {tic} the player is at y {py:.0f}, expected "
                    f"{'beyond' if yes else 'short of'} {y}"]
    return check


def back_at_start(start, after):
    """After each of these tics the player has to turn up at the start again."""
    def check(run):
        bad = []
        for tic in after:
            near = [t for t in run.trace if tic < t[1] <= tic + 70
                    and math.hypot(t[4] / 65536 - start[0], t[5] / 65536 - start[1]) < 2]
            if not near:
                bad.append(f"not back at the level's start within 2 s of tic {tic}")
        return bad
    return check


def fake_hardware(out):
    """Stand-ins for the vibration motor and the four D-pad lights."""
    (out / "vib").write_text("0\n")
    for pad in ("up", "down", "left", "right"):
        for colour in ("red", "green", "blue"):
            d = out / "leds" / f"{pad}-led-{colour}"
            d.mkdir(parents=True)
            (d / "brightness").write_text("0\n" if colour == "green" else "1\n")


HARDWARE = {"PAGER_VIBRATOR": "{out}/vib", "PAGER_LEDS": "{out}/leds"}


def effects(**least):
    """The -fxlog has at least this many lines of each kind; all is put back."""
    def check(run):
        log = (run.dir / "fx.log").read_text().splitlines()
        bad = []
        for what, n in least.items():
            what = what.replace("_", " ")
            got = sum(1 for l in log if l.split(None, 1)[1].startswith(what))
            if got < n:
                bad.append(f"effects log: {got} '{what}', expected at least {n}")
        if (run.dir / "vib").read_text().strip() != "0":
            bad.append("the motor was left on")
        for f in sorted((run.dir / "leds").glob("*/brightness")):
            want = "0" if "green" in f.parent.name else "1"
            if f.read_text().strip() != want:
                bad.append(f"{f.parent.name} was not put back")
        return bad
    return check


def all_of(*checks):
    def check(run):
        bad = []
        for c in checks:
            bad += c(run) or []
        return bad
    return check


def no_save(run):
    found = [p.name for p in run.dir.rglob("*.dsg")]
    return [f"a save was written while a demo played: {found}"] if found else []


def has_save(slot):
    def check(run):
        if not list(run.dir.rglob(f"doomsav{slot}.dsg")):
            return [f"no save in slot {slot}"]
    return check


def visited(*maps):
    """The run went through these maps (of episode 1), in this order."""
    def check(run):
        got = [l["map"] for l in run.levels]
        return [] if got == list(maps) else [f"maps visited: {got}, expected {list(maps)}"]
    return check


def no_leak(run):
    """
    A level started for the third time must find as much memory free as the
    second time: whatever a level takes has to come back when it ends. (The
    first visit also loads graphics that stay.)
    """
    seen, bad = {}, []
    for l in run.levels:
        seen.setdefault(l["map"], []).append(l["zone_free"])
    for m, free in sorted(seen.items()):
        if len(free) >= 3 and free[2] < free[1]:
            bad.append(f"E1M{m}: {free[1]} bytes free on the second visit, "
                       f"{free[2]} on the third")
    if not any(len(f) >= 3 for f in seen.values()):
        bad.append("no map was visited three times")
    return bad


# --------------------------------------------------------------------------
# The cases
# --------------------------------------------------------------------------

CASES = []


def case(name, group, args="", **kw):
    CASES.append(Case(name, group, args, **kw))


# ---- demo ----

# (the sky is in view at tic 2862 of DEMO1 and 1867 of DEMO2)
DEMO_FRAMES = {1: (700, 2862, 4000), 2: (500, 1867, 3200), 3: (350, 1040, 1750)}

for n in (1, 2, 3):
    case(f"demo{n}", "demo", f"-timedemo demo{n}", end="demo", keyframes=DEMO_FRAMES[n],
         doc=f"DEMO{n}, the build as shipped")
    case(f"demo{n}-lo", "demo", f"-timedemo demo{n}", end="demo", build="lo",
         same_sim=f"demo{n}", doc=f"DEMO{n} at 320x200: the same game")

case("demo3-extras", "demo",
     "-timedemo demo3 -alwaysrun 1 -autouse 1 -autosave 1 -secrets 1 -vibrate 2 -leds 1",
     end="demo", same_sim="demo3", same_pix="demo3", check=no_save,
     doc="the Pager extras leave a demo alone")
case("demo3-crosshair", "demo", "-timedemo demo3 -crosshair 2", end="demo",
     same_sim="demo3", keyframes=(350,), doc="so does the crosshair, though it shows")
case("demo3-play", "demo", "-playdemo demo3 -frametime 40", end="quit",
     keyframes=(1040,), doc="DEMO3 at 25 frames a second, with interpolation")

# ---- perf ----

for n in (1, 2, 3):
    case(f"perf-demo{n}", "perf", f"-timedemo demo{n}", end="demo", hash=0, stats=False,
         perf="insn", doc=f"instructions per frame, DEMO{n}")
case("perf-old", "perf", "-timedemo demo3 -sbar stretch -sky vanilla", end="demo", hash=0,
     stats=False, perf="insn", doc="... with the status bar and DOOM's sky (as measured on the Pager, 26 Nov)")
case("perf-lo", "perf", "-timedemo demo3", end="demo", build="lo", hash=0, stats=False,
     perf="insn", doc="... at 320x200")
case("perf-logic", "perf", "-timedemo demo3 -nodraw", end="demo", hash=0, stats=False,
     perf="insn", doc="... nothing drawn: the game alone, per tic")
case("perf-play", "perf", "-playdemo demo3 -frametime 40", end="quit", hash=0, stats=False,
     perf="insn", doc="... at 25 frames a second, interpolating, as on the Pager")
case("perf-cache", "perf", "-timedemo demo3", end="demo", hash=0, stats=False,
     perf="cache", doc="... with cache misses modelled")


# ---- render ----

def demo_look(name, demo, options, tic, doc, **kw):
    """A display option, seen on a demo: the game must not notice it."""
    case(name, "render", f"-timedemo {demo} {options}", end="demo", same_sim=kw.pop("same_sim", demo),
         keyframes=(tic,), doc=doc, **kw)


demo_look("sbar-stretch", "demo3", "-sbar stretch", 350, "status bar stretched over the width")
demo_look("sbar-1x", "demo3", "-sbar 1x", 350, "status bar at its own size, centred")
demo_look("sky-vanilla", "demo2", "-sky vanilla", 1867, "DOOM's own sky projection")
demo_look("sky-cyl", "demo2", "-sky cyl", 1867, "the sky as a far cylinder")
demo_look("old-defaults", "demo1", "-sbar stretch -sky vanilla", 2862,
          "status bar and DOOM's sky: the look of the DOOM Lab display variants")
demo_look("fov-90", "demo3", "-fov 90", 350, "DOOM's own field of view")
demo_look("fov-60", "demo3", "-fov 60", 350, "the narrowest field of view")
demo_look("fov-125", "demo3", "-fov 125", 350, "the widest")
demo_look("dither", "demo3", "-dither", 350, "ordered dithering to 16-bit colour")
demo_look("rows-328", "demo3", "-rows 328", 350, "the picture on 328 of the panel's 480 rows")
demo_look("lo-smooth", "demo3", "-smoothscale", 350, "320x200, blended stretch", build="lo")
demo_look("lo-rows", "demo3", "-rows 355", 350, "320x200 in DOOM's own shape", build="lo")

case("title", "render", "", tics=600, keyframes=(20, 400), shots=(180, 190),
     doc="title picture, the wipe, the first demo of the loop")

case("views", "render",
     "-warp 1 1 " + keys(*[(t, MINUS) for t in range(20, 100, 10)],
                         *[(t, EQUALS) for t in range(100, 166, 6)],
                         (170, F5), (190, F11), (200, F11), (220, F8), (240, PAUSE)),
     tics=260, keyframes=(25, 65, 95, 165, 185, 215, 255),
     doc="screen sizes down and up, low detail, gamma, messages off, pause")

case("automap", "render",
     "-warp 1 1 " + keys((20, TAB), (30, EQUALS, 20), (60, MINUS, 30), (100, ord("f")),
                         (110, RIGHT, 20), (140, UP, 20), (170, ord("g")), (180, ord("m")),
                         (200, ord("0")), (220, TAB)),
     tics=260, keyframes=(28, 95, 165, 195, 215),
     doc="the map: zoom, follow off and pan, grid, a mark, full zoom")

case("menus", "render",
     "-warp 1 1 " + keys((20, ESC), (30, ENTER), (40, ENTER), (50, BACKSPACE), (56, BACKSPACE),
                         (62, DOWN), (68, ENTER), (80, UP), (86, ENTER), (100, ESC),
                         (130, F2), (140, ENTER), (150, ENTER), (160, F1), (170, ENTER),
                         (180, ESC), (190, F7), (200, ord("n")), (250, F3), (260, ESC),
                         (270, F4), (280, RIGHT), (286, ESC)),
     tics=300, keyframes=(26, 36, 46, 74, 92, 146, 166, 176, 196, 256, 276),
     doc="every menu but Quit: new game, options, Pager extras, save, help, load, volume")

# A door opening, drawn twice per tic: with everything interpolated, with
# sectors left where the game has them, and with nothing interpolated.
# Frames 177 and 178 are the two of one tic, in which the player stands
# still and only the door moves.
def same_tic_frames(differ):
    def check(run):
        a = png.read_ppm(run.pictures["shot00177"])[2]
        b = png.read_ppm(run.pictures["shot00178"])[2]
        if (a != b) != differ:
            return ["the two frames of one tic " + ("are the same: the door is not drawn "
                    "part-way" if differ else "differ: something is drawn part-way")]
    return check


DOOR = "-warp 1 3 -frametime 9 " + keys((20, UP, 30), (56, USE))
case("door-interp", "render", DOOR, tics=110, shots=(177, 178, 189), hash=5,
     check=same_tic_frames(True), doc="a door opening at two frames per tic: it glides")
case("door-nosector", "render", DOOR + " -nosectorinterp", tics=110, shots=(177, 178, 189), hash=5,
     same_sim="door-interp", check=same_tic_frames(False),
     doc="... the door itself not interpolated: it steps")
case("door-nointerp", "render", DOOR + " -nointerp", tics=110, shots=(177, 178, 189), hash=5,
     same_sim="door-interp", check=same_tic_frames(False), doc="... nothing interpolated")

# ---- play ----

WALK = "-warp 1 1 -trace " + keys((40, UP, 40))
case("walk", "play", f"{WALK} {PLAIN}", tics=100, check=moved(40, 100, 340, 390),
     doc="forward for 40 tics and to a stop: about 367 units")
case("run", "play", f"{WALK} -alwaysrun 1 {PLAIN}", tics=100, check=moved(40, 100, 620, 680),
     doc="always run: about 650")

DOOR_WALK = "-warp 1 3 -trace " + keys((40, UP, 120))
case("door-shut", "play", f"{DOOR_WALK} {PLAIN}", tics=200, check=north_of(200, -3200, False),
     doc="walking into a door does not open it")
case("door-autouse", "play", f"{DOOR_WALK} -autouse 1 {PLAIN}", tics=200,
     check=north_of(200, -3200), doc="with auto use it does")
case("door-exit-rule", "play", f"{DOOR_WALK} -autouse 1 {PLAIN}", wad="exitnear", tics=200,
     check=north_of(200, -3200, False), doc="auto use holds off beside an exit switch")
case("door-manual", "play", "-warp 1 3 -trace " + keys((40, UP, 120), (90, USE, 3)) + f" {PLAIN}",
     wad="exitnear", tics=200, check=north_of(200, -3200),
     doc="... where pressing Use still opens the door")

E1M5_START = (-224, -624)        # 144 units of floor, then nukage
case("autosave-death", "play",
     "-warp 1 5 -trace -autosave 1 -vibrate 1 -leds 1 -fxlog {out}/fx.log "
     + keys((40, UP, 40), (800, USE, 3), (850, UP, 40), (1700, USE, 3)) + f" {PLAIN}",
     tics=1760, env=HARDWARE, setup=fake_hardware,
     check=all_of(back_at_start(E1M5_START, (800, 1700)), has_save(9),
                  effects(motor_1=2, leds_red=1, leds_as_found=1)),
     doc="dying twice in the nukage: back to the autosave both times; motor and lights")

IDCLEV15 = typed(100, "idclev15")
case("autosave-level", "play",
     "-warp 1 1 -trace -autosave 1 " + keys(*IDCLEV15, (260, UP, 40), (1100, USE, 3)) + f" {PLAIN}",
     tics=1160, check=all_of(back_at_start(E1M5_START, (1100,)), visited(1, 5, 5)),
     doc="after a level change it is the new level's autosave that dying returns to")
# Options, Pager extras, Autosave: off before the level change, on again after it
EXTRAS_MENU_1 = [(40, ESC), (46, DOWN), (52, ENTER), (58, UP), (64, ENTER),
                 (70, DOWN), (76, DOWN), (82, ENTER), (88, ESC)]
EXTRAS_MENU_2 = [(220, ESC), (226, ENTER), (232, ENTER), (238, ENTER), (244, ESC)]
case("autosave-stale", "play",
     "-warp 1 1 -trace -autosave 1 -features {out}/extras.cfg "
     + keys(*EXTRAS_MENU_1, *IDCLEV15, *EXTRAS_MENU_2, (260, UP, 40), (1100, USE, 3)) + f" {PLAIN}",
     tics=1160, keyframes=(85,),
     check=all_of(back_at_start(E1M5_START, (1100,)), visited(1, 5, 5)),
     doc="... and an autosave left from another level is not loaded")

case("secret-on", "play", f"-warp 1 1 -secrets 1 {PLAIN}", wad="secret", tics=30, keyframes=(20,),
     doc="a secret found: the message")
case("secret-off", "play", f"-warp 1 1 {PLAIN}", wad="secret", tics=30, keyframes=(20,),
     same_sim="secret-on", doc="... and none with the option off")
case("crosshair", "play", f"-warp 1 1 -crosshair 1 {PLAIN}", tics=40, keyframes=(30,),
     doc="the crosshair")
case("fire-effects", "play",
     "-warp 1 3 -vibrate 2 -leds 1 -fxlog {out}/fx.log "
     + keys((40, UP, 25), (90, FIRE, 3), (120, FIRE, 3)) + f" {PLAIN}",
     tics=140, env=HARDWARE, setup=fake_hardware, check=effects(motor_1=1, leds_as_found=1),
     doc="vibration set to all: a pulse for a shot; all put back at exit")


def loaded_where_saved(run):
    sx, sy, _ = run.at(104)                 # saved just after 102, standing still
    lx, ly, _ = run.at(290)                 # loaded at 266, before walking on
    bad = []
    if math.hypot(lx - sx, ly - sy) > 3:
        bad.append(f"saved at ({sx:.0f}, {sy:.0f}), after loading at ({lx:.0f}, {ly:.0f})")
    mx, my, _ = run.at(250)
    if math.hypot(mx - sx, my - sy) < 100:
        bad.append("the player did not move away between saving and loading")
    return bad


case("save-load", "play",
     "-warp 1 1 -trace " + keys((20, UP, 30), (90, F2), (96, ENTER), (102, ENTER), (120, RIGHT, 30),
                                (160, UP, 80), (260, F3), (266, ENTER), (300, UP, 40)) + f" {PLAIN}",
     tics=420, keyframes=(110, 290),
     check=all_of(loaded_where_saved, has_save(0), visited(1, 1)),
     doc="save, walk off, load: back where the save was made")

case("cheats", "play",
     "-warp 1 1 " + keys(*typed(20, "iddqd"), *typed(60, "idkfa"), (110, ord("3")), (150, FIRE, 10),
                         (180, ord("4")), (220, FIRE, 20), (260, ord("5")), (300, FIRE, 6),
                         (340, ord("2")), (380, FIRE, 4), (400, ord("1")), (440, FIRE, 10),
                         *typed(540, "iddt"), (580, TAB))
     + f" {PLAIN}",
     tics=620, keyframes=(100, 160, 235, 312, 450, 600),
     doc="god mode, all weapons, each weapon fired, the full map")

# ---- stress ----

# walk forward and press Use, again and again: a new level forgets held keys
TOUR_KEYS = [e for t in range(10, 3200, 50) for e in ((t, UP, 44), (t + 30, USE))]
case("tour", "stress", "-warp 1 1 " + keys(*TOUR_KEYS), wad="tour", tics=3200,
     keyframes=(120, 190, 1440, 2400, 3100), check=visited(1, 2, 3, 9, 4, 5, 6, 7, 8),
     doc="all nine maps, each ended at once: every intermission, the finale")

ROUND = (2, 3, 4, 5, 6, 7, 8, 9, 1)
CYCLE = [e for i, m in enumerate(ROUND * 3) for e in typed(20 + 50 * i, f"idclev1{m}", 4)]
case("levels", "stress", "-warp 1 1 " + keys(*CYCLE), tics=1400,
     check=all_of(visited(1, *ROUND * 3), no_leak),
     doc="every map loaded three times over: memory comes back")

for n in range(1, 10):
    skill = 5 if n >= 7 else 4
    case(f"monkey-e1m{n}", "stress", f"-warp 1 {n} -skill {skill} -monkey {n}", tics=3000,
         doc=f"random input on E1M{n}, {'nightmare' if skill == 5 else 'ultra-violence'}")
case("monkey-lo", "stress", "-warp 1 5 -skill 4 -monkey 55", build="lo", tics=3000,
     doc="random input at 320x200")
case("monkey-extras", "stress",
     "-warp 1 2 -skill 4 -monkey 22 -alwaysrun 1 -autouse 1 -autosave 1 -secrets 1 "
     "-crosshair 2 -vibrate 2 -leds 1 -fxlog {out}/fx.log",
     tics=3000, env=HARDWARE, setup=fake_hardware, check=effects(leds_as_found=1),
     doc="random input with every Pager extra on")
case("pace-fast", "stress", "-warp 1 2 -skill 4 -monkey 5 -frametime 6", tics=700,
     doc="five frames per tic: interpolation on every frame")
case("pace-slow", "stress", "-warp 1 2 -skill 4 -monkey 5 -frametime 150", tics=3000,
     doc="five tics per frame")
case("soak", "stress", "", tics=12000, hash=350,
     doc="left alone on the title screen: the demo loop for six minutes")
case("monkey-long", "stress", "-warp 1 6 -skill 4 -monkey 66", tics=40000, hash=350, slow=True,
     timeout=600, doc="random input for twenty minutes of game time")

# ---- sound ----

def sound(name, scene, options, doc):
    case(name, "sound", f"-script {{root}}/tools/sound-scenes/{scene}.txt {options}",
         program="sndlab", end="quit", perf="insn", hash=0, stats=False, doc=doc)


for scene, what in (("combat", "a fire fight"), ("solo", "single effects"),
                    ("mix", "effects over music"), ("music-e1m1", "the E1M1 music"),
                    ("torture", "the mixer overloaded")):
    sound(f"snd-{scene}", scene, "", f"{what}, default options")
sound("snd-lab15", "combat", "-sndres 3400 -sndboost 12 -gamevol 15 -sndrate 22050 -sndpc 1 -sndpcgain 200",
      "a fire fight with DOOM Lab 15's options")
sound("snd-opl", "music-e1m1", "-mussynth opl", "the E1M1 music on the software OPL2")

# ---- ext: other IWADs, hashes only ----

for wad, demos in (("doom", 4), ("doom2", 3), ("tnt", 3), ("plutonia", 3)):
    for n in range(1, demos + 1):
        case(f"ext-{wad}-demo{n}", "ext", f"-timedemo demo{n}", wad=wad, end="demo",
             doc=f"DEMO{n} of {wad}.wad")
case("ext-doom2-monkey", "ext", "-warp 15 -skill 4 -monkey 15", wad="doom2", tics=3000,
     doc="random input on MAP15 of doom2.wad")
case("ext-plutonia-monkey", "ext", "-warp 32 -skill 4 -monkey 32", wad="plutonia", tics=3000,
     doc="random input on MAP32 of plutonia.wad")

# ---- wads ----
# What install-wads.sh puts on the Pager, loaded the way its payloads load
# it. With the camera at every thing of a map (-sweep) the level has to
# load, every view has to draw, and no wall or sprite may be left out
# because its table is full. 180 maps, three quarters of a minute, so not
# part of a plain run: tests/run --full, or tests/run 'wads-*'.

SIGIL2_WAD = ROOT / "build/test/wads/sigil2-compat.wad"
SIGIL2 = f"-merge {SIGIL2_WAD}"


def make_sigil2(out, dst=SIGIL2_WAD):
    """
    SIGIL II as install-wads.sh installs it: converted to Episode 1. One
    copy for all the cases, which run side by side: each makes it under a
    name of its own and renames it.
    """
    new = out / "sigil2-compat.new"
    subprocess.run([sys.executable, str(ROOT / "tools/make-sigil2-compat.py"),
                    str(ROOT / "wads/sigil2.wad"), str(new)],
                   check=True, stdout=subprocess.DEVNULL)
    dst.parent.mkdir(parents=True, exist_ok=True)
    os.replace(new, dst)


def make_sigil2_route(out):
    """... and maps 1, 2, 3, 9 and 4 end a few steps from their start, map 3 by its secret exit."""
    make_sigil2(out, out / "route.wad")
    wad = wadpatch.Wad(out / "route.wad")
    for n in (1, 2, 3, 9, 4):
        exit_across(wad.map(f"E1M{n}"), 124 if n == 3 else 52)
    wad.save(out / "route.wad")


def tables_fit(run):
    s = run.stats
    return [f"{name}: all {s[name]} in use, the rest was not drawn"
            for name in ("drawsegs", "vissprites")
            if name in s and s[name] >= s.get(name + "_limit", s[name] + 1)]


WAD_SETS = (
    # name, IWAD, how the payload loads the PWAD, the PWAD, its maps (episode, map)
    ("doom", "doom", "", None, [(e, m) for e in range(1, 5) for m in range(1, 10)]),
    ("doom2", "doom2", "", None, [(0, m) for m in range(1, 33)]),
    ("tnt", "tnt", "", None, [(0, m) for m in range(1, 33)]),
    ("plutonia", "plutonia", "", None, [(0, m) for m in range(1, 33)]),
    ("nerve", "doom2", "-file " + str(ROOT / "wads/nerve.wad"), "wads/nerve.wad",
     [(0, m) for m in range(1, 10)]),
    ("master", "doom2", "-file " + str(ROOT / "wads/masterlevels.wad"), "wads/masterlevels.wad",
     [(0, m) for m in range(1, 22)]),
    ("sigil", "doom", "-file " + str(ROOT / "wads/sigil.wad"), "wads/sigil.wad",
     [(3, m) for m in range(1, 10)]),
    ("sigil2", "doom", SIGIL2, "wads/sigil2.wad", [(1, m) for m in range(1, 10)]),
)
for name, iwad, load, pwad, maps in WAD_SETS:
    for e, m in maps:
        where = f"e{e}m{m}" if e else f"map{m:02d}"
        case(f"wads-{name}-{where}", "wads",
             f"{load} -skill 4 -warp {e or ''} {m} -sweep 8 -nointerp -frametime 25",
             wad=iwad, needs=(pwad,) if pwad else (), setup=make_sigil2 if load == SIGIL2 else None,
             tics=10 ** 6, hash=0, golden=False, slow=True, check=tables_fit, timeout=900,
             doc=f"{name}, {where.upper()}: the camera at every thing")

case("wads-sigil2-route", "wads", "-merge {out}/route.wad -nomonsters -warp 1 1 " + keys(*TOUR_KEYS),
     wad="doom", needs=("wads/sigil2.wad",), setup=make_sigil2_route, tics=700, hash=0,
     golden=False, slow=True, check=visited(1, 2, 3, 9, 4),
     doc="SIGIL II: the secret exit of map 3 leads to map 9, and that to map 4")
case("wads-sigil2-save", "wads",
     f"{SIGIL2} -skill 4 -warp 1 7 " + keys((60, F2), (66, ENTER), (72, ENTER)),
     wad="doom", needs=("wads/sigil2.wad",), setup=make_sigil2, tics=200, hash=0,
     golden=False, slow=True, check=all_of(has_save(0), visited(7)),
     doc="SIGIL II: a save on its largest map, larger than the original game allows")
