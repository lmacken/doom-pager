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
import struct
import subprocess
import sys
import time

from harness import Case, ROOT, played_before
import wadpatch
import musmidi
import png

UP, DOWN, LEFT, RIGHT = 173, 175, 172, 174
USE, FIRE, ESC, ENTER, TAB = 162, 163, 27, 13, 9
F1, F2, F3, F4, F5, F6, F7, F8, F11 = 187, 188, 189, 190, 191, 192, 193, 194, 215
MINUS, EQUALS, PAUSE, BACKSPACE = 45, 61, 255, 127

GROUPS = {
    "demo": "the demos in the IWAD have to play tic for tic as they did",
    "payload": "what the payloads ask of the Pager, on firmware old and new (no engine runs)",
    "render": "what the screen shows, in each display mode",
    "play": "scripted situations: the Pager extras, saving, the menus",
    "stress": "longer and rougher: every map, random input, odd frame pacing",
    "sound": "the sound module, rendered to files",
    "perf": "what a frame costs, in instructions",
    "direct": "the view drawn straight into the panel's image (-direct): the same game, the same picture",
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


# A UMAPINFO lump of our own for the shareware maps, with something of
# each kind in it: E1M1's secret exit leads to E1M9 past a text, E1M9 leads
# to E1M3, and the game ends there without a tally.
UMAPINFO_OWN = """\
// what a WAD can say about its maps
map E1M1
{
    LevelName = "Hangar Again"
    label = "First"
    next = "E1M2"
    nextsecret = "E1M9"
    partime = 77
    music = "D_E1M4"
    intertextsecret = "A secret way.",
                      "On two lines."
    interbackdrop = "FLOOR5_1"
    not_known_here = 1, "two", three
}

/* E1M9: no text, though the secret
   exit before it had one */
map E1M9
{
    levelname = "Between"
    label = clear
    next = "E1M3"
    intertext = clear
    bossaction = clear
}

map E1M3
{
    levelname = "The Last"
    endgame = true
    nointermission = true
}
"""


def wad_mapinfo(wad):
    """The shareware maps in an order of our own, by a UMAPINFO lump."""
    wad.add_lump("UMAPINFO", UMAPINFO_OWN.encode("ascii"))


def wad_mapinfo_bad(wad):
    """A UMAPINFO lump that cannot be read to its end."""
    wad.add_lump("UMAPINFO", b'map E1M1\n{\n    levelname = "Never closed\n}\n')


# A DEHACKED patch of our own, with something for each way a patch says
# things: a thing's property, a setting of the game, a text replaced by its
# length, and the two sections of BEX that are read.
DEHACKED_OWN = """\
Patch File for DeHackEd v3.0
# a patch for the tests

Doom version = 19
Patch format = 6

Thing 2 (Trooper)
Hit points = 400

Misc 0
Initial Health = 50
Initial Bullets = 77

Text 12 9
E1M1: HangarE1M1: Den

[PARS]
par 1 1 88

[STRINGS]
HUSTR_E1M2 = E1M2: Reactor
"""


def wad_dehacked(wad):
    """The shareware game with a DEHACKED lump."""
    wad.add_lump("DEHACKED", DEHACKED_OWN.encode("ascii"))


# A patch as they are written for Boom: without the line DeHackEd begins
# its files with, its sections in brackets (one with an empty line in it),
# flags by their names. With two things in it that cannot be used.
DEHACKED_BEX = """\
[PARS]
par 1 1 99

par 1 2 111

Thing 2 (Trooper)
Bits = SOLID+SHOOTABLE+COUNTKILL
No such field = 5

[CODEPTR]
FRAME 631 = NULL
FRAME 632 = Mushroom
"""


def wad_dehacked_bex(wad):
    """The shareware game with a DEHACKED lump in the BEX form."""
    wad.add_lump("DEHACKED", DEHACKED_BEX.encode("ascii"))


def wad_both_lumps(wad):
    """A par time for E1M1 from each lump: UMAPINFO's is the one that counts."""
    wad.add_lump("DEHACKED", DEHACKED_OWN.encode("ascii"))
    wad.add_lump("UMAPINFO", UMAPINFO_OWN.encode("ascii"))


# PWADs bring their music as MIDI files. The shareware game with E1M1's
# song as one, made from its MUS score (tests/musmidi.py), in the ways such
# a file can say the same thing:
def wad_midi(wad):
    """... plainly: one track, event for event."""
    wad.add_lump("D_E1M1", musmidi.mus_to_midi(wad.lump("D_E1M1")))


def wad_midi_rich(wad):
    """... with everything a sequencer adds and a player has to get past."""
    wad.add_lump("D_E1M1", musmidi.mus_to_midi_rich(wad.lump("D_E1M1")))


def wad_midi_tracks(wad):
    """... a track for each channel, as sequencers save."""
    wad.add_lump("D_E1M1", musmidi.mus_to_midi(wad.lump("D_E1M1"), by_channel=True))


def wad_midi_merged(wad):
    """... one track, in the order the tracks of midi_tracks are played in."""
    wad.add_lump("D_E1M1", musmidi.mus_to_midi_merged(wad.lump("D_E1M1")))


def wad_midi_bend(wad):
    """Notes bent further than a MUS score can, and the notes those are."""
    wide, plain = musmidi.bend_pair()
    wad.add_lump("D_BENDW", wide)
    wad.add_lump("D_BENDP", plain)


MIDI_DAMAGED = 150


def wad_midi_damaged(wad):
    """MIDI files nobody meant: cut short, lengths that lie, bytes at random."""
    mus = wad.lump("D_E1M1")
    bases = [musmidi.mus_to_midi(mus), musmidi.mus_to_midi(mus, by_channel=True),
             musmidi.mus_to_midi_rich(mus)]
    for n, data in enumerate(musmidi.damaged(bases, MIDI_DAMAGED)):
        wad.add_lump(f"D_F{n:03}", data)


WAD_RECIPES = {"tour": wad_tour, "secret": wad_secret, "exitnear": wad_exitnear,
               "mapinfo": wad_mapinfo, "mapinfo_bad": wad_mapinfo_bad,
               "dehacked": wad_dehacked, "dehacked_bex": wad_dehacked_bex,
               "both_lumps": wad_both_lumps,
               "midi": wad_midi, "midi_rich": wad_midi_rich, "midi_tracks": wad_midi_tracks,
               "midi_merged": wad_midi_merged, "midi_bend": wad_midi_bend,
               "midi_damaged": wad_midi_damaged}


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


def music_setups(*expected):
    """
    The game asked the sound code for these music setups, in this order
    (the -sndtrace file), and for the level's song whatever the setup.
    """
    def check(run):
        lines = [l.split() for l in (run.dir / "snd.trace").read_text().splitlines()]
        got = [int(l[2]) for l in lines if l[1] == "musicmode"]
        bad = [] if got == list(expected) else [f"music setups asked for: {got}, expected {list(expected)}"]
        if not any(l[1] == "music" and l[2] != "stop" for l in lines):
            bad.append("the level's song was not asked for")
        return bad
    return check


def music_volume(expected):
    """The game set the music volume to this, of 127, and to nothing else."""
    def check(run):
        lines = [l.split() for l in (run.dir / "snd.trace").read_text().splitlines()]
        got = sorted({int(l[2]) for l in lines if l[1] == "musvol"})
        if got != [expected]:
            return [f"music volumes asked for: {got}, expected only {expected}"]
    return check


def audible(*expected, synth):
    """
    sndlab -audible: there was something to hear in these stretches (ms)
    and in no others. In between, the mixer of the game has nothing to do:
    it lets the stream close and sleeps. And a music synth ran for this
    many periods of 8 ms in all (-sndlog).
    """
    def check(run):
        got = [tuple(int(v) for v in l.split())
               for l in (run.dir / "audible.txt").read_text().splitlines()]
        bad = [] if got == list(expected) else [f"audible: {got}, expected {list(expected)}"]
        found = [l for l in (run.out + run.err).splitlines() if "music synth ran for" in l]
        ran = int(found[-1].split("music synth ran for")[1].split()[0]) if found else None
        if ran != synth:
            bad.append(f"a music synth ran for {ran} periods, expected {synth}")
        return bad
    return check


def feature(name, value):
    """The -features file holds this setting."""
    def check(run):
        got = dict(l.split() for l in (run.dir / "extras.cfg").read_text().splitlines())
        if got.get(name) != str(value):
            return [f"extras.cfg: {name} is {got.get(name)}, expected {value}"]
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


def has_save(slot, where=None):
    """A game was saved in this slot (in this directory of the run's, and nowhere else)."""
    def check(run):
        found = [f.parent.name for f in run.dir.rglob(f"doomsav{slot}.dsg")]
        if not found:
            return [f"no save in slot {slot}"]
        if where and found != [where]:
            return [f"save of slot {slot} in {found}, expected in {where}"]
    return check


def fill_slots(out):
    """The save in slot 1 in the other five as well, and a copy of all six to compare with."""
    save = (out / "saves/doomsav0.dsg").read_bytes()
    (out / "kept").mkdir()
    for slot in range(6):
        for folder in (out / "saves", out / "kept"):
            (folder / f"doomsav{slot}.dsg").write_bytes(f"MINE {slot + 1}".encode().ljust(24, b"\0") + save[24:])


def slots(autosave, written=()):
    """The player's own saves are as they were but for these slots; the autosave is of this map."""
    def check(run):
        bad, saves, kept = [], run.dir / "saves", run.dir / "kept"
        for slot in range(6):
            same = (saves / f"doomsav{slot}.dsg").read_bytes() == (kept / f"doomsav{slot}.dsg").read_bytes()
            if same == (slot in written):
                bad.append(f"the player's slot {slot + 1} was " + ("not written" if same else "written over"))
        files = sorted(p.name for p in saves.glob("*.dsg"))
        if files != [f"doomsav{n}.dsg" for n in (0, 1, 2, 3, 4, 5, 9)]:
            bad.append(f"saves found: {files}")
        name = (saves / "doomsav9.dsg").read_bytes()[:24].rstrip(b"\0").decode()
        if name != f"AUTOSAVE {autosave}":
            bad.append(f"the autosave is called {name!r}, expected of {autosave}")
        return bad
    return check


def visited(*maps, episode=None):
    """The run went through these maps, in this order (and all in this episode)."""
    def check(run):
        got = [l["map"] for l in run.levels]
        bad = [] if got == list(maps) else [f"maps visited: {got}, expected {list(maps)}"]
        if episode and any(l["episode"] != episode for l in run.levels):
            bad.append(f"episodes visited: {sorted({l['episode'] for l in run.levels})}, "
                       f"expected only {episode}")
        return bad
    return check


def about(map, episode=None, **want):
    """The level was given this sky, music or title (its WAD can say which)."""
    def check(run):
        got = [a for a in run.about
               if a["map"] == map and episode in (None, a["episode"])]
        if not got:
            return [f"map {map} was not reached"]
        return [f"map {map}: its {k} is {got[0][k]!r}, expected {v!r}"
                for k, v in want.items() if got[0][k] != v]
    return check


def pars(**expected):
    """The par times shown after these maps, in seconds (m3=120; -1: none is shown)."""
    def check(run):
        got = {f"m{t['map']}": t["par"] for t in run.tallies}
        return [f"par time after map {m[1:]}: {got.get(m)}, expected {want}"
                for m, want in expected.items() if got.get(m) != want]
    return check


def floor_of(sector, below=None, at=None):
    """Where the floor of this sector was when the run ended (-sector N)."""
    def check(run):
        got = run.sectors.get(sector, {}).get("floor")
        if got is None:
            return [f"sector {sector} was not reported"]
        if below is not None and not got < below:
            return [f"the floor of sector {sector} is at {got}, expected below {below}"]
        if at is not None and got != at:
            return [f"the floor of sector {sector} is at {got}, expected at {at}"]
    return check


def said(text):
    """The game printed this, or wrote it as an error."""
    def check(run):
        return [] if text in run.out or text in run.err else [f"nothing printed about {text!r}"]
    return check


def hit_points(thing, expected):
    """What a thing of this type starts with (-thing N, numbered from 1 as in DEHACKED)."""
    def check(run):
        got = run.things.get(thing)
        return [] if got == expected else [f"thing {thing} has {got} hit points, expected {expected}"]
    return check


def flags_of(thing, expected):
    """A thing type's flags (-thing N)."""
    def check(run):
        got = run.flags.get(thing)
        return [] if got == expected else [
            f"thing {thing} has the flags {got if got is None else hex(got)}, expected {hex(expected)}"]
    return check


def acts(state, expected):
    """Whether a state (frame) has an action (-state N)."""
    def check(run):
        got = run.states.get(state)
        return [] if got == expected else [f"state {state}: action {got}, expected {expected}"]
    return check


def player_has(**expected):
    """What the player had when the run ended (-thing N prints it): health, bullets."""
    def check(run):
        return [f"the player's {k} is {run.player.get(k)}, expected {v}"
                for k, v in expected.items() if run.player.get(k) != v]
    return check


def finales(*parts):
    """
    The run showed these parts of a finale and no others, (map, part) each:
    0 the text, 1 the picture after it, 2 the cast.
    """
    def check(run):
        got = [(f["map"], f["stage"]) for f in run.finales]
        return [] if got == list(parts) else [f"finale: {got}, expected {list(parts)}"]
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


# ---- payload ----
#
# The payloads of the release, run here against stand-ins for the Pager's
# commands and services that write down what they are asked: what a
# payload does to the Pager before the game and after it, on firmware old
# and new, whatever becomes of the game.

PAYLOADS = ROOT / "payloads/user/games"
PAGER_COMMANDS = ("LOG", "WAIT_FOR_INPUT", "START_SPINNER", "STOP_SPINNER", "TEXT_PICKER",
                  "NUMBER_PICKER", "IP_PICKER")
# what firmware 1.0.8, 1.1.2 and later added
NEW_COMMANDS = ("LIST_PICKER", "ERROR_DIALOG", "UI_TAKEOVER", "UI_RELEASE", "PINEAPPLE_PINEAPD_STOP",
                "PINEAPPLE_PINEAPD_RESPAWN")
SERVICES = ("php8-fpm", "nginx", "bluetoothd", "pineapplepager", "pineapd")
DEATHMATCH = "Deathmatch (online)"


def pager_stage(firmware="new", takeover=0, game=0, wad=True, engine=True, stopped=False,
                files=(), pick=None, cancel=False, last=None):
    """
    setup: a folder that is the Pager as a payload sees it. Every command
    and every service adds a line to calls.txt. takeover and game are the
    exit codes of UI_TAKEOVER and of the engine. stopped: the payload is
    told to end while the game runs (as "stop payload" does). files: other
    WADs on the Pager, (path from the folder the payloads are in, IWAD or
    PWAD, the names of its lumps[, a text inside: its GAMECONF, if it has that lump]). pick: what the list of games is answered with (as
    it comes up, if nothing is said); cancel: it is backed out of. last:
    the game that was played last. wad: where the shareware WAD is: True,
    in the payload's wads/ folder, as it comes; "beside", next to the
    engine, where earlier releases had it; "both"; False, nowhere.
    """
    def setup(out):
        def tool(path, body=""):
            # (one line a call, whatever it was given)
            path.write_text('#!/bin/bash\na="$*"; a="${a//$\'\\n\'/ }"\n'
                            'echo "$(basename "$0")${a:+ $a}" >> "%s/calls.txt"\n%s' % (out, body))
            path.chmod(0o755)
        for d in ("bin", "initd", "home"):
            (out / d).mkdir()
        for name in PAGER_COMMANDS + (NEW_COMMANDS if firmware == "new" else ()):
            body = ""
            if name == "UI_TAKEOVER":
                body = f"exit {takeover}\n"
            elif name == "LIST_PICKER":
                # (the real one prints the option chosen: here what the case
                # says for the list of games, otherwise the one it comes up with)
                body = ("exit 1\n" if cancel else
                        ('[ "$1" = DOOM ] && { echo "%s"; exit 0; }\n' % pick if pick else "")
                        + 'echo "${@: -1}"\n')
            tool(out / "bin" / name, body)
        for name in SERVICES:
            tool(out / "initd" / name)
        if engine:
            tool(out / "home/doomgeneric", ("kill -TERM $PPID\nsleep 0.3\n" if stopped else "")
                 + f"echo 'the last line of the game log'\nexit {game}\n")
        if wad in (True, "both"):
            (out / "home/wads").mkdir()
            (out / "home/wads/doom1.wad").write_bytes(b"IWAD")
        if wad in ("beside", "both"):
            (out / "home/doom1.wad").write_bytes(b"IWAD")
        for path, kind, lumps, *rest in files:
            text = rest[0] if rest else ""
            (out / path).parent.mkdir(parents=True, exist_ok=True)
            # (a WAD as far as its header and directory go: the lumps
            # named, all empty, after a text that is nobody's, or is what
            # the lump GAMECONF holds if there is one)
            names = lumps.split()
            (out / path).write_bytes(
                kind.encode() + struct.pack("<ii", len(names), 12 + len(text)) + text.encode()
                + b"".join(struct.pack("<ii8s", 12, len(text) if n == "GAMECONF" else 0, n.encode())
                           for n in names))
        if last:
            (out / "home/last-game").write_text(last + "\n")
    return setup


def payload_calls(*expected, any_order=(), engine=None):
    """
    The payload asked the Pager for exactly this, in this order (first
    words of the lines of calls.txt; a line may give the arguments too).
    any_order: what it starts in the background at the end. engine: what
    the engine was started with, word for word up to there ({out} is the
    stage).
    """
    def check(run):
        # (what the payload starts in the background may still be on its way)
        for _ in range(30):
            got = (run.dir / "calls.txt").read_text().splitlines() if (run.dir / "calls.txt").exists() else []
            if len(got) >= len(expected) + len(any_order):
                break
            time.sleep(0.1)
        tail = sorted(got[len(expected):])
        head = got[:len(expected)]
        ok = len(head) == len(expected) and all(g == e or g.startswith(e + " ") for g, e in zip(head, expected))
        bad = []
        if not ok or tail != sorted(any_order):
            bad += ["the payload asked for:  " + ", ".join(got),
                    "expected:  " + ", ".join(expected) + (" and then, in any order: " + ", ".join(sorted(any_order)) if any_order else "")]
        if engine is not None:
            want = "doomgeneric " + engine.format(out=run.dir)
            if not any(g.startswith(want) for g in got):
                bad += ["the engine was started as:  " + "; ".join(g for g in got if g.startswith("doomgeneric")),
                        "expected:  " + want]
        return bad
    return check


def payload_case(name, doc, payload="doom", expect=(), any_order=(), engine=None, takeover_as="ui", **stage):
    """takeover_as: the payload's TAKEOVER setting (ui: it asks the Pager to
    lend its screen; None: as the payload has it, which is the old way)."""
    env = {"_PAYLOAD_HOME": "{out}/home", "INITD": "{out}/initd"}
    if takeover_as:
        env["TAKEOVER"] = takeover_as
    case(name, "payload", f"{PAYLOADS}/{payload}/payload.sh", program="script", end="quit", golden=False,
         hash=0, stats=False, timeout=60, env=env,
         setup=pager_stage(**stage), check=payload_calls(*expect, any_order=any_order, engine=engine), doc=doc)


# the picture the payload asks the engine for
LOOK_ARGS = "-direct -truelight -translucent -brightmaps"
BEFORE = ("LIST_PICKER DOOM DOOM (Shareware) " + DEATHMATCH + " DOOM (Shareware)", "LOG DOOM (Shareware)",
          "WAIT_FOR_INPUT")
SHAREWARE_GAME = "-iwad {out}/home/wads/doom1.wad -features {out}/home/extras.cfg " + LOOK_ARGS
payload_case("payload-ui", "firmware with UI_TAKEOVER: the screen is borrowed, the Pager's program stays",
             expect=BEFORE + ("bluetoothd stop", "UI_TAKEOVER", "PINEAPPLE_PINEAPD_STOP", "doomgeneric -iwad",
                              "PINEAPPLE_PINEAPD_RESPAWN on", "UI_RELEASE"),
             any_order=("bluetoothd start", "LOG DOOM exited."), engine=SHAREWARE_GAME)
payload_case("payload-ui-error", "... and when the game stops with an error, the Pager shows its last words",
             game=255,
             expect=BEFORE + ("bluetoothd stop", "UI_TAKEOVER", "PINEAPPLE_PINEAPD_STOP", "doomgeneric -iwad",
                              "PINEAPPLE_PINEAPD_RESPAWN on", "UI_RELEASE"),
             any_order=("bluetoothd start", "LOG red DOOM stopped (exit 255): the last line of the game log",
                        "ERROR_DIALOG DOOM stopped: the last line of the game log"))
payload_case("payload-ui-stopped", "... and when the payload is stopped during the game, the Pager still gets everything back",
             stopped=True,
             expect=BEFORE + ("bluetoothd stop", "UI_TAKEOVER", "PINEAPPLE_PINEAPD_STOP", "doomgeneric -iwad",
                              "PINEAPPLE_PINEAPD_RESPAWN on", "UI_RELEASE"),
             any_order=("bluetoothd start",))
payload_case("payload-ui-refused", "the Pager refuses the takeover: its program is stopped, as on old firmware",
             takeover=1,
             expect=BEFORE + ("bluetoothd stop", "UI_TAKEOVER", "php8-fpm stop", "nginx stop", "pineapplepager stop",
                              "pineapd stop", "doomgeneric -iwad"),
             any_order=("php8-fpm start", "nginx start", "pineapplepager start", "pineapd start", "bluetoothd start",
                        "LOG DOOM exited. Press any button...", "WAIT_FOR_INPUT"))
payload_case("payload-service", "as the payload is set: the Pager's program is stopped for the game though it could lend its screen",
             takeover_as=None,
             expect=BEFORE + ("START_SPINNER Loading DOOM...", "bluetoothd stop", "php8-fpm stop", "nginx stop",
                              "pineapplepager stop", "pineapd stop", "doomgeneric -iwad"),
             any_order=("php8-fpm start", "nginx start", "pineapplepager start", "pineapd start", "bluetoothd start",
                        "LOG DOOM exited. Press any button...", "WAIT_FOR_INPUT"), engine=SHAREWARE_GAME)
payload_case("payload-old", "firmware before 1.0.8: no list, the game played last; the Pager's program is stopped for it",
             firmware="old",
             expect=("LOG DOOM (Shareware)", "WAIT_FOR_INPUT", "START_SPINNER Loading DOOM...", "bluetoothd stop",
                     "php8-fpm stop", "nginx stop", "pineapplepager stop", "pineapd stop", "doomgeneric -iwad"),
             any_order=("php8-fpm start", "nginx start", "pineapplepager start", "pineapd start", "bluetoothd start",
                        "LOG DOOM exited. Press any button...", "WAIT_FOR_INPUT"), engine=SHAREWARE_GAME)
payload_case("payload-no-wad", "no WAD: an error on the Pager's screen, and nothing is taken from the Pager",
             wad=False, expect=("LOG red ERROR: No WAD in", "ERROR_DIALOG DOOM: No WAD in"))
# (the shareware WAD came beside the engine in earlier releases, and an
# install that was copied over has it there still)
SHAREWARE_RUN = dict(expect=BEFORE + ("bluetoothd stop", "UI_TAKEOVER", "PINEAPPLE_PINEAPD_STOP", "doomgeneric -iwad",
                                      "PINEAPPLE_PINEAPD_RESPAWN on", "UI_RELEASE"),
                     any_order=("bluetoothd start", "LOG DOOM exited."))
payload_case("payload-wad-beside", "the shareware WAD beside the engine, where earlier releases had it, is found there",
             wad="beside", engine="-iwad {out}/home/doom1.wad -features {out}/home/extras.cfg " + LOOK_ARGS,
             **SHAREWARE_RUN)
payload_case("payload-wad-twice", "... and with the one in wads/ there as well, the game is in the list once and wads/ is played",
             wad="both", engine=SHAREWARE_GAME, **SHAREWARE_RUN)
payload_case("payload-cancel", "the list of games is backed out of: nothing is started, nothing is taken",
             cancel=True, expect=(BEFORE[0],))

# Every WAD in the payload's wads/ folder is a game, in the list by its
# name if it is one everybody knows and by its file's name otherwise; each
# has a folder of saves of its own.
WADS = (("home/wads/doom.wad", "IWAD", ""), ("home/wads/DOOM2.WAD", "IWAD", ""),
        ("home/wads/SIGIL_V1_23.wad", "PWAD", "E5M1"), ("home/wads/sigil2.wad", "PWAD", "E6M1"),
        ("home/wads/nerve.wad", "PWAD", "MAP01"), ("home/wads/plutonia.wad", "IWAD", ""),
        ("home/wads/sigil-compat.wad", "PWAD", "E3M1"))
# (the list is in the order of the alphabet, deathmatch after the WADs)
ALL_GAMES = ("DOOM (Shareware)", "DOOM II", "No Rest for the Living", "Plutonia", "SIGIL", "SIGIL II",
             "The Ultimate DOOM", DEATHMATCH)
LIST_ALL = "LIST_PICKER DOOM " + " ".join(ALL_GAMES)
AFTER_UI = ("bluetoothd stop", "UI_TAKEOVER", "PINEAPPLE_PINEAPD_STOP", "doomgeneric -iwad",
            "PINEAPPLE_PINEAPD_RESPAWN on", "UI_RELEASE")
payload_case("payload-pick", "every game in wads/ is in the list, by whatever case its file is named; Plutonia is picked",
             files=WADS, pick="Plutonia",
             expect=(LIST_ALL + " DOOM (Shareware)", "LOG Plutonia", "WAIT_FOR_INPUT") + AFTER_UI,
             any_order=("bluetoothd start", "LOG DOOM exited."),
             engine="-iwad {out}/home/wads/plutonia.wad -savedir {out}/home/saves/plutonia "
                    "-features {out}/home/extras.cfg " + LOOK_ARGS)
payload_case("payload-pick-addon", "an add-on: its game's WAD and its own, and saves of its own",
             files=WADS, pick="SIGIL II",
             expect=(LIST_ALL + " DOOM (Shareware)", "LOG SIGIL II", "WAIT_FOR_INPUT") + AFTER_UI,
             any_order=("bluetoothd start", "LOG DOOM exited."),
             engine="-iwad {out}/home/wads/doom.wad -merge {out}/home/wads/sigil2.wad "
                    "-savedir {out}/home/saves/sigil2 -features {out}/home/extras.cfg " + LOOK_ARGS)
# (The Pager shows the option the list comes up on, the one named last, on
# top of the list: so that is always the first, and the list is seen in
# its order. The game played last is what starts where there is no list.)
payload_case("payload-list-order", "the list comes up on its first entry, whatever was played last",
             files=WADS, last="Plutonia",
             expect=(LIST_ALL + " DOOM (Shareware)", "LOG DOOM (Shareware)", "WAIT_FOR_INPUT") + AFTER_UI,
             any_order=("bluetoothd start", "LOG DOOM exited."), engine=SHAREWARE_GAME)
payload_case("payload-last", "firmware before 1.0.8, no list: the game played last is started",
             firmware="old", files=WADS, last="No Rest for the Living",
             expect=("LOG No Rest for the Living", "WAIT_FOR_INPUT", "START_SPINNER Loading DOOM...", "bluetoothd stop",
                     "php8-fpm stop", "nginx stop", "pineapplepager stop", "pineapd stop", "doomgeneric -iwad"),
             any_order=("php8-fpm start", "nginx start", "pineapplepager start", "pineapd start", "bluetoothd start",
                        "LOG DOOM exited. Press any button...", "WAIT_FOR_INPUT"),
             engine="-iwad {out}/home/wads/DOOM2.WAD -file {out}/home/wads/nerve.wad -savedir {out}/home/saves/nerve -features")
# A WAD nobody has heard of, under its file's name: by itself if it is an
# IWAD, otherwise on the game its maps are for.
# (Which game a WAD's maps are for is read from its directory: one map
# that is not the first is enough, and a text that says MAP01 is not one.)
UNKNOWN = (("home/wads/doom2.wad", "IWAD", ""), ("home/wads/Anymaps.wad", "PWAD", "CREDIT MAP07 THINGS"),
           ("home/wads/owngame.wad", "IWAD", "MAP01 THINGS"),
           ("home/wads/e1remix.wad", "PWAD", "E1M1 THINGS", "plays like MAP01 of the other game"))
LIST_UNKNOWN = ("LIST_PICKER DOOM Anymaps DOOM (Shareware) DOOM II e1remix owngame " + DEATHMATCH
                + " Anymaps")
payload_case("payload-any-wad", "a WAD nobody has heard of, with maps for DOOM II: on doom2.wad, saves of its own",
             files=UNKNOWN, pick="Anymaps",
             expect=(LIST_UNKNOWN, "LOG Anymaps", "WAIT_FOR_INPUT") + AFTER_UI,
             any_order=("bluetoothd start", "LOG DOOM exited."),
             engine="-iwad {out}/home/wads/doom2.wad -file {out}/home/wads/Anymaps.wad "
                    "-savedir {out}/home/saves/anymaps -features {out}/home/extras.cfg " + LOOK_ARGS)
# (The engine takes no add-on on the shareware game, "You cannot -file with
# the shareware version", so that one is nobody's game.)
payload_case("payload-any-wad-doom", "... with maps for DOOM and no doom.wad here: it needs doom.wad, the shareware game takes no add-ons",
             files=UNKNOWN, pick="e1remix",
             expect=(LIST_UNKNOWN, "LOG red ERROR: e1remix needs doom.wad, which is not in wads/",
                     "ERROR_DIALOG DOOM: e1remix needs doom.wad, which is not in wads/"))
payload_case("payload-any-iwad", "... a game of its own",
             files=UNKNOWN, pick="owngame",
             expect=(LIST_UNKNOWN, "LOG owngame", "WAIT_FOR_INPUT") + AFTER_UI,
             any_order=("bluetoothd start", "LOG DOOM exited."),
             engine="-iwad {out}/home/wads/owngame.wad -savedir {out}/home/saves/owngame -features")
payload_case("payload-needs", "a WAD whose game is not here is in the list all the same, and says what it needs",
             files=(("home/wads/Anymaps.wad", "PWAD", "MAP01 THINGS"),), pick="Anymaps",
             expect=("LIST_PICKER DOOM Anymaps DOOM (Shareware) " + DEATHMATCH + " Anymaps",
                     "LOG red ERROR: Anymaps needs doom2.wad, which is not in wads/",
                     "ERROR_DIALOG DOOM: Anymaps needs doom2.wad, which is not in wads/"))
payload_case("payload-needs-known", "... and so are the add-ons everybody knows, when their game is not here",
             files=(("home/wads/sigil.wad", "PWAD", "E5M1"), ("home/wads/NERVE.WAD", "PWAD", "MAP01")), pick="SIGIL",
             expect=("LIST_PICKER DOOM DOOM (Shareware) No Rest for the Living SIGIL " + DEATHMATCH + " DOOM (Shareware)",
                     "LOG red ERROR: SIGIL needs doom.wad, which is not in wads/",
                     "ERROR_DIALOG DOOM: SIGIL needs doom.wad, which is not in wads/"))
payload_case("payload-any-wad-twice", "a WAD that is in wads/ and beside the engine as well, in whatever case, is in the list once",
             files=(("home/wads/doom2.wad", "IWAD", ""), ("home/wads/Twice.wad", "PWAD", "MAP01"),
                    ("home/twice.WAD", "PWAD", "MAP01")), pick="Twice",
             expect=("LIST_PICKER DOOM DOOM (Shareware) DOOM II Twice " + DEATHMATCH + " DOOM (Shareware)",
                     "LOG Twice", "WAIT_FOR_INPUT") + AFTER_UI,
             any_order=("bluetoothd start", "LOG DOOM exited."),
             engine="-iwad {out}/home/wads/doom2.wad -file {out}/home/wads/Twice.wad -savedir {out}/home/saves/twice -features")
# What a WAD is called in the list: what it says itself (GAMECONF, which
# also names its game: here against what its maps look like), else what a
# well-known WAD of that file name is called, else its file's name; two
# of one name are told apart; one without maps says so.
GAMECONF = '{"type": "gameconf",\r\n "data": {\r\n  "title": "Arrival",\r\n  "author": "x",\r\n  "iwad": "DOOM2.WAD"}}'
NAMED = (("home/wads/doom.wad", "IWAD", ""), ("home/wads/doom2.wad", "IWAD", ""),
         ("home/wads/arrival.wad", "PWAD", "GAMECONF E1M1 THINGS", GAMECONF),
         ("home/wads/b-side.wad", "PWAD", "GAMECONF MAP01", GAMECONF),
         ("home/wads/freedoom2.wad", "IWAD", "MAP01"),
         ("home/wads/sunlust.wad", "PWAD", "MAP01 THINGS"),
         ("home/wads/textures.wad", "PWAD", "TX_START WALL1 TX_END"))
LIST_NAMED = ("LIST_PICKER DOOM Arrival Arrival (b-side) DOOM (Shareware) DOOM II Freedoom: Phase 2 "
              "Sunlust textures (no maps) The Ultimate DOOM " + DEATHMATCH + " Arrival")
payload_case("payload-named", "a well-known WAD is in the list under its name, and keeps its file's name for its saves",
             files=NAMED, pick="Sunlust",
             expect=(LIST_NAMED, "LOG Sunlust", "WAIT_FOR_INPUT") + AFTER_UI,
             any_order=("bluetoothd start", "LOG DOOM exited."),
             engine="-iwad {out}/home/wads/doom2.wad -file {out}/home/wads/sunlust.wad "
                    "-savedir {out}/home/saves/sunlust -features {out}/home/extras.cfg " + LOOK_ARGS)
payload_case("payload-named-itself", "a WAD that says what it is called and which game it is for: both are taken at its word",
             files=NAMED, pick="Arrival",
             expect=(LIST_NAMED, "LOG Arrival", "WAIT_FOR_INPUT") + AFTER_UI,
             any_order=("bluetoothd start", "LOG DOOM exited."),
             engine="-iwad {out}/home/wads/doom2.wad -file {out}/home/wads/arrival.wad -savedir {out}/home/saves/arrival -features")
payload_case("payload-no-maps", "a WAD without maps says so in the list, and is loaded on DOOM when picked",
             files=NAMED, pick="textures (no maps)",
             expect=(LIST_NAMED, "LOG textures (no maps)", "WAIT_FOR_INPUT") + AFTER_UI,
             any_order=("bluetoothd start", "LOG DOOM exited."),
             engine="-iwad {out}/home/wads/doom.wad -file {out}/home/wads/textures.wad -savedir {out}/home/saves/textures -features")
payload_case("payload-deathmatch", "deathmatch, from the same list: who, how to find the others, then as any game",
             pick=DEATHMATCH,
             expect=(BEFORE[0], "TEXT_PICKER Player Name Pager",
                     "LIST_PICKER Deathmatch Find a match Browse servers Direct connect Find a match") + AFTER_UI,
             any_order=("bluetoothd start", "LOG DOOM exited."),
             engine="-iwad {out}/home/wads/doom1.wad -name Pager -warp 1 1 -altdeath -skill 3 -nomonsters "
                    "-features {out}/home/extras.cfg -timer 10 -automatch " + LOOK_ARGS)


def payload_block(run):
    """The takeover lines of every payload are the ones tools/pager-lib.sh prints."""
    block = run.out
    bad = []
    for path in sorted(PAYLOADS.glob("*/payload.sh")):
        text = path.read_text()
        if "tools/pager-lib.sh" not in text:
            continue                    # not one of the release's
        a = text.index("\n", text.index("# >>> the screen")) + 1
        b = text.index("# <<< from here on")
        if text[a:b] != block:
            bad.append(f"{path.relative_to(ROOT)}: its takeover lines are not those of pager_payload_takeover")
    return bad


case("payload-block", "payload", "-c '. {root}/tools/pager-lib.sh && pager_payload_takeover'", program="script",
     end="quit", golden=False, hash=0, stats=False, timeout=60, check=payload_block,
     doc="the payloads hold the takeover lines of tools/pager-lib.sh, word for word")


# ---- render ----

def demo_look(name, demo, options, tic, doc, **kw):
    """A display option, seen on a demo: the game must not notice it."""
    case(name, "render", f"-timedemo {demo} {options}", end="demo", same_sim=kw.pop("same_sim", demo),
         keyframes=(tic,), doc=doc, **kw)


demo_look("sbar-stretch", "demo3", "-sbar stretch", 350, "status bar stretched over the width")
demo_look("sbar-1x", "demo3", "-sbar 1x", 350, "status bar at its own size, centred")
# The same as a Pager extra kept in extras.cfg: every frame of the demo has
# to be the one the option draws.
for name, value, twin in (("statusbar-kept", 1, "sbar-stretch"), ("statusbar-kept-1x", 2, "sbar-1x")):
    demo_look(name, "demo3", "-features {out}/extras.cfg", 350,
              f"the status bar setting kept in the file ({value}): what -sbar draws", same_pix=twin,
              setup=lambda out, v=value: (out / "extras.cfg").write_text(f"statusbar {v}\n"))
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


DOOR = "-warp 1 3 -frametime 9 " + keys((20, UP, 30), (56, USE)) + f" {PLAIN}"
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
# After quitting: the last row of the Load menu. First a game with a save in
# slot 1 and an autosave of E1M5; the other slots are filled for it. Then,
# from the title: the menu, Load Game, up from slot 1 round to the last row.
AUTOSAVED_E1M5 = played_before(
    "-savedir {out}/saves -warp 1 1 -autosave 1 "
    + keys((40, F2), (46, ENTER), (52, ENTER), *IDCLEV15) + f" {PLAIN}", 220, fill_slots)
RESUME = [(40, ESC), (46, DOWN), (52, DOWN), (58, ENTER), (70, UP), (82, ENTER)]
case("autosave-resume", "play",
     "-savedir {out}/saves -trace -autosave 1 " + keys(*RESUME) + f" {PLAIN}",
     tics=160, setup=AUTOSAVED_E1M5, keyframes=(76, 150),
     check=all_of(visited(5), back_at_start(E1M5_START, (82,)), slots("E1M5")),
     doc="after quitting, the autosave from the Load menu: the level it was made in, and no save written")
# ... and on: the next level saves itself, and the first quicksave asks for
# a slot, where up from slot 1 is slot 6 and not the autosave
case("autosave-own-slot", "play",
     "-savedir {out}/saves -trace -autosave 1 "
     + keys(*RESUME, *typed(160, "idclev16"), (280, F6), (290, UP), (300, ENTER), (310, ENTER), (340, F6))
     + f" {PLAIN}",
     tics=400, setup=AUTOSAVED_E1M5, keyframes=(296,),
     check=all_of(visited(5, 6), slots("E1M6", written=(5,))),
     doc="... the next level's autosave and a quicksave: only the slot the player picked is written")
case("autosave-none", "play", "-autosave 1 " + keys(*RESUME) + f" {PLAIN}",
     tics=120, hash=0, golden=False, check=visited(),
     doc="... and with no autosave there, that row does nothing")

# Options, Pager extras, up to the last row, Music: through the setups to the
# right, one back, on with Select, on to the last, round past it to none,
# and back
MUSIC_MENU = [(40, ESC), (46, DOWN), (52, ENTER), (58, UP), (64, ENTER), (70, UP),
              (76, RIGHT), (82, RIGHT), (88, RIGHT), (94, LEFT), (100, ENTER),
              (106, RIGHT), (112, RIGHT), (118, RIGHT), (124, RIGHT), (130, RIGHT),
              (136, LEFT), (142, ESC)]
case("music-menu", "play",
     "-warp 1 1 -sndtrace {out}/snd.trace -features {out}/extras.cfg " + keys(*MUSIC_MENU),
     tics=160, keyframes=(85, 109, 139), sound=True,
     check=all_of(music_setups(1, 2, 3, 0, 3, 0, 1, 2, 3, 0, 1, 0), music_volume(120),
                  feature("music", 0), feature("autouse", 1), feature("autosave", 1)),
     doc="the music setting: OPL to begin with, each change reaches the sound code and the file; "
         "the music slider starts at 15")
# Options, Pager extras, down to Status bar: the bar, out of the menu; back
# in (the menus remember where one was), the bar at its own size, out; back
# in, the HUD again, out
BAR_MENU = [(40, ESC), (46, DOWN), (52, ENTER), (58, UP), (64, ENTER),
            (70, DOWN), (76, DOWN), (82, DOWN), (88, DOWN), (94, DOWN), (100, RIGHT), (106, ESC),
            (120, ESC), (126, ENTER), (132, ENTER), (138, RIGHT), (144, ESC),
            (160, ESC), (166, ENTER), (172, ENTER), (178, RIGHT), (184, ESC)]
case("statusbar-menu", "play", "-warp 1 1 -features {out}/extras.cfg " + keys(*BAR_MENU),
     tics=200, keyframes=(103, 115, 153, 193),
     check=feature("statusbar", 0),
     doc="the status bar setting changed in the menu while the game runs: the bar, the bar at its "
         "own size, the HUD again")
case("music-kept", "play", "-warp 1 1 -sndtrace {out}/snd.trace -features {out}/extras.cfg",
     tics=40, sound=True, setup=lambda out: (out / "extras.cfg").write_text("music 3\n"),
     check=music_setups(3), doc="... and a setup that was kept is the one the next start plays")
case("music-kept-off", "play", "-warp 1 1 -sndtrace {out}/snd.trace -features {out}/extras.cfg",
     tics=40, sound=True, setup=lambda out: (out / "extras.cfg").write_text("music 0\n"),
     check=music_setups(0), doc="... also when it was none")
case("music-kept-old", "play", "-warp 1 1 -sndtrace {out}/snd.trace -features {out}/extras.cfg",
     tics=40, sound=True, setup=lambda out: (out / "extras.cfg").write_text("music 6\n"),
     check=music_setups(3), doc="... and a number from when there were seven is the last there is now")
case("music-midi", "play", "-warp 1 1 -music 3 -sndtrace {out}/snd.trace", wad="midi",
     tics=70, sound=True, check=music_setups(3),
     doc="a level whose song is a MIDI file: the game hands it to the sound code")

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
case("tour", "stress", "-warp 1 1 " + keys(*TOUR_KEYS) + f" {PLAIN}", wad="tour", tics=3200,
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

def sound(name, scene, options, doc, **kw):
    """
    A scene of tools/sound-scenes, or one of the case's own (its lines).
    With --asan it is played on the sanitizer build as well.
    """
    if "\n" in scene:
        kw["setup"] = lambda out, text=scene: (out / "scene.txt").write_text(text)
        script = "{out}/scene.txt"
    else:
        script = f"{{root}}/tools/sound-scenes/{scene}.txt"
    kw.setdefault("twin", True)
    case(name, "sound", f"-script {script} {options}",
         program="sndlab", end="quit", perf="insn", hash=0, stats=False, doc=doc, **kw)


for scene, what in (("combat", "a fire fight"), ("solo", "single effects"),
                    ("mix", "effects over music"), ("music-e1m1", "the E1M1 music"),
                    ("torture", "the mixer overloaded")):
    sound(f"snd-{scene}", scene, "", f"{what}, default options")
sound("snd-lab15", "combat", "-sndres 3400 -sndboost 12 -gamevol 15 -sndrate 22050 -sndpc 1 -sndpcgain 200",
      "a fire fight with DOOM Lab 15's options")
sound("snd-opl", "music-e1m1", "-mussynth opl", "the E1M1 music on the software OPL2")

# The music setups of the Pager extras (-music 1 to 3): the three that held
# up by ear on the buzzer (the sound labs; perf/OPTIMIZATION_RESEARCH.md).
# Each must sound exactly as the options that make it up, with the music
# stepping back to a quarter under effects; and no music is the effects
# alone.
PULSE = "-mussynth pulse -mustranspose 24 -mushpf 0 -musdrive 100"
OPL = "-mussynth opl -mustranspose 0 -mushpf 1000 -musdrive 600"
MUSIC_SETUPS = (
    ("oplkit", "OPL at twice the rate, its drums from the soft kit", f"{OPL} -musos 2 -opldrums 2"),
    ("pulse", "two square-wave voices", f"{PULSE} -musvoices 2 -musdrums 0"),
    ("soft", "two voices and soft drums", f"{PULSE} -musvoices 2 -musdrums 2"),
)
# What was a setup of its own when there were seven, and is options now.
MUSIC_OPTIONS = {
    "drums": ("three voices and drums", f"{PULSE} -musvoices 3 -musdrums 1"),
    "blip": ("two voices and drums of blips", f"{PULSE} -musvoices 2 -musdrums 3"),
    "kick": ("two voices, kick and snare", f"{PULSE} -musvoices 2 -musdrums 4"),
    "opl": ("OPL, its bass filtered", OPL),
    "fuzz": ("OPL, fuzzy bass", "-mussynth opl -mustranspose 0 -mushpf 0 -musdrive 300"),
}
DRUMS = "-musduck 25 " + MUSIC_OPTIONS["drums"][1]
BLIP = "-musduck 25 " + MUSIC_OPTIONS["blip"][1]
sound("snd-lab-none", "mix", "-musgain 0", "effects, the music turned down to nothing")
sound("snd-music-0", "mix", "-music 0", "no music: the same", same_sound="snd-lab-none")
for n, (name, what, options) in enumerate(MUSIC_SETUPS, 1):
    sound(f"snd-lab-{name}", "mix", f"-musduck 25 {options}", f"effects over music, by its options: {what}")
    sound(f"snd-music-{n}", "mix", f"-music {n}", f"music setup {n}: the same", same_sound=f"snd-lab-{name}")
for name, (what, options) in MUSIC_OPTIONS.items():
    sound(f"snd-lab-{name}", "mix", f"-musduck 25 {options}", f"effects over music, by its options: {what}")
sound("snd-opl-blip", "music-e1m1", "-mussynth opl -opldrums 3",
      "the OPL music, its drums from another kit of the mixer's")
sound("snd-setups", "music-setups", "",
      "the setup changed while a song plays: under effects, paused, between songs")
sound("snd-kits", "music-kits", "",
      "the soft kit under both synths: every kind of drum, then a song as the setup changes")
# No music is no work: whatever the game does with its songs, before a
# setup was ever on and after one was turned off again, nothing is audible
# but the scene's two pistol shots and the music from "on" to "off" (2 s on
# the OPL player, 2 s on the pulse voices), and no synth runs outside those
# 4 s. And for a song alone with -music 0: nothing audible, no synth.
# (Music is on unless turned off since the three setups: these are what
# "off" still has to mean.)
sound("snd-off", "music-off", "-sndlog -audible {out}/audible.txt",
      "music off: nothing runs, before it was on and after it was turned off",
      check=audible((2000, 2512), (4000, 6000), (11000, 11512), (13000, 15000), synth=500))
sound("snd-off-e1m1", "music-e1m1", "-music 0 -sndlog -audible {out}/audible.txt",
      "the E1M1 music with music off: nothing to hear and no synth", check=audible(synth=0))
sound("snd-off-midi", "music-e1m1", "-music 0 -sndlog -audible {out}/audible.txt",
      "... and the same for a song that is a MIDI file", wad="midi", check=audible(synth=0))

# MIDI files on the pulse voices. E1M1's song as a MIDI file that says what
# its MUS score says (the WADs midi*, tests/musmidi.py) has to come out as
# the very samples of the score: with the drums that share the voices
# (-musdrums 1, where every event's place in the order counts) and with a
# kit on its own voice.
sound("snd-midi", "mix", DRUMS, "E1M1 as a MIDI file: the samples of the MUS score",
      wad="midi", same_sound="snd-lab-drums")
sound("snd-midi-kit", "mix", BLIP, "... and with a drum kit", wad="midi", same_sound="snd-lab-blip")
sound("snd-midi-rich", "mix", DRUMS,
      "... with running status, a change of tempo, a wider pitch wheel, expression, and all a player skips",
      wad="midi_rich", same_sound="snd-lab-drums")
sound("snd-midi-tracks", "mix", "-music 2", "... as a track for each channel", wad="midi_tracks",
      same_sound="snd-lab-pulse")
# Tracks are played in their order where events fall on the same tick,
# which is not the order of the score: where voices are taken from each
# other that can be heard, and has to be the one-track file in that order.
sound("snd-midi-merged", "mix", DRUMS, "one track, in the order of the file with a track for each channel",
      wad="midi_merged")
sound("snd-midi-order", "mix", DRUMS, "... which is how the tracks are played", wad="midi_tracks",
      same_sound="snd-midi-merged")
BEND = "0 musvol 120\n0 music D_BEND{} 0\n3400 end\n"
sound("snd-midi-bend-plain", BEND.format("P"), "-music 2",
      "notes up to an octave from where they were written, bent by a part of a semitone", wad="midi_bend")
sound("snd-midi-bend", BEND.format("W"), "-music 2",
      "... are what the pitch wheel makes of one note when a file lets it reach 12 semitones",
      wad="midi_bend", same_sound="snd-midi-bend-plain")
# What a WAD may hold in place of a MIDI file: each of them for 80 ms,
# looping. All have to be got through; with --asan, without a byte read
# that is not the file's.
DAMAGED = ("0 musvol 120\n" + "".join(f"{n * 80} music D_F{n:03} 1\n" for n in range(MIDI_DAMAGED))
           + f"{MIDI_DAMAGED * 80} end\n")
sound("snd-midi-damaged", DAMAGED, DRUMS, f"{MIDI_DAMAGED} damaged MIDI files, one after the other",
      wad="midi_damaged")
sound("snd-midi-damaged-kit", DAMAGED, BLIP, "... with a drum kit", wad="midi_damaged")
sound("snd-midi-damaged-opl", DAMAGED, "-music 1", "... and on the OPL player, which is what a first start plays",
      wad="midi_damaged")
# The MIDI music of SIGIL and SIGIL II, which is what this is for: ten
# seconds of each first level's song, sounding all the while.
for wad, song in (("sigil", "E3M1"), ("sigil2", "E6M1")):
    sound(f"snd-{wad}", f"0 musvol 120\n0 music D_{song} 1\n10000 end\n",
          BLIP + " -sndlog -audible {out}/audible.txt", f"the music of {wad}.wad's first level",
          wad=wad, check=audible((0, 10000), synth=1250))
    sound(f"snd-{wad}-opl", f"0 musvol 120\n0 music D_{song} 1\n10000 end\n",
          "-music 1 -sndlog -audible {out}/audible.txt", "... and on the OPL player, as a first start plays it",
          wad=wad, check=audible((0, 10000), synth=1250))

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


def tables_fit(run):
    s = run.stats
    return [f"{name}: all {s[name]} in use, the rest was not drawn"
            for name in ("drawsegs", "vissprites")
            if name in s and s[name] >= s.get(name + "_limit", s[name] + 1)]


def has_lump(path, name):
    try:
        return any(l[0] == name for l in wadpatch.Wad(ROOT / path).lumps)
    except (OSError, ValueError):
        return False


# SIGIL comes in two files: one that takes the place of Episode 3 (the
# "compat" file, for engines that know four episodes) and the regular one,
# Episode 5, which the engine knows since it took over Crispy Doom's
# handling of SIGIL and SIGIL II. wads/sigil.wad is what install-wads.sh
# installs and may be either; the regular one is also looked for under the
# names it is released with.
SIGIL_EPISODE = 5 if has_lump("wads/sigil.wad", "E5M1") else 3
SIGIL_E5 = next((p for p in ("wads/sigil.wad", "wads/SIGIL_V1_23.wad", "wads/SIGIL_v1_21.wad")
                 if has_lump(p, "E5M1")), "wads/SIGIL_V1_23.wad")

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
     [(SIGIL_EPISODE, m) for m in range(1, 10)]),
    # ... converted to Episode 1, for an engine that does not know Episode 6
    ("sigil2", "doom", SIGIL2, "wads/sigil2.wad", [(1, m) for m in range(1, 10)]),
    # ... and as released
    ("sigil2", "doom", "-merge " + str(ROOT / "wads/sigil2.wad"), "wads/sigil2.wad",
     [(6, m) for m in range(1, 10)]),
) + ((
    # the regular SIGIL, when wads/sigil.wad is the other one
    ("sigil", "doom", "-file " + str(ROOT / SIGIL_E5), SIGIL_E5, [(5, m) for m in range(1, 10)]),
) if SIGIL_E5 != "wads/sigil.wad" else ())
for name, iwad, load, pwad, maps in WAD_SETS:
    for e, m in maps:
        where = f"e{e}m{m}" if e else f"map{m:02d}"
        case(f"wads-{name}-{where}", "wads",
             f"{load} -skill 4 -warp {e or ''} {m} -sweep 8 -nointerp -frametime 25",
             wad=iwad, needs=(pwad,) if pwad else (), setup=make_sigil2 if load == SIGIL2 else None,
             tics=10 ** 6, hash=0, golden=False, slow=True, check=tables_fit, timeout=900,
             doc=f"{name}, {where.upper()}: the camera at every thing")

