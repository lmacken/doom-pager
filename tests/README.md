# Regression tests

`tests/run` builds the engine for the Pager, runs it under emulation through
some four hundred situations and compares what happened with what happened when
the references were made: the state of the game tic by tic, the picture,
what a frame costs. Nothing touches a Pager.

    tests/setup.sh        once: builds the podman image the tests run in
    tests/run             build, run every quick case, compare, report

A whole run takes about two minutes to build (three binaries) and half a
minute to run; when the engine's sources have changed, a few minutes more
for a new profile (below). Exit status 0 means nothing failed.

    tests/run demo render       only these groups
    tests/run door monkey-e1m3  case names, parts of names, or patterns (fov-*)
    tests/run --no-build walk   the binaries as they are
    tests/run --full            also the slow cases
    tests/run 'wads-*'          every map of every WAD set that install-wads.sh installs
    tests/run --asan            every case a second time under the address sanitizer
    tests/run --list            what there is
    tests/run --bless [...]     accept what the chosen cases produce now
    tests/run --history         how the metrics moved over the last whole runs
    tests/run --binary hl=PATH  test a binary built elsewhere
    tests/run -v                every metric, not only the ones that moved
    PGO=0 tests/run             builds without the profile (below)

## What is run

The engine source is `build/doomgeneric/doomgeneric`, as it is in the working
tree. Three builds are made side by side in `build/test/` (nothing else is
touched):

| build | make options | what for |
|---|---|---|
| `hl` | `HEADLESS=1` | the default 480x222 build with the test backend in place of the panel |
| `lo` | `HEADLESS=1 HIRES=0` | the 320x200 build, likewise |
| `dev` | none | the build for the Pager: it has to compile and link, and its size is tracked |

`hl` and `dev` are built the way `./build.sh build` builds the engine:
profile-guided, with the profile of `tools/pgo-profile.sh` (the engine
with counters in it plays the shareware demos under qemu; the script has
the particulars). So the code under test is the code that ships: `dev` is
the shipped binary byte for byte, and `hl` differs from it in the backend
and in the padding behind lumps. A profile is made when the engine's
sources have changed since the last one and kept in `build/pgo/`. The
build fails if the profile does not fit the sources (one function is known
not to, and why: see the script). `PGO=0` in the environment builds both
without a profile, for when the minutes matter more; the references are
the same either way, since a profile changes how fast the code is and not
what it does. `lo` is another configuration and is built plain.

The test backend (`doomgeneric_headless.c`) replaces the panel, the buttons
and the clock. Time advances by a fixed amount per frame, keys are pressed
at given game tics, and so a run is the same every time, to the instruction.
The binaries are MIPS, built with the SDK compiler, and run in
`qemu-mipsel -cpu 24KEc` inside the `pager-test` image.

## What is checked

For every case:

1. **How it ended.** A run has to end the way the case says: at its last
   tic, at the end of the demo, or by quitting. A crash, an `I_Error`, a
   hang (killed after five minutes) fail it, with the game's last words.
2. **A check of what happened**, where the case has one: the player is
   north of the door, a save file exists, the motor ran, every map shows
   the same free memory on each visit.
3. **The game's state**: a checksum of the play simulation (every thing,
   player, sector, line special, the random number index), printed every
   35 tics and compared with the reference. A difference means the game no
   longer plays as it did: a demo would go out of step.
4. **The picture**: a checksum over every frame as the panel would get it,
   chained, printed with the above; and for chosen tics the frame itself,
   kept as a PNG in `golden/frames/`.
5. **The renderer's tables**: the most visplanes, drawsegs, sprites and
   openings in use, the fewest free bytes in the zone. Changes are remarked
   on, a table nearly full is remarked on.

And for the run as a whole: compiler warnings in the files written for the
Pager, the size of the device binary, and the metrics below.

The cases, by group (`tests/run --list` names them all):

