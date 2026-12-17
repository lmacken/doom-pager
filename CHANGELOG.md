# Changelog

What has changed in DOOM for the WiFi Pineapple Pager, newest first. A release is a tag of this repository. The engine is built from the [doomgeneric-pager](https://github.com/lmacken/doomgeneric-pager) fork, and its changes are listed here together with those of the payloads and the tools.

## v7.0 (2026-12-14)

The game at the panel's own resolution, with sound, a HUD, a page of extras for the Pager's buttons, and add-on WADs played as their authors meant them.

### Display

- **Native resolution.** The game is drawn at the panel's 480×222. Until now it was drawn at 320×200 and stretched over the panel, which made its columns alternately one and two pixels wide. The menus, the title and the screens between levels keep their shape between black bars. `HIRES=0` on the make line builds the 320×200 engine.
- **A field of view of 117°** at native resolution, the angle at which proportions are DOOM's own on the panel's square pixels. `-fov <60..125>` changes it. Earlier releases ran at 90°: the Makefile's `-DFIELDOFVIEW` never took effect.
- **About 25 frames a second on the panel, each one whole**, with Pager firmware 2.1.0. A thread sends each frame to the panel as soon as it is drawn. Before, the display driver sent one on a timer of its own, every 57 ms or so: about 15 a second, with tearing. Older firmware is recognised at the start and keeps the old path; `-present sync|async` decides by hand.
- **Motion between game tics.** The game advances 35 times a second and the panel shows about 25 frames, so a frame used to show one or two whole steps of motion, unevenly. Each frame is now drawn at the point between two steps that matches its time: the view, monsters and items, the weapon, doors and lifts, scrolling walls. Ported from Crispy Doom. `-nointerp` turns it off.
- **A HUD in place of the status bar.** The view takes the full height of the panel, 222 rows instead of 187, with health and armour over it at the bottom left and ammo and keys at the bottom right. `-sbar stretch` brings the bar back, and `-sbar 1x` shows it at one art pixel per panel pixel.
- **A sky that keeps its shape.** In a wide view DOOM pulls the sky out sideways towards the edges, 3.7 times at 117°, so that a cloud grows as it leaves the middle of the screen. The sky now has one scale all the way across. `-sky vanilla` is the old sky, `-sky cyl` a third way of drawing it.
- The automap is drawn at the panel's resolution.
- **The view is drawn straight into the panel's image.** DOOM draws 256 palette colours into a buffer, and a second pass turned every pixel into the panel's 16-bit colour and a quarter turn round. A level's view is now drawn in the panel's colours and orientation to begin with (`-direct`, which the payload passes). The same picture, pixel for pixel but for a few pixels of a spectre; 16 % less work a frame on the Pager (7.96 ms against 9.51 ms), 131 frames a second uncapped where it was 96. PrBoom's family and Doom Legacy draw 16 bits with the same kind of table, from palette entry to finished pixel; drawing the picture already turned for the panel is this port's own.
- **Light in real colours.** With the picture made of colours, the light levels are worked out in them (`-truelight`): 64 where DOOM has 32, each the colour itself at that level and not the nearest of the palette's 256, dithered against the panel's 32 levels of red and blue. The stripes along walls and the lines across floors are gone, and colours keep their hue as they darken. The fine steps across a floor are what Crispy Doom's smooth lighting does; the levels in the panel's colours and the dither are written for this panel.
- **See-through fireballs and bright lamps.** Fireballs, plasma, puffs, teleport fog and explosions are drawn see-through, the glowing ones added to what is behind them (`-translucent`; the things and the rule are Crispy Doom's). The lit parts of 86 wall textures stay bright in a dark room (`-brightmaps`; the tables are Crispy Doom's).
- `-saturation` and `-panelgamma` tune every colour shown, for a panel that wants it.

### Sound

The game has sound, through the Pager's piezo buzzer. It needs firmware 2.1.0; where the device is missing the game is silent, as before.

- **Effects.** DOOM's own samples, up to 8 at once, as in DOOM. Next to nothing comes out of the buzzer below 1 kHz, so the samples are driven into a clipper, which turns their thumps into harmonics the buzzer does reproduce. The WAD's PC speaker versions of the effects can be played instead or on top (`-sndpc 1|2`).
- **Music.** The buzzer has no bass, and most of a song is bass, so none of this sounds like DOOM on a sound card. A dozen ways of playing the score were compared by ear on the Pager, round against round, and three are left, on the Music setting of the Pager extras page; the song that is playing starts again in the one that is picked. OPL, which a first start plays, is the Sound Blaster rendition: Chocolate Doom's player on an emulated OPL2 chip (DOSBox's DBOPL) that runs at twice the output rate, with the bass filtered out before it can distort and the drums played by the mixer (noise that fades) in place of the chip's own. Pulse is the score on two square-wave voices, two octaves up, where the buzzer is loud; Pulse+Drums adds the same drums on a voice of their own. `-music <0..3>` sets what a first start begins with. The pulse voices play MIDI files as well as DOOM's MUS scores, so SIGIL and SIGIL II have their music in every setup. The music slider starts at 15 of 15, the effects slider at 8. While music is off nothing of it runs, also after it was on: no synth is set up or played, and the stream closes between effects.
- `-gamevol N` sets both volume sliders at the start. `-nosound`, `-nosfx` and `-nomusic` are DOOM's usual switches. `NO_PAGER_SOUND=1` on the make line builds without sound.