# What happens between the maps: -leave ends each a second after it starts,
# a key now and then gets past the intermission and the texts.
NEXT_KEYS = keys(*[(t, USE) for t in range(20, 3000, 25)])

case("wads-sigil2-route", "wads",
     f"{SIGIL2} -nomonsters -warp 1 1 -leave 35 -leavesecret 3 " + NEXT_KEYS,
     wad="doom", needs=("wads/sigil2.wad",), setup=make_sigil2, tics=1300, hash=0,
     golden=False, slow=True, check=visited(1, 2, 3, 9, 4, 5, 6, 7, 8),
     doc="SIGIL II: all its maps in order; the secret exit of map 3 leads to map 9, and that to map 4")
case("savedir", "play",
     "-warp 1 1 -savedir {out}/kept-apart " + keys((60, F2), (66, ENTER), (72, ENTER)),
     tics=200, hash=0, golden=False, check=has_save(0, "kept-apart"),
     doc="-savedir: games are saved in the directory given, which is made")
# UMAPINFO on the shareware maps (the WADs that bring a lump of their own
# are further down: they need the files).
case("mapinfo", "play", "-nomonsters -warp 1 1 -leave 35 -leavesecret 1 " + NEXT_KEYS,
     wad="mapinfo", tics=1100, hash=0, golden=False,
     check=all_of(visited(1, 9, 3), finales((1, 0), (3, 1)),
                  about(1, title="First: Hangar Again", music="D_E1M4"),
                  about(9, title="Between", music="D_E1M9"),
                  about(3, title="E1M3: The Last"),
                  pars(m1=77, m9=165, m3=None)),
     doc="UMAPINFO: names and labels, music, a par time, the next map by either exit, "
         "a text after a secret exit and none where it is cleared, the game's end "
         "without a tally; comments and an unknown property are passed over")
