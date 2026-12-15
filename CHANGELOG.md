# Changelog

What has changed in DOOM for the WiFi Pineapple Pager, newest first. A release is a tag of this repository. The engine is built from the [doomgeneric-pager](https://github.com/lmacken/doomgeneric-pager) fork, and its changes are listed here together with those of the payloads and the tools.

## v7.0 (2026-12-11)

The game at the panel's own resolution, with sound, a HUD, a page of extras for the Pager's buttons, and add-on WADs played as their authors meant them.

### Display

- **The view is drawn straight into the panel's image.** DOOM draws 256 palette colours into a buffer, and a second pass turned every pixel into the panel's 16-bit colour and a quarter turn round. A level's view is now drawn in the panel's colours and orientation to begin with (`-direct`, which the payload passes). The same picture, pixel for pixel but for a few pixels of a spectre; a fifth less work a frame on the Pager (7.96 ms against 9.66 ms), 131 frames a second uncapped where it was 94.
- **Light in real colours.** With the picture made of colours, the light levels are worked out in them (`-truelight`): 64 where DOOM has 32, each the colour itself at that level and not the nearest of the palette's 256, dithered against the panel's 32 levels of red and blue. The stripes along walls and the lines across floors are gone, and colours keep their hue as they darken.
- **See-through fireballs and bright lamps.** Fireballs, plasma, puffs, teleport fog and explosions are drawn see-through, the glowing ones added to what is behind them (`-translucent`; the things and the rule are Crispy Doom's). The lit parts of 91 wall textures stay bright in a dark room (`-brightmaps`; the tables are Crispy Doom's).
- `-saturation` and `-panelgamma` tune every colour shown, for a panel that wants it.

- **Native resolution.** The game is drawn at the panel's 480×222. Until now it was drawn at 320×200 and stretched over the panel, which made its columns alternately one and two pixels wide. The menus, the title and the screens between levels keep their shape between black bars. `HIRES=0` on the make line builds the 320×200 engine.
- **A field of view of 117°** at native resolution, the angle at which proportions are DOOM's own on the panel's square pixels. `-fov <60..125>` changes it. Earlier releases ran at 90°: the Makefile's `-DFIELDOFVIEW` never took effect.
- **About 25 frames a second on the panel, each one whole**, with Pager firmware 2.1.0. A thread sends each frame to the panel as soon as it is drawn. Before, the display driver sent one on a timer of its own, every 57 ms or so: about 15 a second, with tearing. Older firmware is recognised at the start and keeps the old path; `-present sync|async` decides by hand.
- **Motion between game tics.** The game advances 35 times a second and the panel shows about 25 frames, so a frame used to show one or two whole steps of motion, unevenly. Each frame is now drawn at the point between two steps that matches its time: the view, monsters and items, the weapon, doors and lifts, scrolling walls. Ported from Crispy Doom. `-nointerp` turns it off.
- **A HUD in place of the status bar.** The view takes the full height of the panel, 222 rows instead of 187, with health and armour over it at the bottom left and ammo and keys at the bottom right. `-sbar stretch` brings the bar back, and `-sbar 1x` shows it at one art pixel per panel pixel.
- **A sky that keeps its shape.** In a wide view DOOM pulls the sky out sideways towards the edges, 3.7 times at 117°, so that a cloud grows as it leaves the middle of the screen. The sky now has one scale all the way across. `-sky vanilla` is the old sky, `-sky cyl` a third way of drawing it.
- The automap is drawn at the panel's resolution.

### Sound

The game has sound, through the Pager's piezo buzzer. It needs firmware 2.1.0; where the device is missing the game is silent, as before.

- **Effects.** DOOM's own samples, up to 16 at once. Next to nothing comes out of the buzzer below 1 kHz, so the samples are driven into a clipper, which turns their thumps into harmonics the buzzer does reproduce. The WAD's PC speaker versions of the effects can be played instead or on top (`-sndpc 1|2`).
- **Music.** The buzzer has no bass, and most of a song is bass, so none of this sounds like DOOM on a sound card. A dozen ways of playing the score were compared by ear on the Pager, round against round, and three are left, on the Music setting of the Pager extras page; the song that is playing starts again in the one that is picked. OPL, which a first start plays, is the Sound Blaster rendition: Chocolate Doom's player on an emulated OPL2 chip that runs at twice the output rate, with the bass filtered out before it can distort and the drums played by the mixer (noise that fades) in place of the chip's own. Pulse is the score on two square-wave voices, two octaves up, where the buzzer is loud; Pulse+Drums adds the same drums on a voice of their own. `-music <0..3>` sets what a first start begins with. The pulse voices play MIDI files as well as DOOM's MUS scores, so SIGIL and SIGIL II have their music in every setup. The music slider starts at 15 of 15, the effects slider at 8. While music is off nothing of it runs, also after it was on: no synth is set up or played, and the stream closes between effects.
- `-gamevol N` sets both volume sliders at the start. `-nosound`, `-nosfx` and `-nomusic` are DOOM's usual switches. `NO_PAGER_SOUND=1` on the make line builds without sound.

### Pager extras

A new page of the Options menu, "Pager extras", for playing with a D-pad and two buttons. Each setting is also an option on the command line. What the menu changes is kept from one start to the next in `extras.cfg` of the DOOM payload (`-features FILE`), which the deathmatch and WAD payloads use as well.

| Setting | What it does | Starts as |
|---|---|---|
| Always run (`-alwaysrun`) | Run without a run key | off |
| Auto use (`-autouse`) | Opens the door, or presses the switch, that the player walks up to. Never an exit, never a door without its key | on |
| Autosave (`-autosave`) | Saves each level as it starts, in a slot of its own. Dying goes back to the last save of that level instead of to its start with a pistol | on |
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

- **One payload.** DOOM, the full games, the add-ons and deathmatch were a payload each. Now there is one: it looks into its `wads/` folder, shows a list of what it finds (`LIST_PICKER`, firmware 1.0.8 and later), opens it on the game played last, and starts that one. The games everybody knows are listed by name. Any other WAD is in the list as well, an IWAD as a game of its own and a PWAD on top of the game its maps are for: under the name it gives itself (`GAMECONF`), else the name a well-known WAD of that file name goes by (some ninety: Sunlust, Alien Vendetta, Freedoom and so on), else its file's name, and marked "(no maps)" if it is a pack of textures or sounds and not a game. Deathmatch is an entry of the same list. Each game keeps its saves in a folder of its own. While it looks through the WADs a spinner says "Loading WADs..."; which game an unknown WAD's maps are for is read from the WAD's directory of lumps, not by reading the file through, so the list is there in under half a second with ten WADs on the Pager.
- **The screen can be borrowed, and is not yet.** Firmware 1.1.2 and later can lend a payload the screen and the buttons (`UI_TAKEOVER`, `UI_RELEASE`) with the Pager's own program still running, so that nothing has to start again after the game. The payload knows how (`TAKEOVER=ui`), with the old way as the fallback, and puts the backlight back should it change. But it stops the Pager's program for the game, as every release has: tried on firmware 2.1.0, the program dimmed the lent screen after 15 seconds without a button and switched it off after a minute, and the game has the buttons.
- **Whatever happens, the Pager comes back.** Also when the payload is stopped while the game runs, the screen and the services are given back, the motor is off and the D-pad lights are as they were.

### install-wads.sh

- **It copies WADs, and that is all.** Every WAD in `wads/` goes into the DOOM payload's `wads/` folder on the Pager, the ones nobody has heard of included: only what is not there yet, each copy checked. It makes no payloads any more.
- **An older install is folded in.** The WADs and saved games of the payloads earlier releases made for each WAD, and of the deathmatch payload, are moved into the DOOM payload, and those payloads are removed.
- `list` says what becomes of each file in `wads/`, and `identify` what a WAD is.

### build.sh

- **One script builds, tests and deploys**: `./build.sh build`, `test`, `deploy`, `all` (deploys only if every test passed), `status`, `rollback`, `update` and `clean`. Plain `./build.sh` builds and deploys, as before, and now skips the deploy when no Pager is connected.
- **The engine's source is built as it is.** `./build.sh` used to reset `build/doomgeneric` to the published branch and delete its untracked files on every run, and `--clean` removed it together with the SDK. Nothing resets it now; `update` moves it forward when it can, and `clean` removes only what the build made.
- **Builds where there is no `make`**, in a rootless podman image. `tools/setup.sh` makes the images for building and for testing.
- **Deploys check what they do.** Only files that differ are copied, each copy is compared with the original, and nothing is copied while DOOM runs on the Pager. The engine that is replaced is kept there as `doomgeneric.prev`, and `rollback` puts it back. The WAD payloads follow the base payloads.
- **The payload scripts under `payloads/` are the ones to edit.** The templates at the top of the repository had fallen behind them (a build put v5.0's opening screen back) and are gone.
- `--dev`, `--local`, `--no-release` and `--sync-payloads` are gone; `--no-deploy` and `--deploy-only` still work.
- The DOOM and deathmatch payloads switch the vibration motor off when the game has ended.

### Fixed

- `-playdemo` ended in "W_GetNumForName: ... not found" when the demo was over, and `-timedemo` worked only by luck.
- A saved game that could not be written whole, on a full card, no longer takes the place of a good one.
- One visplane too many wrote past the end of its table in `R_CheckPlane`. It stops the game with a message now, as `R_FindPlane` did.
- Four reads or writes outside what the game owns, none of which changed how it plays: a thinker read after it was freed, the tangent table read one entry past its end for a wall seen edge-on, the first screen wipe starting from memory that was never cleared (the three found with the address sanitizer), and the openings buffer, which the original game overruns silently.

### Performance

- Measured on the Pager (firmware 2.1.0, DEMO3): 25 frames a second at either resolution, the push to the panel being the limit. The work for a frame is 11.2 ms at native resolution and 8.5 ms at 320×200; without the frame cap, 85 and 95 frames a second.
- The column and span drawers keep their tables in registers: 3 to 4 % fewer instructions a frame, counted under emulation.
- The binary is 1010 KB (v6.0: 724 KB). Of the difference, the DEHACKED reader is 42 KB, and UMAPINFO with the add-ons' rules 24 KB.

### Build and tests

- `tools/pager-make` runs the engine's Makefile with the SDK's compiler inside a rootless podman image, also on an aarch64 host, and `tools/pager-emu` runs a MIPS binary under qemu-user.
- The Makefile rebuilds when the configuration or a header changes. `HOST=1` builds for the machine at hand, for sanitizers; `DEHACKED=0` and `NO_PAGER_SOUND=1` leave those parts out.
- **A regression suite**, `tests/run`: 354 cases that play the engine under emulation. Demos, every display option, scripted play, saving, the menus, every map of the eight WAD sets, the add-ons from map to map, UMAPINFO and DEHACKED lumps, the sound module. Each case is compared with recorded checksums of the game and of its frames, and a frame that costs 2 % more instructions fails. `tests/README.md` has the rest.
- A headless backend in the engine, which the suite runs.
- `perf/OPTIMIZATION_RESEARCH.md`, sections 12 to 20: what was measured and decided along the way.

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