| group | cases | what |
|---|---|---|
| `demo` | 9 | the three demos of the IWAD, at both resolutions; the Pager extras must not change them |
| `render` | 21 | each display option, the status bar as a Pager extra kept in the file, the title and wipe, screen sizes, automap, every menu, interpolation |
| `play` | 30 | scripted play: the status bar changed in the menu while the game runs; walking, auto use, autosave and death, secrets, save and load, `-savedir`, cheats, effects, the music setting, a level whose song is a MIDI file; a UMAPINFO lump on the shareware maps (read, left unread with `-nomapinfo`, and one that cannot be read); a DEHACKED lump on the shareware game, in DeHackEd's form and in Boom's (read, left unread with `-nodehlump`, and together with UMAPINFO) |
| `stress` | 17 | every map and intermission, every map loaded three times, random input on each map at the hard skills, odd frame pacing, the title loop |
| `sound` | 41 | the sound module rendered to files through `sndlab`: effects, music, each music setup of the Pager extras against the options it stands for, the setup and the drum kit changed while a song plays, and that with music off nothing is audible and no synth runs. MIDI files on the pulse voices: E1M1's song turned into one in four ways (`musmidi.py`), each of which has to come out as the very samples of its MUS score; a pitch wheel that reaches further than a MUS score's; 150 damaged files, which all have to be got through; and the music of SIGIL and SIGIL II when `wads/` has them |
| `perf` | 11 | instruction counts, see below |
| `direct` | 21 | the view drawn straight into the panel's image (`-direct`): twins of cases above that must play the same game and show the same picture frame for frame (a demo, the menus, screen sizes, the automap, a level change with its melt, the status bar setting, random keys); the two demos with spectres and light levels in true colour (`-truelight`) with references of their own |
| `payload` | 25 | the DOOM payload's script, run here against stand-ins for the Pager's commands and services that record every call: the shareware WAD in `wads/`, where it comes, beside the engine, where earlier releases had it, and in both places; an add-on whose game is not there, known or not, which says what it needs (the shareware game takes none); a WAD that is there twice; the list of games for what is in `wads/` (known WADs by name; others by the name they give themselves, a well-known file's name or their file's name, on the game they name or their directory has maps for; one without maps, two of one name, one whose game is missing), the list given in its order with its first entry as the one it comes up on, the game played last where there is no list, backing out, deathmatch from the list; the Pager's program stopped for the game as the payload is set, and the screen borrowed instead (`TAKEOVER=ui`) on firmware with the takeover, with it refused, and without it; a game that fails, a payload that is stopped |
| `ext` | 15 | demos and random input on doom.wad, doom2.wad, tnt.wad, plutonia.wad when `wads/` has them; skipped otherwise |
| `wads` | 219 | what `install-wads.sh` installs, loaded the way its payloads load it: the camera at every thing of every map (`-sweep`) of DOOM, DOOM II, TNT, Plutonia, No Rest for the Living, the Master Levels, SIGIL and SIGIL II (both as Episodes 5 and 6 and as the files that take the place of Episodes 3 and 1), where each level has to load, every view has to draw and no wall or sprite may be left out for want of room in its table; what happens between the maps of No Rest for the Living, the Master Levels, SIGIL and SIGIL II (`-leave`): all of them in order with the secret one, their names, skies, music and par times, then the text and the cast or picture, for the three that the engine has rules of its own for both by their UMAPINFO lump and without it (`-plain`); what the death of the mancubi sets off on the Master Levels' maps 19 and 20; SIGIL and SIGIL II in the episode menu; the hit points of SIGIL II's last boss, in its episode and outside; the compat file of SIGIL with its DEHACKED patch and without; a save on SIGIL II's largest map. All slow (50 s together): `--full` or `'wads-*'`. Skipped where `wads/` lacks the file (the regular SIGIL may be `wads/sigil.wad` or `wads/SIGIL_V1_23.wad`) |

## When a case fails

    FAIL    demo3                      3.0s  DEMO3, the build as shipped
            ! the picture differs: first between the start and tic 35
            ! frame 00350: 9831 of 106560 pixels differ (see build/test/out/demo3/00350-diff.png)
            ! frame 01040: 5419 of 106560 pixels differ (see build/test/out/demo3/01040-diff.png)
            output in build/test/out/demo3/

(That is a build with the lighting of walls one step off.)

The run's folder has `command.txt` (the exact command, to run again),
`out.txt` and `err.txt`, and for each frame that differs `KEY-actual.png`,
`KEY-expected.png` and `KEY-diff.png` (differences in magenta).

What the lines mean:

- *the game's state differs*: play itself changed. Unless that was the
  intention (it almost never is: the demos stop working), it is a bug.