case("mapinfo-off", "play", "-nomapinfo -nomonsters -warp 1 1 -leave 35 -leavesecret 1 " + NEXT_KEYS,
     wad="mapinfo", tics=450, hash=0, golden=False,
     check=all_of(visited(1, 9, 4, 5), about(1, title="E1M1: Hangar", music="D_E1M1"),
                  pars(m1=30)),
     doc="-nomapinfo: the lump is not read, the game is as it always was")
case("mapinfo-bad", "play", "-nomonsters -warp 1 1 -leave 35 " + NEXT_KEYS,
     wad="mapinfo_bad", tics=300, hash=0, golden=False,
     check=all_of(visited(1, 2, 3), about(1, title="E1M1: Hangar"), said("UMAPINFO, line 3")),
     doc="UMAPINFO that cannot be read: said, and the game is as it always was")
# DEHACKED on the shareware game.
case("dehacked", "play", "-nomonsters -warp 1 1 -leave 35 -thing 2 " + NEXT_KEYS,
     wad="dehacked", tics=300, hash=0, golden=False,
     check=all_of(visited(1, 2, 3), said("DEHACKED: 1 lump"),
                  about(1, title="E1M1: Den"), about(2, title="E1M2: Reactor"),
                  pars(m1=88, m2=75), hit_points(2, 400), player_has(health=50, bullets=77)),
     doc="DEHACKED: a thing's hit points, the player's start, a text replaced, "
         "a par time and a named text of BEX")