### Pager extras

A new page of the Options menu, "Pager extras", for playing with a D-pad and two buttons. Each setting is also an option on the command line. What the menu changes is kept from one start to the next in `extras.cfg` of the DOOM payload (`-features FILE`), for every game it starts.

| Setting | What it does | Starts as |
|---|---|---|
| Always run (`-alwaysrun`) | Run without a run key | off |
| Auto use (`-autouse`) | Opens the door, or presses the switch, that the player walks up to. Never an exit, never a door without its key | on |
| Autosave (`-autosave`) | Saves each level as it starts, in a slot of its own that the Save menu does not have. Dying goes back to the last save of that level instead of to its start with a pistol. The last row of the Load menu goes on from it after quitting | on |
| Secret message (`-secrets`) | "A SECRET IS REVEALED!" when one is found. DOOM itself says nothing | on |
| Crosshair (`-crosshair`) | Off, on, or "target": red while a shot would hit | off |
| Status bar (`-statusbar`) | The HUD, DOOM's status bar across the width, or the bar at its own size | HUD |
| Vibration (`-vibrate`) | The motor runs when the player is hurt, longer for more damage. "All" adds the player's own shots and pickups | all |
| D-pad lights (`-leds`) | Dark while playing, a red flash when hurt | on |
| Music (`-music`) | None, OPL, Pulse or Pulse+Drums: see Sound | OPL |

### WADs