- *only the picture differs*: rendering changed. Look at the diff pictures.
- *ended some other way*: the last words of the game are on the line.
- `NEW`: a case without a reference. Look at what it produced, then bless.
- `FAIL    perf-demo1.insn_frame: ...`: a frame costs over 2 % more.

If the change is what you meant, look at the pictures first, then

    tests/run --bless render        # or the cases by name

which rewrites the references of the chosen cases (and the metric baseline).
Commit the changed references together with the change that caused them:
`git log tests/golden` then tells when the game or its picture last changed,
and why.

## Metrics

Emulated wall-clock time says little, so the suite counts instead. A QEMU
plugin (`emu/insncount.c`) counts the instructions the game executes
between markers the backend sets at the start and the end of each frame.
From one run to the next the mean per frame repeats to within a few
instructions in two million.

| metric | meaning |
|---|---|
| `insn_frame` | mean instructions for one frame: game tic, rendering, conversion to the panel's format |
| `insn_frame_p95`, `_max` | the 95th percentile and the costliest frame |
| `insn_blit` | of which the conversion to the panel's format |
| `insn_tic` | (`perf-logic`) the game alone, nothing drawn |
| `insn_start` | from launch to the first frame |
| `dmiss_frame`, `imiss_frame` | (`perf-cache`) first-level cache misses per frame in a model of the CPU's caches |
| `model_ms` | the above turned into milliseconds, see below |
| `insn_per_second` | (sound) instructions per second of audio rendered |
| `size.dev.*` | the device binary: file size, bytes loaded, bytes zeroed |

The baseline is `golden/metrics.json`. A run fails when `insn_frame`,
`insn_tic` or `insn_per_second` is more than 2 % above it (`--tolerance`);
smaller movements are listed, not failed. Each whole run is appended to
`build/test/history.jsonl`, which `--history` prints.

What these numbers are not. An instruction count does not know that a
multiply costs more than an add, a mispredicted branch more than a
predicted one, or what the kernel does in the panel driver. It says whether
the game does more or less work than before; it does not say what the frame
rate on the Pager will be. `model_ms` (instructions x 1.25 cycles + misses
x 60 cycles, at 580 MHz, caches of 32 KB data and 64 KB instructions, 4-way,
32-byte lines) is a guess to give the counts a scale; none of its constants
has been measured on the device. A change that the counts say is a gain
still wants a run on the Pager (`doom-benchmark`), with someone there.

## The sanitizer build

`tests/run --asan` adds a fourth build: the same source compiled for the
machine the tests run on, with the address sanitizer, and with a zone
allocator that takes every block from `malloc` (`z_native.c`), so that the
sanitizer sees each allocation on its own:

    make -f Makefile.mipsel HOST=1 HEADLESS=1 SANITIZE=address

Every case of the `hl` build is run on it a second time (`asan-NAME`). Such
a twin fails when the sanitizer reports anything, or when the game or the
picture differs from the Pager build's run of the same case: another
processor, word size, compiler and allocator have to give the same game
and the same frames.

Two reports are expected and listed in `KNOWN_FINDINGS` in `harness.py`
with the reason; they show as remarks. Both are the original game keeping
a pointer to a monster that has since been removed.

The sound cases have twins as well, on a `sndlab` built the same way, with
the sanitizer for undefined behaviour besides
(`tools/build-sndlab.sh asan`). The file such a twin writes has to be the
very one the Pager build's run wrote, and leaks count: the sound code
gives back what it takes. This is where a WAD's music is read as what it
is, bytes from anywhere: the damaged MIDI files of `snd-midi-damaged` must
not make the reader look at a byte that is not theirs, on the pulse voices
or on the OPL player, which is what a first start plays. The OPL chip is
Chocolate Doom's `dbopl.c`; the seven things the sanitizer for undefined
behaviour found in it (sums that overflowed, shifts into the sign bit,
offsets taken through a null pointer, all while its tables are made) are
written out now as what they always came to, so its cases have twins too.

The test builds differ from the device build in one respect that matters
here: `HEADLESS=1` puts 128 zeroed bytes behind every lump and composite
texture (`LUMP_SLACK`, see `w_wad.h`). The column drawers read up to 127
bytes past the end of a column, as the original game does; with the slack,
what they read there does not depend on the allocator. On the Pager it is
whatever the zone holds there: in DEMO3 that is 25 pixels over 9 of 2134
frames, mostly a short run along the top of a small sprite. The test
pictures show those pixels black.