case("dehacked-off", "play", "-nodehlump -nomonsters -warp 1 1 -leave 35 -thing 2 " + NEXT_KEYS,
     wad="dehacked", tics=300, hash=0, golden=False,
     check=all_of(visited(1, 2, 3), about(1, title="E1M1: Hangar"),
                  about(2, title="E1M2: Nuclear Plant"),
                  pars(m1=30), hit_points(2, 20), flags_of(2, 0x400006),
                  player_has(health=100, bullets=50)),
     doc="-nodehlump: the lump is not read, the game is as it always was")
case("dehacked-bex-off", "play", "-nodehlump -nomonsters -warp 1 1 -leave 35 -thing 2 -state 631",
     wad="dehacked_bex", tics=60, hash=0, golden=False,
     check=all_of(acts(631, True), flags_of(2, 0x400006)),
     doc="-nodehlump with the BEX patch: the code pointer is where it was")
case("dehacked-bex", "play", "-nomonsters -warp 1 1 -leave 35 -thing 2 -state 631 " + NEXT_KEYS,
     wad="dehacked_bex", tics=300, hash=0, golden=False,
     check=all_of(visited(1, 2, 3), pars(m1=99, m2=111),
                  hit_points(2, 20), flags_of(2, 0x400006), acts(631, False),
                  said("Field named 'No such field' not found"),
                  said("Invalid mnemonic 'Mushroom'")),
     doc="DEHACKED in the BEX form, without DeHackEd's first line: par times on both "
         "sides of an empty line, flags by name, a code pointer taken away; a field "
         "and a pointer that do not exist are said and passed over")