- **WADs describe themselves.** The engine reads the two kinds of lump in which a WAD says what is different about its maps and its game:
  - [UMAPINFO](https://doomwiki.org/wiki/UMAPINFO): which map follows which, level names, skies, music, par times, the texts between maps, how the game ends, the entries of the episode menu, and what the death of a boss sets off. `-nomapinfo` leaves it unread.
  - [DEHACKED](https://doomwiki.org/wiki/DeHackEd) patches, in DeHackEd's own form and in Boom's (BEX): monsters, weapons, ammo, animation frames, sounds, cheats, texts, par times. `-nodehlump` leaves the lumps unread, `-deh FILE` reads a patch from a file. The reader is Chocolate Doom's, with parts of Crispy Doom's.
- **SIGIL and SIGIL II are Episodes 5 and 6**, played from the files as released, with entries of their own in the episode menu and their level names, par times, skies, music and endings. They used to need copies that take the place of another episode.
- **No Rest for the Living is a game of its own**: its level names, par times, music and skies, the secret exit of map 4 to map 9 and back to map 5, and its ending after map 8. Before, the secret exit led nowhere and DOOM II went on after the last map.
- **The Master Levels are a game of their own** (the 21 maps in one file, as in the 2024 release): their order, the secret level behind map 18, their names, skies, music and ending. Before, they had DOOM II's names, skies and story texts.
- **`-merge FILE`** loads a WAD that adds floor textures, sprites or wall patches of its own, which `-file` leaves unfound. SIGIL II needs it.
- **Room for large maps.** The renderer's tables are larger: visplanes 512 → 1024, drawsegs 512 → 4096, sprites in view 256 → 512. With the old sizes SIGIL, SIGIL II and No Rest for the Living lost walls at some views, and SIGIL's map 6 could stop the game. The sizes were measured with the camera at every thing of every map of the eight WAD sets.
- **Saved games of any size.** The original limit of 180 KB ended the game on saving in SIGIL's map 7 and SIGIL II's maps 6 and 7, which need up to 218 KB.
- `-savedir DIR` keeps saved games in a directory of one's own.

### Payloads

- **One payload.** DOOM, the full games, the add-ons and deathmatch were a payload each. Now there is one: it looks into its `wads/` folder, shows a list of what it finds in alphabetical order (`LIST_PICKER`, firmware 1.0.8 and later), and starts the one that is picked. Firmware before 1.0.8 has no list: there the payload starts the game its `last-game` file names, the shareware game unless another name from the list is written into it. The games everybody knows are listed by name. Any other WAD is in the list as well, an IWAD as a game of its own and a PWAD on top of the game its maps are for (an add-on for DOOM needs `doom.wad`: the shareware game takes none, and one whose game is missing says so when it is picked): under the name it gives itself (`GAMECONF`), else the name a well-known WAD of that file name goes by (nearly a hundred: Sunlust, Alien Vendetta, Freedoom and so on), else its file's name, and marked "(no maps)" if it is a pack of textures or sounds and not a game. Deathmatch is an entry of the same list. Each game keeps its saves in a folder of its own, the shareware game beside the engine as before. The shareware WAD comes in the `wads/` folder (it was beside the engine), and installing any other WAD is copying it there: `scp sunlust.wad root@172.16.52.1:/root/payloads/user/games/doom/wads/`. Which game an unknown WAD's maps are for is read from the WAD's directory of lumps, not by reading the file through, so the list is there in under half a second with ten WADs on the Pager.
- **The screen can be borrowed, and is not yet.** Firmware 1.1.2 and later can lend a payload the screen and the buttons (`UI_TAKEOVER`, `UI_RELEASE`) with the Pager's own program still running, so that nothing has to start again after the game. The payload knows how (`TAKEOVER=ui`), with the old way as the fallback, and puts the backlight back should it change. But it stops the Pager's program for the game, as every release has: tried on firmware 2.1.0, the program dimmed the lent screen after 15 seconds without a button and switched it off after a minute, and the game has the buttons.
- **Whatever happens, the Pager comes back.** Also when the payload is stopped while the game runs, the screen and the services are given back, the motor is off and the D-pad lights are as they were.

### install-wads.sh

- **It copies WADs, and that is all.** Every WAD in `wads/` goes into the DOOM payload's `wads/` folder on the Pager, the ones nobody has heard of included: only what is not there yet, each copy checked. It makes no payloads any more. Nobody needs it to install a WAD, since a file copied into that folder by hand counts just as well: it is there for a whole folder of them.
- **An older install is folded in.** The WADs and saved games of the payloads earlier releases made for each WAD, and of the deathmatch payload, are moved into the DOOM payload, and those payloads are removed, v6.0's included. The shareware WAD moves from beside the engine into `wads/`.
- `list` says what becomes of each file in `wads/`, and `identify` what a WAD is.

### build.sh

- **One script builds, tests and deploys**: `./build.sh build`, `test`, `deploy`, `all` (deploys only if every test passed), `status`, `rollback`, `update` and `clean`. Plain `./build.sh` builds and deploys, as before, and now skips the deploy when no Pager is connected.
- **The engine's source is built as it is.** `./build.sh` used to reset `build/doomgeneric` to the published branch and delete its untracked files on every run, and `--clean` removed it together with the SDK. Nothing resets it now; `update` moves it forward when it can, and `clean` removes only what the build made.
- **Builds where there is no `make`**, in a rootless podman image. `tools/setup.sh` makes the images for building and for testing.
- **Deploys check what they do.** Only files that differ are copied, each copy is compared with the original, and nothing is copied while DOOM runs on the Pager. The engine that is replaced is kept there as `doomgeneric.prev`, and `rollback` puts it back. The WADs follow the payload.
- **The payload scripts under `payloads/` are the ones to edit.** The templates at the top of the repository had fallen behind them (a build put v5.0's opening screen back) and are gone.
- `--dev`, `--local`, `--no-release` and `--sync-payloads` are gone; `--no-deploy` and `--deploy-only` still work.
- The payload switches the vibration motor off when the game has ended.

### Fixed

- **Items come back in deathmatch.** The Pager that started a game told the server "deathmatch" whatever the payload asked for, so `-altdeath` did nothing: what was picked up stayed gone, and weapons stayed on the floor. Now a weapon or an item returns 30 seconds after it was taken.
- `-playdemo` ended in "W_GetNumForName: ... not found" when the demo was over, and `-timedemo` worked only by luck.
- A saved game that could not be written whole, on a full card, no longer takes the place of a good one.
- One visplane too many wrote past the end of its table in `R_CheckPlane`. It stops the game with a message now, as `R_FindPlane` did.
- Four reads or writes outside what the game owns, none of which changed how it plays: a thinker read after it was freed, the tangent table read one entry past its end for a wall seen edge-on, the first screen wipe starting from memory that was never cleared (the three found with the address sanitizer), and the openings buffer, which the original game overruns silently.

### Performance

Every figure with a unit of time is from a Pager (firmware 2.1.0) playing DEMO3 of the shareware game at 480×222 with sound off. The panel takes 39.6 ms to receive a frame, so it shows 25 a second whatever the engine does. What less work buys is processor time for sound and for busier maps, and the rate with the frame cap off (`-uncap`).

| The engine | Work for a frame | Uncapped |
|---|---|---|
| Before the profile (13 December) | 10.15 ms | 88.4 fps |
| Profile-guided | 9.81 ms | 91.3 fps |
| + longer unrolling and four changes to the hot loops | 9.32 ms | 93.5 fps |
| That engine on another day, with another script (14 December) | 9.66 ms | 94.3 fps |
| + the DSP multiply, shared address bases, the division put off | 9.51 ms | 95.5 fps |
| + the view drawn into the panel's image: the release | 7.96 ms | 130.6 fps |

The rows of one day were measured in turn and compare; the same engine's work for a frame came out 4 % apart on the two days. By each day's own ratios the release does a quarter less work for a frame (24 %) than the plain build of the same game, and makes 46 % more frames uncapped. When native resolution was first built, in November, a frame took 11.2 ms and the uncapped rate was 85.

What the panel shows went from about 15 frames a second, torn, at 320×200 (v6.0) to 25 whole ones at 480×222, two thirds more pixels: that is the thread that sends each frame (see Display), not the engine's speed.

What was done, in the order of the table. Percentages of instructions are counted under emulation, where every instruction of a frame can be counted; the Pager's own figures are in milliseconds.

- **A profile-guided build.** The engine is built with counters, plays the three shareware demos and two maps with random input under emulation, on both ways of drawing, and is built again by what ran often (GCC's `-fprofile-use`). With `-fprofile-partial-training`, so that what the training never ran is compiled as it would be without a profile: without it, random play was up to 9 % slower than the plain build. 0.33 ms less work a frame on the Pager (3.3 %). The same binary, byte for byte, from the same sources.
- **Loops unrolled 16 times** where GCC's limit is 8: 1.4 to 2.0 % fewer instructions. (Unrolling as such is worth 11 to 13 %.)
- **The blit in four instructions a pixel** where it had five: the 24KEc's indexed halfword load (`lhx`, DSP extension), which the compiler does not choose for this table and is asked for by name. 5.9 % of a frame.
- **The HUD's layout tables are kept** and not built again at each of its four positions every frame, and a patch that is only moved is copied, not scaled: 2.2 %.
- **A floor pixel's texture index is one bit-field insertion** (`ins`, MIPS32r2) where it was a mask and an or: 1.8 %.
- Those four and the unrolling: another 0.50 ms on the Pager (5.0 %).
- **`FixedMul` through a DSP accumulator** (`mult`, `extr.w`): two instructions where the plain expression compiles to six. 1 %.
- **Globals reached from shared bases** (`-fsection-anchors`), where each took an address load of its own every time: 3 % fewer instructions, 12 KB less code.
- **No division for a wall column that draws nothing.** The step down a column was divided out for every column of every wall, and more than half are hidden behind nearer walls: about 850 of 1,486 divisions a frame are gone. Timed on the Pager, one takes 61 ns, 35 cycles.
- Those three: 0.15 ms on the Pager (1.6 %).
- **No second pass over the picture**: the view drawn into the panel's image (see Display). 1.55 ms on the Pager (16 %), and a quarter fewer data-cache misses in the emulator's model of the cache. A set of light maps in the panel's colours is made once for each of the game's palettes, so a pain or pickup flash is a change of pointer; that is how PrBoom's family and FastDoom do it.
- The column and span drawers keep their tables in registers: 3 to 4 %.
- **Music that is off costs nothing**, also after it was on: no synth is set up or run.
- **The list of games is there in half a second.** It took 9.3 s with ten WADs, most of it reading two files through for the text "MAP01"; the payload now reads a WAD's directory.

What the new picture costs: light in the panel's colours added 0.11 ms to a frame on the Pager when it had 32 levels. As the payload runs it now (64 levels, dither, see-through things, brightmaps) it is 3.8 % more instructions than the plain picture drawn the same way, and 18 % fewer than the engine needed before any of the panel work; that last form has not been timed on the Pager.

Tried and left out: `-O2` (3 to 5 % more instructions), one LTO partition and more inlining (nothing), the wall loop compiled twice for the two pictures (the profile made the common one 1.4 % slower), a 4×4 dither for walls in 256 colours (4 to 5 %), FastDoom's way of letting far monsters think less often (frame times fell apart), prefetches placed by hand (35 % slower; replaced in v5.0), and Nuked OPL3 as the music chip (nine to eleven times DBOPL's work, and it lost by ear).

The binary is 960 KB (v6.0: 724 KB). Of the difference, the DEHACKED reader is 42 KB, and UMAPINFO with the add-ons' rules 24 KB.

### Build and tests

- `tools/pager-make` runs the engine's Makefile with the SDK's compiler inside a rootless podman image, also on an aarch64 host, and `tools/pager-emu` runs a MIPS binary under qemu-user.
- The Makefile rebuilds when the configuration or a header changes. `HOST=1` builds for the machine at hand, for sanitizers; `DEHACKED=0` and `NO_PAGER_SOUND=1` leave those parts out.
- **A regression suite**, `tests/run`: 409 cases, 189 of them in the quick set, that play the engine under emulation. Demos, every display option, scripted play, saving, the menus, every map of the eight WAD sets, the add-ons from map to map, UMAPINFO and DEHACKED lumps, the sound module; the picture drawn into the panel's image against the picture drawn the old way, frame for frame; the payload's script against stand-ins for the Pager's commands. Each case is compared with recorded checksums of the game and of its frames, and a frame that costs 2 % more instructions fails. The quick set runs again under the address sanitizer. `tests/README.md` has the rest.
- A headless backend in the engine, which the suite runs.
- **The build is profile-guided** (see Performance): `./build.sh build` makes a new profile when the engine's sources have changed, `tools/pgo-profile.sh` is the training, and without podman the build is a plain one.
- `perf/OPTIMIZATION_RESEARCH.md`, sections 12 to 29: what was measured and decided along the way, with what was tried and dropped.

### Credits

This port stands on other people's engines. What was taken as code keeps its authors' notices in the files. All of it is under the GNU GPL, version 2, and so is everything here; nearly every file adds "or any later version", the ones written for this port included.

Code:

- **id Software**: DOOM, in the source released in 1997.
- **[Chocolate Doom](https://github.com/chocolate-doom/chocolate-doom)** (Simon Howard and its contributors): the engine underneath. For this release also its DEHACKED reader, its WAD merging (`-merge`), and its OPL music player with the chip it played on then, the DBOPL emulator of **[DOSBox](https://www.dosbox.com/)**. Deathmatch is its network code, cut down to the client and put on plain sockets (`net_*.c`), and speaks its protocol, so desktop players join with Chocolate Doom itself. The PC speaker's tones are its as well. Inside it, the MUS converter is Ben Ryves's, and the emulation of DOOM's overruns is Andrey Budko's, from PrBoom+.
- **[doomgeneric](https://github.com/ozkl/doomgeneric)** (ozkl): Chocolate Doom's game with the platform taken out, so that a port is a handful of functions; its Linux console backend (Techflash) is what the Pager's display, buttons and frame thread grew from.
- **[Crispy Doom](https://github.com/fabiangreffrath/crispy-doom)** (Fabian Greffrath and its contributors), more than any other:
  - motion between game tics: the view, things, the weapon, moving floors and ceilings, scrolling walls, ported. Most of it is the work of Lexi Mayfield (LexiMax), whose comments are marked [AM] there;
  - Episodes 5 and 6 for SIGIL and SIGIL II, and No Rest for the Living as a game of its own: their rules, names, par times and endings;
  - the BEX half of the DEHACKED reader: par times, code pointers, strings, the names of the flags;
  - the brightmaps: its colour tables and its list of 86 wall textures, taken as they are (`r_bmaps.c`), which it adapted from Doom Retro and publishes under the GPL, version 2 or later;
  - and, written again here after it: which things are see-through and by what rule, the HUD drawn straight over the view (its "Crispy HUD"), the edges of the wide status bar, the fine steps of light across a floor (its smooth lighting), and "A secret is revealed!", which Woof says too.
- **[Woof](https://github.com/fabiangreffrath/woof)** (Roman Fomin, Fabian Greffrath and its contributors): what an entry of UMAPINFO means and what its silence means, and the table of thing names for boss actions (`g_umapinfo.c`), which goes back to the first implementation, PrBoom+um by Christoph Oelckers.
- **[Doom Retro](https://github.com/bradharding/doomretro)** (Brad Harding): where the brightmap tables come from, by way of Crispy Doom. Doom Retro itself is under version 3 of the GPL or later; nothing was taken from it directly.

Ideas, read in their source and written again here:

- **The sky that keeps its shape** is in Woof, Doom Retro, International Doom and DSDA-Doom, after ZDoom's `r_linearsky`; the cylinder sky in the first three.
- **Drawing 16 bits a pixel directly**: libretro-prboom, PrBoom-Plus and Doom Legacy do, Crispy Doom's true-colour build and Odamex draw 32, all through tables from palette entry to finished pixel. That PrBoom's family and **[FastDoom](https://github.com/viti95/FastDoom)** convert every palette once and change a pointer for a flash is where that came from here.
- **Finer light**: Crispy Doom's true-colour build and Doom Retro have more than DOOM's 32 levels, and Doom Retro dithers between two of them; reading what they, FastDoom, Woof and DSDA-Doom do about the stripes on walls decided what was tried here.
- **FastDoom** and **[RP2040 Doom](https://kilograham.github.io/rp2040-doom/)** (and embeddedDOOM) were the reading for the first releases' optimizations: fixed-point multiplies inline from the one, drawing into a second buffer from the other.
- **Nuked OPL3** (Nuke.YKT), the chip Chocolate Doom plays on today, was built in for the listening tests and is not in the release.
- The microcontroller ports that were read for the panel work (rp2040-doom, esp32-doom, stm32doom, the Game & Watch port, retro-go) all draw 8 bits and convert on the way out; two of them turn the picture in that pass.
- Fabien Sanglard's *Game Engine Black Book: DOOM*, and the MIPS 24K programmer's guide, for where a frame's time goes and what this processor can do about it.

And **Hak5**, for the Pager and for firmware 2.1.0: its display path and its sound device are what the 25 frames a second and the sound are made of, and its payload commands are the list of games.

### Known limits

- Maps have to be in DOOM's original format. WADs that need the map features of Boom, MBF or MBF21 are not supported, and the engine does not warn of them.
- In a DEHACKED patch, things and frames beyond DOOM's own (DEHEXTRA, DSDHacked) and the code pointers and flags of MBF and MBF21 are not understood. The rest of the patch is read, with a warning.
- SIGIL and SIGIL II show their 128-row sky, not the taller one they bring for ports in which the player can look up.
- Sound and the 25 frames a second need Pager firmware 2.1.0.

## v6.0 (2026-01-16)

- **Save and load without a keyboard**: Green + Power saves, Red + Power loads, neither asks for confirmation. Empty save slots come with a name filled in.
- **The Power button** switches to the next weapon.
- Buzzer notifications for what happens in a multiplayer lobby.
- Built with the OpenWrt SDK 24.10.0 and GCC 13.3.0, with GCC 13's interprocedural optimizations. Row offsets are precomputed: 6 to 7 % faster rendering.
- The payloads print their opening screen in one piece.
- `monitor-servers` has a console UI.

## v5.0 (2026-01-12)

- **Performance**: link-time optimization, the DSP extension's indexed loads (11 % faster rendering), GCC's automatic prefetching in place of the manual prefetch in the render loop (which had been 35 % slower), frame pacing with `clock_nanosleep`, and `mobj_t` laid out for the cache. The options `-noprefetch`, `-fpsdebug` and `-vsync` are gone: what they chose is fixed when building.
- **Nightmare** can be started without a keyboard to confirm it.
- **Deathmatch**: items respawn (`-altdeath`), skill 3, two button presses to join. Automatch tries three times; quitting a lobby leads to the server browser; the server search no longer flickers; the Pager's spinner shows while loading.
- `perf/MIPS_OPTIMIZATION_GUIDE.md`.

## v4.4 (2026-01-09)

- Player names in deathmatch apply in every connection mode.
- A fix for buffered output in the payload.

## v4.3 (2026-01-09)

- Messages while loading and on exit.
- A tool that monitors the deathmatch servers.

## v4.2 (2026-01-09)

- Prefetching enabled.

## v4.1 (2026-01-09)

- The cap of 35 frames a second is back, and frame-rate debugging is off.

## v4.0 (2026-01-09)

- **Server browser and automatic matchmaking** for deathmatch.

## v3.1 (2026-01-09)

- The player's name in deathmatch can be set.

## v3.0 (2026-01-09)

- A cap of 35 frames a second by default.
- The payloads stop more of the Pager's services while the game runs and drop caches first. `nice -n -20` is gone: it caused lag and crashes.
- The strafe controls are on the payloads' opening screens.

## v2.0 (2026-01-07)

The first tagged release: single player and multiplayer deathmatch (Chocolate Doom's protocol), `install-wads.sh` for one's own WADs (recognised by checksum), USB keyboards, `screenshot.sh`.