## Has the suite been tested?

Once, on 2026-12-06, with six deliberately broken builds:

| the fault | what the suite said |
|---|---|
| forward thrust 2048 -> 2049 | every demo and every walking case: *the game's state differs: first between the start and tic 35* |
| wall lighting one step off | 23 of 28 demo and render cases: *the picture differs*, with diff pictures; the game's state unchanged |
| 20000 turns of an empty loop per frame | no case fails; `insn_frame` +4.2 %, over the 2 % gate |
| a null write when a shotgun guy dies | *crashed ... qemu: uncaught target signal 11* in every case where one dies |
| 10000 bytes kept at each level load | `levels`: *E1M1: 7531960 bytes free on the second visit, 7441744 on the third*, for every map |
| one read past the end of the sectors | nothing on the MIPS builds; every `--asan` twin: *heap-buffer-overflow in P_GroupLines, p_setup.c:561* |

To run the suite against a binary built elsewhere (an experiment, a build
with other compiler options): `tests/run --no-build --binary hl=PATH`. It
has to be a `HEADLESS=1` build and lie under the repository.

## Adding a case

Work it out with `tests/shoot`, which runs the test build once with your
options and turns the frames it dumps into PNGs:

    tests/shoot door -t 200 -- -warp 1 3 -autouse 1 -keys 40:173:120 -dump 60,120,200

Then add it to `cases.py`:

    case("door-autouse", "play", f"{DOOR_WALK} -autouse 1 {PLAIN}", tics=200,
         check=north_of(200, -3200), doc="with auto use it does")

| field | |
|---|---|
| `args` | the game's options; the case's own come first and win |
| `end` | `"frames"` (stop at `tics`), `"demo"` (a `-timedemo` runs out) or `"quit"` |
| `keyframes` | game tics whose frame is kept as a reference picture |
| `shots` | the same by frame number, for wipes and for frames between tics |
| `check` | a function of the run that returns complaints |
| `same_sim`, `same_pix` | the game, the picture, must match another case's |
| `same_sound` | (`sndlab`) the file must be the very one another case wrote |
| `twin` | (`sndlab`) with `--asan`, also on the sanitizer build; `sound()` sets it unless told otherwise |
| `sound` | `True`: the game's sound code runs. The case gives it `-sndtrace {out}/snd.trace`, which needs no device and lists what the game asked for |
| `wad` | `doom1`, a patched copy from `WAD_RECIPES`, or another WAD in `wads/` (`EXTRA_WADS`) |
| `program` | `doom` (default), `sndlab`, or `script`: `args` is a bash command line run on this machine, with nothing in its `PATH` but the system's tools and what `setup` put in the run's `bin` folder; `check` reads the files it leaves |
| `build` | `hl` or `lo` |
| `perf` | `"insn"` or `"cache"` to count |
| `slow` | only with `--full` or by name |
| `needs` | files besides the IWAD (a PWAD in `wads/`); the case is skipped without them |
| `setup` | a function called with the run's folder before the run (the SIGIL II cases convert the WAD there) |

Run it (`NEW`), look at its pictures in `build/test/out/NAME/`, bless it.

The backend's options, all usable in `args` (the full list is at the top of
`doomgeneric_headless.c`):

| option | |
|---|---|
| `-keys T:K[:D],...` | press doom key K at tic T, hold it D tics (`keys()` in `cases.py` writes these) |
| `-monkey SEED` | random input, the same for the same seed |
| `-frames N` | stop at game tic N |
| `-frametime MS` | virtual time per frame: 28 is about one frame per tic, 9 gives three |
| `-dump T,...` / `-dumpframes N,...` | write frames, by tic or by frame number |
| `-trace` | print the player's position every frame (`run.at(tic)` in a check) |
| `-leave N`, `-leavesecret M` | end every level N tics after it starts, map M by its secret exit: for what happens between maps (`visited()` and `finales()` read the `level` and `finale` lines; `about()` and `pars()` the `about` line of each level, with its sky, music and the title on the automap, and the `tally` line of each intermission, with the par time shown and the map that follows) |
| `-massacre N` | every monster dies N tics into a level: for what the death of the last one sets off |
| `-sector N` | print the floor and ceiling of sector N when the run ends (`floor_of()`) |
| `-thing N` | print the hit points and flags that thing N is given, numbered from 1 as DEHACKED numbers them, and the player's health and bullets (`hit_points()`, `flags_of()`, `player_has()`) |
| `-state N` | print whether state N has an action (`acts()`) |
| `-hash [N]`, `-stats`, `-marks` | what the harness reads; it adds them itself |