case("dehacked-mapinfo", "play", "-nomonsters -warp 1 1 -leave 35 -leavesecret 1 -thing 2 " + NEXT_KEYS,
     wad="both_lumps", tics=300, hash=0, golden=False,
     check=all_of(about(1, title="First: Hangar Again"), pars(m1=77), hit_points(2, 400)),
     doc="both lumps: the par time and the name of a map are UMAPINFO's, the rest is the patch's")
case("wads-sigil2-save", "wads",
     f"{SIGIL2} -skill 4 -warp 1 7 " + keys((60, F2), (66, ENTER), (72, ENTER)),
     wad="doom", needs=("wads/sigil2.wad",), setup=make_sigil2, tics=200, hash=0,
     golden=False, slow=True, check=all_of(has_save(0), visited(7)),
     doc="SIGIL II: a save on its largest map, larger than the original game allows")


NERVE = "-file " + str(ROOT / "wads/nerve.wad")       # known to the engine by its file name
# what its maps are given: by the WAD's UMAPINFO and by the engine's own
# rules alike (the title's first letter apart)
NERVE_HAS = all_of(about(3, sky="SKY1", music="D_DOOM"), about(4, sky="SKY3", music="D_SHAWN"),
                   about(9, sky="SKY1", music="D_DDTBLU"), pars(m1=75, m4=105, m9=135, m5=210))
case("wads-nerve-route", "wads", f"{NERVE} -nomonsters -warp 1 -leave 35 -leavesecret 4 " + NEXT_KEYS,
     wad="doom2", needs=("wads/nerve.wad",), tics=1500, hash=0, golden=False, slow=True,
     check=all_of(visited(1, 2, 3, 4, 9, 5, 6, 7, 8), finales((8, 0), (8, 2)), NERVE_HAS),
     doc="No Rest for the Living: all its maps in order, the secret one after map 4; "
         "no text after map 6, the text and the cast after map 8")

# SIGIL II and SIGIL as released: Episodes 6 and 5, which the engine knows
# since it took over Crispy Doom's handling of the two.
SIGIL2_E6 = "-merge " + str(ROOT / "wads/sigil2.wad")
# what the maps of the two are given, by the WAD's UMAPINFO and by the
# engine's own rules alike: the sky is the one of 128 rows in both cases
SIGIL2_HAS = all_of(about(1, sky="SKY6_ZD", music="D_E6M1", title="E6M1: Cursed Darkness"),
                    about(9, sky="SKY6_ZD", music="D_E6M9", title="E6M9: Shattered Homecoming"),
                    pars(m1=480, m3=240, m9=450))
SIGIL_HAS = all_of(about(1, sky="SKY5_ZD", music="D_E5M1", title="E5M1: Baphomet's Demesne"),
                   about(9, sky="SKY5_ZD", music="D_E5M9", title="E5M9: Realm of Iblis"),
                   pars(m1=90, m6=420, m9=660))