Keys held when a level loads are forgotten by the game: a script presses
them again. `-file` is refused with the shareware IWAD, so a test map is a
patched copy of the IWAD (`wadpatch.py`, `WAD_RECIPES`); a lump can be
added to the copy as well (`add_lump()`: the `mapinfo` cases give the
shareware maps a UMAPINFO lump of their own, the `dehacked` cases a
DEHACKED patch). The engine's `-nomapinfo` and `-nodehlump` leave those
lumps of all WADs unread: the `-plain` cases play a WAD by the rules the
engine has for it without them.

## On GitHub Actions

`.github/workflows/tests.yml` runs `./build.sh test --asan` on an
x86-64 Ubuntu runner for every push to a branch other than `main` and
every pull request, and by hand (`gh workflow run tests -f args="--full"`, though `--full` there
has no WADs beyond the shareware one). The engine is the commit that
`engine.rev` names, checked out from GitHub: push the engine's branch
before the commit that moves the pin. The SDK and the podman images are
kept between runs. A failed run leaves the folders of the failed cases
(with their diff pictures) and the build logs as the artifact
`test-output`: `gh run download RUN -n test-output`.

`main` on GitHub has a ruleset ("main needs the tests") that requires the
check `tests`, from GitHub Actions, on the commit pushed: a push of a
commit that has not passed is refused. `tools/push-main.sh` pushes HEAD
to `ci-staging`, follows the run, and pushes the same commit to `main`
once it passes; a pull request whose run passed can be merged. The rule
binds the repository's admins too; to set it aside, disable the ruleset
under Settings > Rules.

The engine is built there with the profile, as at home: the profile's
counts come from emulated runs, which repeat exactly, so the runner's
binaries are the ones built at home. The last step of the workflow
compares the device binary it built with the packaged one
(`payloads/user/games/doom/doomgeneric`) and warns when they differ, which
means the payload was not rebuilt (`./build.sh build`) for the engine
commit that `engine.rev` names, or was built with `PGO=0`. The profile is
kept between runs, keyed on the engine commit.

The emulated MIPS runs do not depend on the host, so the references and
the instruction counts made at home hold on the runner. The `--asan` build
is the host's own (x86-64 there), and its twins are compared with the
MIPS runs, not with stored references.

## What is not tested

- The panel driver, the buttons, the vibration motor and the LEDs
  themselves: the device backend (`doomgeneric_linuxvt.c`) is compiled and
  linked, never run. Effects are checked up to the files they write to.
- Sound in the game. The sound module is tested on its own, through
  `sndlab`; in a test run of the game it is off, but for the three cases
  that read what the game asks of it (the music setting, a level with a
  MIDI song, `-sndtrace`).
- Network play and deathmatch.
- Time. Frame rate, frame pacing and sound latency on the real CPU.
- The payloads on a Pager, and installation. The payload scripts are run
  against stand-ins (the `payload` group): what the Pager's own program
  does when asked is not in that.
- Anything beyond the shareware episode unless the other IWADs are in
  `wads/`.

## Files

| | |
|---|---|
| `run` | the runner |
| `cases.py` | the cases, the test maps, the checks |
| `harness.py` | building, running, reading results, judging |
| `shoot` | one run with your own options, frames as PNGs |
| `wadpatch.py` | reads and patches maps in a WAD |
| `musmidi.py` | makes MIDI files: from a MUS score, and damaged ones |
| `png.py` | PNG reading and writing for the reference frames |
| `emu/` | the container and the QEMU plugin |
| `golden/` | the references: one JSON per case, `metrics.json`, `frames/` |
| `setup.sh` | builds the `pager-test` image |

The references were made with the shareware IWAD version 1.9
(`doom1.wad`, sha256 `1d7d43be...c771`); the runner refuses another file.
Everything a run writes goes to `build/test/`.