case("wads-sigil2-e6-route", "wads",
     f"{SIGIL2_E6} -nomonsters -warp 6 1 -leave 35 -leavesecret 3 " + NEXT_KEYS,
     wad="doom", needs=("wads/sigil2.wad",), tics=2400, hash=0, golden=False, slow=True,
     check=all_of(visited(1, 2, 3, 9, 4, 5, 6, 7, 8, episode=6), finales((8, 0), (8, 1)),
                  SIGIL2_HAS, pars(m8=390)),
     doc="SIGIL II as Episode 6: all its maps in order, the secret one after map 3; "
         "after map 8 its tally, its closing text, then its picture")

SIGIL_AS_E5 = "-file " + str(ROOT / SIGIL_E5)
case("wads-sigil-e5-route", "wads",
     f"{SIGIL_AS_E5} -nomonsters -warp 5 1 -leave 35 -leavesecret 6 " + NEXT_KEYS,
     wad="doom", needs=(SIGIL_E5,), tics=2400, hash=0, golden=False, slow=True,
     check=all_of(visited(1, 2, 3, 4, 5, 6, 9, 7, 8, episode=5), finales((8, 0), (8, 1)),
                  SIGIL_HAS, pars(m8=300)),
     doc="SIGIL as Episode 5: all its maps in order, the secret one after map 6; "
         "after map 8 its tally, its closing text, then its picture")

# The same three by the engine's own rules for them (neither lump read),
# which a release of the WAD without the lumps is played by.
case("wads-nerve-route-plain", "wads",
     f"{NERVE} -nomapinfo -nodehlump -nomonsters -warp 1 -leave 35 -leavesecret 4 " + NEXT_KEYS,
     wad="doom2", needs=("wads/nerve.wad",), tics=1500, hash=0, golden=False, slow=True,
     check=all_of(visited(1, 2, 3, 4, 9, 5, 6, 7, 8), finales((8, 0), (8, 2)), NERVE_HAS,
                  about(1, title="level 1: The Earth Base")),
     doc="No Rest for the Living with its lumps not read: the same order and ending, "
         "the same skies, music and par times")
case("wads-sigil2-e6-route-plain", "wads",
     f"{SIGIL2_E6} -nomapinfo -nodehlump -nomonsters -warp 6 1 -leave 35 -leavesecret 3 " + NEXT_KEYS,
     wad="doom", needs=("wads/sigil2.wad",), tics=2400, hash=0, golden=False, slow=True,
     check=all_of(visited(1, 2, 3, 9, 4, 5, 6, 7, 8, episode=6), finales((8, 0), (8, 1)),
                  SIGIL2_HAS, pars(m8=None)),
     doc="SIGIL II as Episode 6 with its lumps not read: the same order, sky, music "
         "and par times; no tally after map 8")
case("wads-sigil-e5-route-plain", "wads",
     f"{SIGIL_AS_E5} -nomapinfo -nodehlump -nomonsters -warp 5 1 -leave 35 -leavesecret 6 " + NEXT_KEYS,
     wad="doom", needs=(SIGIL_E5,), tics=2400, hash=0, golden=False, slow=True,
     check=all_of(visited(1, 2, 3, 4, 5, 6, 9, 7, 8, episode=5), finales((8, 0), (8, 1)),
                  SIGIL_HAS, pars(m8=None)),
     doc="SIGIL as Episode 5 with its lumps not read: the same order, sky, music "
         "and par times; no tally after map 8")

# The Master Levels, in the order of the 2024 release: DOOM II's maps 1 to
# 21 are replaced, and all that is theirs alone (names, skies, music, the
# secret level behind map 18, what a dead boss does on maps 19 and 20, the
# ending after map 20) is in the WAD's UMAPINFO lump.
MASTER = "-file " + str(ROOT / "wads/masterlevels.wad")
case("wads-master-route", "wads",
     f"{MASTER} -nomonsters -warp 1 -leave 35 -leavesecret 18 " + NEXT_KEYS,
     wad="doom2", needs=("wads/masterlevels.wad",), tics=2300, hash=0, golden=False, slow=True,
     check=all_of(visited(*range(1, 19), 21, 19, 20), finales((20, 0), (20, 2)),
                  about(1, sky="SKYM1", music="D_DM2INT", title="Level 1: Attack"),
                  about(10, sky="SKY3", music="D_VICTOR", title="Level 10: Black Tower"),
                  about(15, sky="SKYM2", music="D_E1M8", title="Level 15: Vesperas"),
                  about(21, sky="SKYM3", music="D_OPENIN", title="Level ?: Bad Dream"),
                  pars(m1=-1, m6=-1, m20=-1)),
     doc="Master Levels: its 21 maps in the WAD's order, the secret one after map 18; "
         "names, skies and music as the WAD has them; no text of DOOM II's after maps "
         "6 and 11, no par times; its own text and the cast after map 20")
case("wads-master-boss19", "wads", f"{MASTER} -warp 19 -massacre 10 -sector 320",
     wad="doom2", needs=("wads/masterlevels.wad",), tics=500, hash=0, golden=False, slow=True,
     check=floor_of(320, below=108),
     doc="Master Levels, map 19: the way on opens when its mancubus has died")
case("wads-master-boss19-plain", "wads",
     f"{MASTER} -nomapinfo -warp 19 -massacre 10 -sector 320",
     wad="doom2", needs=("wads/masterlevels.wad",), tics=500, hash=0, golden=False, slow=True,
     check=floor_of(320, at=108),
     doc="Master Levels, map 19 with the UMAPINFO not read: DOOM II has that only on map 7")
case("wads-master-boss20", "wads", f"{MASTER} -warp 20 -massacre 10 -sector 44",
     wad="doom2", needs=("wads/masterlevels.wad",), tics=500, hash=0, golden=False, slow=True,
     check=floor_of(44, below=128),
     doc="Master Levels, map 20: the way on opens when its mancubi have died")

# SIGIL II's patch gives the spider mastermind 9000 hit points, in every
# episode; the engine keeps DOOM's 3000 outside Episode 6 (as Crispy Doom).
for episode, points, plain in ((6, 9000, False), (3, 3000, False), (6, 9000, True)):
    case(f"wads-sigil2-e{episode}-boss" + ("-plain" if plain else ""), "wads",
         f"{SIGIL2_E6} {'-nomapinfo -nodehlump ' if plain else ''}-warp {episode} 8 -thing 20",
         wad="doom", needs=("wads/sigil2.wad",), tics=100, hash=0, golden=False, slow=True,
         check=all_of(visited(8, episode=episode), hit_points(20, points)),
         doc=f"SIGIL II loaded, Episode {episode}: the spider mastermind has {points} hit points"
             + (" (lumps not read)" if plain else ""))

# The other file of SIGIL, which takes the place of Episode 3, says what it
# can in a DEHACKED patch: level names, par times, and that the death of
# the spider mastermind (state 631 is the last of it) ends nothing.
if SIGIL_EPISODE == 3:
    case("wads-sigil-compat-patch", "wads",
         "-file " + str(ROOT / "wads/sigil.wad") + " -nomonsters -warp 3 1 -leave 35 -state 631 "
         + NEXT_KEYS,
         wad="doom", needs=("wads/sigil.wad",), tics=300, hash=0, golden=False, slow=True,
         check=all_of(visited(1, 2, 3, episode=3),
                      about(1, episode=3, title="E3M1: Baphomet's Demesne"),
                      about(2, episode=3, title="E3M2: Sheol"),
                      pars(m1=90, m2=150), acts(631, False)),
         doc="SIGIL in the place of Episode 3: its level names, par times and boss rule "
             "from its DEHACKED patch")
    case("wads-sigil-compat-patch-off", "wads",
         "-file " + str(ROOT / "wads/sigil.wad") + " -nodehlump -nomonsters -warp 3 1 -leave 35 "
         "-state 631 " + NEXT_KEYS,
         wad="doom", needs=("wads/sigil.wad",), tics=300, hash=0, golden=False, slow=True,
         check=all_of(about(1, episode=3, title="E3M1: Hell Keep"), pars(m1=90, m2=45),
                      acts(631, True)),
         doc="... and with -nodehlump: Episode 3's names, par times and boss rule")

# The episode menu: the fifth entry is SIGIL or, without it, SIGIL II; the
# entry comes from the WAD's UMAPINFO, or from the engine's own rule.
NEW_GAME_5 = keys((40, ESC), (46, ENTER), (52, DOWN), (58, DOWN), (64, DOWN), (70, DOWN),
                  (76, ENTER), (82, ENTER))
for name, load, pwad, episode in (("sigil-e5", SIGIL_AS_E5, SIGIL_E5, 5),
                                  ("sigil2-e6", SIGIL2_E6, "wads/sigil2.wad", 6)):
    for plain in ("", "-plain"):
        case(f"wads-{name}-menu{plain}", "wads",
             f"{load} {'-nomapinfo ' if plain else ''}" + NEW_GAME_5,
             wad="doom", needs=(pwad,), tics=200, hash=0, golden=False, slow=True,
             check=visited(1, episode=episode),
             doc=f"New Game, fifth entry: Episode {episode}"
                 + (" (UMAPINFO not read)" if plain else ""))


# --------------------------------------------------------------------------
# The view drawn straight into the panel's image (-direct)
# --------------------------------------------------------------------------
# With -direct a frame of a level is drawn 16 bits a pixel into the image
# the panel is sent, instead of into the game's 8-bit screen and from there.
# It has to be the same game and, frame for frame, the same picture. So
# these are twins of cases above, with their keys and their checks, and no
# references of their own: every picture the twin shows is folded into its
# checksum, and the checksums have to be the other case's.

import dataclasses


def twin(name, prefix, option, doc, **kw):
    c = next(c for c in CASES if c.name == name)
    kw.setdefault("same_sim", name)
    kw.setdefault("keyframes", ())
    kw.setdefault("golden", False)
    CASES.append(dataclasses.replace(c, name=f"{prefix}-{name}", group="direct",
                                     args=f"{c.args} {option}", doc=doc, **kw))


twin("demo2", "direct", "-direct", "DEMO2 drawn into the panel's image: every frame as without",
     same_pix="demo2")
twin("menus", "direct", "-direct", "... every menu over it, the help screens", same_pix="menus")
twin("views", "direct", "-direct",
     "... screen sizes and low detail, which are drawn the old way, and back", same_pix="views")
twin("automap", "direct", "-direct", "... the automap, drawn the old way, and back", same_pix="automap")
twin("autosave-stale", "direct", "-direct",
     "... a level left for another: every frame of the melt, the old screen from the image",
     same_pix="autosave-stale")
twin("statusbar-menu", "direct", "-direct",
     "... the status bar switched on (the old way) and off again", same_pix="statusbar-menu")
twin("music-menu", "direct", "-direct", "... the Pager extras page over it", same_pix="music-menu")
# A spectre darkens the picture behind it through a light map, by palette
# entry. The image holds colours, and where two entries of the palette are
# one colour on the panel the way back takes the lower: a few pixels of a
# spectre can come out a shade apart. DEMO1 and DEMO3 have spectres, so
# these two have references of their own (checked against the frames
# without -direct when they were made: 132 pixels at most in a frame).
twin("demo1", "direct", "-direct", "DEMO1 drawn into the panel's image: the same game",
     golden=True, keyframes=(420, 2862))
twin("demo3", "direct", "-direct", "DEMO3 drawn into the panel's image: the same game",
     golden=True, keyframes=(180, 350))
# Keys at random for 3000 tics on a level: menus, the map, deaths and
# restarts in any order. The game must not notice how it is drawn.
for n in (2, 5):
    twin(f"monkey-e1m{n}", "direct", "-direct", f"random keys on E1M{n}: the same game as without")
twin("monkey-extras", "direct", "-direct", "... with the Pager extras on")

# -truelight: the light levels worked out in the panel's colours instead of
# taken from COLORMAP, 64 of them, floors lit two units of distance at a
# time, every other pixel rounded the other way. Another picture by design,
# so references of its own; the game must be the same.
twin("demo3", "truelight", "-direct -truelight",
     "DEMO3 with light levels in true colour: the same game", golden=True, keyframes=(180, 350, 1040))
twin("demo2", "truelight", "-direct -truelight",
     "DEMO2 with light levels in true colour (the sky, outdoors)", golden=True, keyframes=(1867,))
twin("autosave-stale", "truelight", "-direct -truelight",
     "... a level left for another: the melt between two pictures that are not the palette's",
     golden=True, keyframes=(85,))
twin("demo3", "truelight32", "-direct -truelight -lightlevels 32 -nolightdither",
     "... with DOOM's 32 levels and no dither", golden=True, keyframes=(350,))
# What a picture of colours allows besides: fireballs, plasma, puffs and
# explosions see-through (-translucent), and the lit parts of wall textures
# bright in a dark room (-brightmaps). Tic 200 of DEMO3 has two fireballs
# in the air, tic 450 a shot hitting a wall.
LOOKS = "-direct -truelight -translucent -brightmaps"
twin("demo3", "looks", LOOKS, "DEMO3 with all of it on: the same game", golden=True,
     keyframes=(200, 350, 450))
twin("demo1", "looks", LOOKS, "DEMO1 with all of it on: the same game", golden=True,
     keyframes=(420, 2862))
twin("monkey-e1m5", "looks", LOOKS, "random keys on E1M5 with all of it on: the same game as without")
# Colour tuning for the panel reaches every colour shown, on either path
twin("demo3", "tuned", "-saturation 130 -panelgamma 120",
     "DEMO3 with more saturation and a lifted middle, the 8-bit path", golden=True, keyframes=(350,))
twin("demo3", "tuned-looks", LOOKS + " -saturation 130 -panelgamma 120",
     "... and drawn in colours", golden=True, keyframes=(350,))

case("perf-direct", "perf", "-timedemo demo3 -direct", end="demo", hash=0, stats=False,
     perf="insn", doc="... drawn into the panel's image")
case("perf-direct-cache", "perf", "-timedemo demo3 -direct", end="demo", hash=0, stats=False,
     perf="cache", doc="... with cache misses modelled")
case("perf-looks", "perf", "-timedemo demo3 " + LOOKS, end="demo", hash=0, stats=False,
     perf="insn", doc="... with true-colour light, translucency and brightmaps")

