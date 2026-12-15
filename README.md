# DOOM for WiFi Pineapple Pager

Play the classic 1993 FPS on your [WiFi Pineapple Pager](https://shop.hak5.org/products/wifi-pineapple-pager)!

[![Darren Kitchen playing DOOM on the Pager](doomdarren.png)](https://www.youtube.com/live/Er7XwjwmfIU?si=CsJcLTFFy_HVQuCv&t=15302)
*Darren Kitchen demoing DOOM on the Pager — [watch the full video](https://www.youtube.com/live/Er7XwjwmfIU?si=CsJcLTFFy_HVQuCv&t=15302)*

## Quick Install

### Using Pull Payload PR

If you have the `general` → `Pull Payload PR` payload on your pager, type PR `130` to install.

### Manual Install

Copy the pre-built files to your Pager:

```bash
scp -r payloads/user/games/doom root@172.16.52.1:/root/payloads/user/games/
```

Then find DOOM in: **Payloads → Games → DOOM**

The shareware game is in it. For the full games and add-ons, copy your WADs into its `wads/` folder on the Pager: see [Installing Your WADs](#installing-your-wads).

Sound and the fast display path need Pager firmware 2.1.0 or later. On older firmware the game runs without sound and at a lower frame rate.

## What You Get

| | |
|:---:|:---:|
| ![Native resolution with the HUD](img/native-hud.png) | ![Crosshair](img/native-crosshair.png) |
| ![The Pager extras page](img/pager-extras.png) | ![The status bar, for those who want it back](img/native-statusbar.png) |

*The frames the engine sends to the panel, taken from the test build: the HUD, the crosshair, the Pager extras page, and the status bar for those who want it back.*

- **The panel's own resolution.** The game is drawn at 480×222, one sample for every pixel of the panel, with a field of view of 117°.
- **About 25 frames a second**, each one whole, and motion drawn between game tics so that it stays even.
- **Light in the panel's own colours.** The view is drawn straight into the panel's 16-bit image, with 64 dithered light levels where DOOM has 32 picked from 256 colours: the stripes along walls and the lines across floors are gone. Fireballs and plasma are see-through, and lamps stay lit in a dark room.
- **A HUD in place of the status bar**: the view takes the full height, with health and armour at the bottom left, ammo and keys at the bottom right. The status bar is a Pager extra away.
- **Sound effects and music** through the Pager's buzzer: DOOM's score as the Sound Blaster's chip played it, or on square-wave voices, or none. Which is a Pager extra.
- **Pager extras**: auto use and autosave (both on from the start), a message when you find a secret, a crosshair, the status bar, vibration and D-pad lights when you are hurt, music, on a page of their own in the Options menu.
- **Your own WADs, from one list**: the DOOM entry on the Pager shows every game it finds among your WADs, and deathmatch. Every id game, SIGIL and SIGIL II as Episodes 5 and 6, No Rest for the Living and the Master Levels as games of their own. WADs that describe their maps in a UMAPINFO lump or change the game with a DEHACKED patch are read.
- **Multiplayer deathmatch** against other Pagers and desktop players.

[CHANGELOG.md](CHANGELOG.md) has what changed in each release.

## Supported WADs

| | |
|:---:|:---:|
| ![The list of games on the Pager](img/wad-chooser.png) | ![SIGIL II in the episode menu](img/sigil2-episodes.png) |

*The DOOM payload's list of games, on the Pager's screen; and the episode menu with SIGIL II picked from it.*

**Bring your own WADs!** Only the shareware `doom1.wad` is included. To play the full games, copy your legally obtained WAD files into the payload's `wads/` folder on the Pager ([how](#installing-your-wads)). There is one DOOM payload: it shows a list of every game it finds there, and deathmatch.

### IWADs (Base Games)

| Game | WAD File | Status |
|------|----------|--------|
| [DOOM Shareware](https://doomwiki.org/wiki/DOOM1.WAD) | `doom1.wad` | ✅ Works |
| [DOOM Registered](https://doomwiki.org/wiki/DOOM.WAD) | `doom.wad` | ✅ Works |
| [DOOM II](https://doomwiki.org/wiki/DOOM2.WAD) | `doom2.wad` | ✅ Works |
| [Final DOOM: TNT Evilution](https://doomwiki.org/wiki/TNT:_Evilution) | `tnt.wad` | ✅ Works |
| [Final DOOM: Plutonia](https://doomwiki.org/wiki/The_Plutonia_Experiment) | `plutonia.wad` | ✅ Works |

| | |
|:---:|:---:|
| ![DOOM](img/doom.png) | ![DOOM II](img/doom2-1.png) |
| ![Final DOOM: Plutonia](img/plutonia-3.png) | ![Final DOOM: TNT](img/finaldoom-tnt-wad-1.png) |

### PWADs (Add-ons)

| Add-on | WAD File | Requires | Status |
|--------|----------|----------|--------|
| [No Rest for the Living](https://doomwiki.org/wiki/No_Rest_for_the_Living) | `nerve.wad` | `doom2.wad` | ✅ Works (a game of its own) |
| [Master Levels](https://doomwiki.org/wiki/Master_Levels_for_Doom_II) | `masterlevels.wad` | `doom2.wad` | ✅ Works (a game of its own) |
| [SIGIL](https://doomwiki.org/wiki/SIGIL) | `sigil.wad` | `doom.wad` | ✅ Works (Episode 5) |
| [SIGIL II](https://doomwiki.org/wiki/SIGIL_II) | `sigil2.wad` | `doom.wad` | ✅ Works (Episode 6) |

| | |
|:---:|:---:|
| ![SIGIL](img/sigil-wad-0.png) | ![SIGIL Gameplay](img/sigil-wad-6.png) |
| ![SIGIL II: E6M2](img/sigil2-e6m2.png) | ![SIGIL II: E6M3](img/sigil2-e6m3.png) |
| ![Master Levels](img/masterlevels-wad-1.png) | ![No Rest for the Living](img/doom2-wad-nrftl.png) |

### Installing Your WADs

Copy them into the `wads/` folder of the DOOM payload on the Pager. That is all there is to it: the payload looks into that folder every time it starts.

```bash
scp doom2.wad sunlust.wad root@172.16.52.1:/root/payloads/user/games/doom/wads/
```

The folder comes with the payload, with the shareware game (`doom1.wad`) in it. The Pager runs an SFTP server as well, so a graphical client can put the files there (host `172.16.52.1`, user `root`).

With this repository cloned there is a script that does it for a whole folder: put the WADs into `wads/` here, and

```bash
./install-wads.sh list      # What is in wads/, and what becomes of each file
./install-wads.sh deploy    # Copy them to the Pager: only what is not there yet, each copy checked
```

`./build.sh deploy` does the second as well, after the payload.

The payload lists what it finds in its `wads/` folder (`/root/payloads/user/games/doom/wads/`) when it starts:

- the games of the tables above, by their names;
- **any other WAD**: an IWAD as a game of its own, a PWAD on top of DOOM II if it has maps named `MAP01` and so on, otherwise on top of DOOM (`doom.wad`: the shareware game takes no add-ons, as it never did). One whose game is not there is listed all the same and says what it needs. It is listed under the name it gives itself (the `GAMECONF` lump of the 2024 release's WADs, which also says which game it is for), else under the name a well-known WAD of that file name goes by (`sunlust.wad` is Sunlust, `av.wad` Alien Vendetta, `freedoom2.wad` Freedoom: Phase 2; nearly a hundred of them, in `payload.sh`), else under its file's name. A PWAD without any map is marked **(no maps)**: textures or sounds made for other WADs, which change nothing by themselves;
- **Deathmatch (online)**.

The list is in alphabetical order, with deathmatch after the WADs. Each game keeps its saved games in a folder of its own under `saves/` in the payload; only the shareware game saves beside the engine (`.savegame/`), as it always has.

An install from before there was one payload had a payload for each WAD and one for deathmatch. `./install-wads.sh deploy` moves their WADs and saved games into the DOOM payload and removes them. The shareware WAD used to be beside the engine: the payload finds it there too, and a deploy moves it into `wads/`.

### WAD Compatibility Notes

- **The add-ons describe themselves.** A WAD that puts its maps into the places of DOOM's has to tell the engine what is different about them: which map follows which, what a level is called, its sky and music, where the game ends. The recent releases of all four add-ons (and of TNT and Plutonia) do so in a [UMAPINFO](https://doomwiki.org/wiki/UMAPINFO) lump, and the engine reads it, with the meaning each entry has in [Woof](https://github.com/fabiangreffrath/woof). `-nomapinfo` leaves the lumps unread.
- **DEHACKED patches are read.** A WAD can bring a [DEHACKED](https://doomwiki.org/wiki/DeHackEd) patch as a lump, which changes the game's own tables: a monster's hit points, the frames of its animation, weapons, par times, texts. The reader is [Chocolate Doom](https://github.com/chocolate-doom/chocolate-doom)'s, which this engine comes from, with what [Crispy Doom](https://github.com/fabiangreffrath/crispy-doom) adds for patches in Boom's form (`[PARS]`, `[CODEPTR]`, flags by name, no header line). `-nodehlump` leaves the lumps unread, `-deh FILE` reads a patch from a file.
- **What other WADs need.** Maps have to be in DOOM's original format. WADs made for Boom, MBF or MBF21 are not supported, and the engine does not warn of them. A patch that goes beyond DOOM's own tables (DEHEXTRA, MBF, MBF21, DSDHacked) is read as far as it stays within them, with a warning for the rest.
- **SIGIL** and **SIGIL II** are Episodes 5 and 6, with an entry of their own in the episode menu and their level names, intermission picture, music, secret level, closing text and credits. SIGIL II is loaded with `-merge`: it adds a floor texture and wall patches that `-file` does not find. Their sky is the 128-row picture that both WADs bring, not the taller one made for engines in which the player can look up.
- **No Rest for the Living** takes the place of the first nine maps of DOOM II and is a game of its own: its level names, par times, music and skies, the secret exit of map 4 to map 9 and from there to map 5, and after map 8 its closing text and the cast.
- The **Master Levels** (the 21 maps in one file of the 2024 release) are a game of their own as well: their order, with the secret level Bad Dream behind map 18, their names, skies and music, and their own ending after map 20. No par times are shown: the WAD gives none.

## Controls

| Input | Action |
|-------|--------|
| D-pad | Move/Turn |
| Red | Fire |
| Power | Next Weapon |
| Green | Select (menus) |
| Green + Up | Open doors/Use |
| Green + Down | Automap |
| Green + Left/Right | Strafe |
| Green + Power | Quicksave |
| Red + Power | Quickload |
| Red + Green | ESC (Menu/Quit) |

### USB Keyboard Support

External USB keyboards work alongside the Pager's built-in buttons. **Plug in your keyboard before launching the game** - input devices are detected at startup.

### Pager Extras

**Options → Pager extras** in the game's menu holds settings for playing with a D-pad and two buttons. Left, right or select changes one, and a line underneath says what it does. They are kept from one start to the next, in `extras.cfg` of the DOOM payload, for every game it starts.

| Setting | What it does | Starts as |
|---------|--------------|-----------|
| Always run | Run without a run key | Off |
| Auto use | Opens the door, or presses the switch, that you walk up to. Never an exit, never a door without its key | On |
| Autosave | Saves each level as it starts. Dying goes back to the last save of that level instead of to its start with a pistol | On |
| Secret message | "A SECRET IS REVEALED!" when you find one. Off is DOOM's own way: it says nothing, and counts the secrets up at the end of the level | On |
| Crosshair | Off, on, or "target": red while a shot would hit | Off |
| Status bar | HUD: the view fills the screen, with health, armour, ammo and keys drawn over it. Bar: DOOM's status bar across the width, the view above it. Bar 1:1: the bar at its own size, centred | HUD |
| Vibration | The motor runs when you are hurt, longer for more damage. "All" adds your own shots and pickups | All |
| D-pad lights | Dark while playing, a red flash when you are hurt | On |
| Music | DOOM's music on the buzzer, in one of three setups (below), or off. The song that is playing starts again in the one you pick | OPL |

The buzzer has no bass, and most of a song is bass, so none of them sounds like DOOM on a sound card. These are the three that held up when a dozen ways of playing it were compared by ear on the Pager, round against round:

| Music | What plays |
|-------|------------|
| OPL | The Sound Blaster's FM chip in software, as DOOM played it in 1993: the chip run at twice the output rate, the bass filtered out before it can distort, and the drums played by the mixer (noise that fades, the hi-hats short) in place of the chip's own, which were lost under everything else |
| Pulse | The score on two square-wave voices, two octaves up, where the buzzer is loud. The clearest |
| Pulse+Drums | The two voices of Pulse, and the same drums on a voice of their own |

All of them play the MIDI music that WADs such as SIGIL and SIGIL II bring, as well as DOOM's own scores. A song written for a whole band has more to say than two voices can: the newest notes win.

The music slider (Options → Sound Volume) starts at the top, because the buzzer is quiet; the effects slider starts in the middle, as in DOOM.

With music on, the sound stream stays open all the time: 6 % of the processor for OPL and 1 % for the pulse voices, measured on the Pager, and up to half a frame a second. With music off none of it runs, also after it was on: no synth is set up or played, and the stream closes between effects.

## Display and Sound

The engine starts with the display settings that looked best on the Pager. To change something, add an option to the `LOOK=` line of the payload's `payload.sh`, which is what the engine is started with.

The payload asks for a picture that DOOM's own renderer cannot draw. DOOM draws into a picture of 256 palette colours, and a second pass turns that into the panel's 65,536. Here the view is drawn straight into the image the panel is sent (`-direct`), which is 16 % less work a frame on the Pager, and since that image holds real colours the light can be done in them (`-truelight`): 64 light levels where DOOM has 32, each the colour itself and not the nearest of the palette's, with every other pixel rounded the other way so that the panel's 32 levels of red and blue do not show as steps. The stripes along walls and the lines across floors that DOOM's light tables leave are gone. On top of that, fireballs, plasma, puffs and explosions are see-through (`-translucent`) and the lit parts of wall textures stay bright in a dark room (`-brightmaps`). Take the options out of `LOOK=` for DOOM's own picture; the game itself is the same either way.

| Option | What it does |
|--------|--------------|
| `-sbar hud\|stretch\|1x` | What the Status bar extra starts as, by name: the HUD (default), the status bar across the full width, or the status bar at one art pixel per panel pixel |
| `-sky linear\|cyl\|vanilla` | How the sky is drawn in the wide view. `linear` (default) keeps its shape, `vanilla` is DOOM's own, which stretches towards the edges |
| `-fov <60..125>` | The field of view in degrees (default 117) |
| `-direct` | Draw the view of a level straight into the panel's image, 16 bits a pixel. The same picture as without, but for a few pixels of a spectre, for 16 % less work a frame |
| `-truelight` | With `-direct`: light levels in the panel's colours, 64 of them, dithered. `-lightlevels 32` for DOOM's count, `-nolightdither` for no dither |
| `-translucent` | With `-direct`: fireballs, plasma, smoke, teleport fog and explosions are see-through; the ones that glow are added to what is behind them |
| `-brightmaps` | With `-direct`: what is lit by itself in a wall texture (a computer panel's lamps, an exit sign) is drawn at full brightness |
| `-saturation <percent>`, `-panelgamma <percent>` | Colour tuning for the panel, on everything shown; 100 leaves it as it is |
| `-nointerp` | No motion between game tics |
| `-music <0..3>` | The music setup a first start begins with: 0 none, 1 OPL (default), 2 Pulse, 3 Pulse+Drums |
| `-nomusic` | No music at all: the Music setting of the Pager extras then does nothing |
| `-gamevol N` | Both volume sliders at the start (otherwise effects 8, music 15, of 15) |
| `-nosound` | No sound at all |
| `-alwaysrun`, `-autouse`, `-autosave`, `-secrets`, `-leds` `<0\|1>`, `-crosshair`, `-statusbar`, `-vibrate` `<0\|1\|2>` | What a Pager extra starts as |
| `-nomapinfo`, `-nodehlump` | Leave a WAD's UMAPINFO or DEHACKED lumps unread |

The buzzer is a piezo disc: next to nothing comes out of it below 1 kHz. The effects are DOOM's own samples, driven into a clipper that turns their thumps into harmonics the buzzer does reproduce. The WAD's PC speaker versions of the effects can be played instead, or on top (`-sndpc 1|2`).

## Multiplayer Deathmatch

Connect to our public DOOM servers for multiplayer deathmatch!

| | |
|:---:|:---:|
| ![How to find a match](img/deathmatch-list.png) | ![Server Browser](img/pager-lobby-browser.png) |
| ![Lobby](img/pager-lobby.png) | ![Deathmatch Gameplay](img/deathmatch-1.png) |

Start the **DOOM** payload (Payloads → Games) and pick **Deathmatch (online)** from its list.

**Connection Modes:**
- **Find a match** - Instant matchmaking to best available server
- **Browse servers** - Manual server selection with real-time status
- **Direct connect** - Connect to specific IP:port

Desktop players can join with [Chocolate Doom](https://www.chocolate-doom.org/):
```bash
chocolate-doom -iwad doom1.wad -connect 64.227.99.100:2342
```

### Network Features
- [Chocolate Doom](https://www.chocolate-doom.org/) 3.1.x protocol compatibility
- Works with vanilla Chocolate Doom server
- POSIX socket-based network layer (no SDL dependency)

## Build from Source

```bash
./build.sh            # build, then deploy if a Pager is connected
./build.sh build      # build the engine and put it into the payloads
./build.sh test       # run the regression suite (--full: every map of every WAD)
./build.sh deploy     # copy the payloads to the Pager, without building
./build.sh all        # build, test, and deploy if every test passed
./build.sh status     # the source, the build and what is on the Pager
./build.sh rollback   # on the Pager, put back the engine the last deploy replaced
```

A build:
1. Downloads the OpenWrt SDK (~400MB, once, into `build/`)
2. Clones our [doomgeneric fork](https://github.com/lmacken/doomgeneric-pager) into `build/doomgeneric` (once)
3. Makes a profile of the engine at play, if its sources have changed since the last one (see below)
4. Cross-compiles for MIPS with that profile (`build/pager/doomgeneric`)
5. Puts the engine into `payloads/user/games/doom` and writes the checksums

The engine's source is built as it is. Nothing resets it, so you can work in `build/doomgeneric` and build what is there; `./build.sh update` fetches its branch and moves up to it. `./build.sh build HIRES=0` passes a setting to make (this one builds the 320×200 engine).

The build is profile-guided: the engine is first built with counters in it and plays the shareware demos under emulation, and the compiler then arranges the real build by what ran often (`tools/pgo-profile.sh`). Measured on the Pager, that is 3 % less work per frame; the picture is the same, frame for frame. A profile takes a few minutes and is made again only when the engine's sources change. `./build.sh build PGO=0` builds without one, which is quicker while working on the engine, and so does a host with no emulator (it says so). What is packaged for a release should be a profiled build: it is the one the tests and CI build, and CI reports when the packaged binary is not the one it built.

A deploy copies only the files that differ and compares each copy with the original. It refuses while DOOM is running on the Pager, and keeps the engine it replaces as `doomgeneric.prev`. After the payload it copies the WADs of `wads/` into the payload's `wads/` folder on the Pager. `PAGER=root@host` names another Pager.

### Requirements

- Linux, with `curl`, `git`, `zstd` and `tar`
- `make`, or `podman`: without `make` the build runs in a rootless podman image, which `tools/setup.sh` makes, once
- For the profile-guided build, `podman` and `tools/setup.sh` once (the engine is played under qemu-user in its images); without them the build is a plain one
- On a host that is not x86-64, `qemu-user-static` as well (Fedora: `qemu-user-static-x86`): the SDK's compiler is an x86-64 program

```bash
sudo apt install curl git zstd make qemu-user-static
```

### Tests

`./build.sh test` runs `tests/run`: the engine is built with a test backend in place of the Pager's display and played under emulation (qemu-user). The quick set is 189 cases and takes half a minute once built: demos, every display option, scripted play, saving, the menus, the sound module, and the payload scripts against stand-ins for the Pager's commands. `--full` makes it 409, with every map of the eight WAD sets and the add-ons from map to map. Each case is compared with recorded checksums and pictures, and a frame that costs 2 % more instructions fails. The engine under test is built with the same profile as `./build.sh build` uses (`./build.sh test PGO=0` tests a plain build). The tests need `podman`, `python3` and `tools/setup.sh` once; [tests/README.md](tests/README.md) has the rest.

GitHub Actions runs the quick set, and again under the address sanitizer, on every push to a branch other than `main` and every pull request (`.github/workflows/tests.yml`). `main` on GitHub takes only commits that have passed it: push with `tools/push-main.sh`, which sends the commit to the branch `ci-staging`, waits for the tests and then pushes it to `main`. A plain `git push` of an untested commit is refused. It tests the engine commit that `engine.rev` names; `./build.sh build` writes that file, so it goes into the commit with the payloads. It builds that commit the way `./build.sh build` does, which gives the same binary byte for byte, and warns when the packaged engine is another one. Push the engine's branch first: CI can only check out a commit GitHub has. The commercial WADs are never uploaded, so their cases are skipped there and stay a run at home (`./build.sh test --full`). `tools/ci-status.sh` shows, with `gh`, whether the pinned engine is on GitHub and how the last runs went.

## Screenshots

Capture a screenshot from your Pager's framebuffer and save it locally:

```bash
./screenshot.sh                  # Landscape (default)
./screenshot.sh -n               # Portrait (raw framebuffer)
./screenshot.sh my_shot.png      # Custom filename
```

## Technical Details

- **CPU**: [MIPS 24KEc](https://en.wikipedia.org/wiki/MIPS_architecture#MIPS32/64_Release_2) @ 580MHz (soft-float, 8-stage pipeline)
- **RAM**: 64MB DDR2
- **Display**: 222×480 [RGB565](https://en.wikipedia.org/wiki/High_color) via SPI, mounted sideways. A full frame takes about 40 ms to send with firmware 2.1.0: 25 frames a second
- **Sound**: a piezo buzzer on a PWM output, an ALSA PCM device since firmware 2.1.0
- **Input**: GPIO buttons via `/dev/input/event0`

### Rendering Limits (Increased for SIGIL and Complex WADs)

The vanilla DOOM engine has [static limits](https://doomwiki.org/wiki/Static_limits) that can cause crashes on complex maps like SIGIL. These have been increased:

| Limit | Original | Modified |
|-------|----------|----------|
| [MAXVISPLANES](https://doomwiki.org/wiki/Visplane) | 128 | 1024 |
| [MAXVISSPRITES](https://doomwiki.org/wiki/Sprite) | 128 | 512 |
| [MAXDRAWSEGS](https://doomwiki.org/wiki/Drawseg) | 256 | 4096 |

Measured with the camera at every thing of every map, looking eight ways (`-sweep` in the test build): SIGIL needs up to 591 visplanes and 1777 drawsegs, SIGIL II 503 and 1235, No Rest for the Living 388 and 1044; the id games stay under 210 and 310. The vanilla limit on the size of a saved game (180 KB) is lifted as well: SIGIL and SIGIL II have maps that need up to 218 KB.

### Engine Modifications

**Display Pipeline**
- The game is drawn at 480×222, the panel's own size. A level's view goes straight into the image the panel is sent: 16-bit RGB565, already turned for the panel, which is mounted sideways (222×480). The title, the screens between levels, the automap and a view with the status bar are drawn into a buffer of palette entries, as DOOM does, and converted and turned on the way out
- Light levels are worked out in the panel's colours, 64 of them, dithered; see-through sprites and brightmaps are drawn in the same pass
- The 3D view fills the panel at a field of view of 117°; menus, the title and the screens between levels keep their shape between black bars
- A thread sends each frame to the panel as soon as it is drawn, and only the rows in use
- Motion is interpolated between game tics: the view, things, the weapon, doors and lifts (from Crispy Doom)
- `HIRES=0` builds the earlier engine: 320×200, stretched over the panel by lookup tables

**Frame Pacing**
- Default 35 FPS cap matches DOOM's native [TICRATE](https://doomwiki.org/wiki/Tic)
- `clock_nanosleep()` with absolute timing for precise frame pacing
- The panel takes about 25 frames a second; each is drawn for the moment it will be shown

**Sound**
- A mixer thread writes to the kernel's PCM interface directly (the Pager has no libasound); the stream only runs while something is audible
- DOOM's samples through a clipper, or the WAD's PC speaker effects as band-limited square waves
- Music on pulse-wave voices, or Chocolate Doom's OPL player on DOSBox's DBOPL emulator, which needs no floating point once its tables are built. The setup can be changed while a song plays: the song starts again in the new one

**Input System**
- GPIO button mapping (red/green buttons)
- Button combo detection with proper state tracking
- Strafe combos: Green+Left/Right for strafing
- USB keyboard support (detected at startup)

**WADs**
- UMAPINFO and DEHACKED lumps are read; `-merge` for WADs that add floor textures, sprites or wall patches
- Episodes 5 and 6 (SIGIL, SIGIL II) and No Rest for the Living, after Crispy Doom

**Performance Optimizations**

| Optimization | Notes |
|--------------|-------|
| **Profile-guided build** | The engine plays the shareware demos and two maps under emulation, and is then built by what ran often: 3 % less work a frame on the Pager |
| **The view drawn into the panel's image** | No second pass that converts and turns every pixel: 16 % less work a frame on the Pager |
| **Light maps in the panel's colours** | A set for each of the game's palettes, made once: a pain or pickup flash is a change of pointer |
| **DSP indexed loads** | `lbux`, `lwx` and `lhx` (`-march=24kec` brings the DSP extension); the blit and the 16-bit drawers ask for `lhx` by name |
| **DSP multiply** | `FixedMul` through an accumulator (`mult`, `extr.w`): two instructions where it was six |
| **Shared address bases** | `-fsection-anchors`: 3 % fewer instructions a frame, 12 KB less code |
| **No division for hidden wall columns** | The step down a wall column is divided out only for columns that draw: about 850 of 1,486 divisions a frame are gone |
| **Loops unrolled 16 times** | GCC's limit is 8; the hot loops are a few instructions long |
| **Link-Time Optimization (LTO)** | Cross-module inlining |
| **GCC Auto-Prefetch** | `-fprefetch-loop-arrays` |
| **GCC 13 IPA Optimizations** | `-fipa-pta`, `-fmodulo-sched`, `-fsched-pressure`, `-fsplit-paths` |
| **Precomputed Row Offsets** | No multiply in the inner render loops |
| **Cache-Aligned Tables** | Lookup tables aligned to 32-byte cache lines |
| **mobj_t Cache Layout** | Hot fields grouped in the first three cache lines |
| **Static, stripped binary** | 960 KB |

The changelog's [Performance](CHANGELOG.md#performance) section has what each of these measured, on the Pager and under emulation, and what was tried and left out.

**Compiler Flags (MIPS 24KEc @ 580MHz, GCC 13.3)**
```
-O3 -flto -march=24kec -mtune=24kec -mbranch-likely
-ffast-math -funroll-loops -fomit-frame-pointer -finline-functions
--param max-unroll-times=16 --param max-unrolled-insns=400
--param max-average-unrolled-insns=160
-fsection-anchors -fprefetch-loop-arrays
-fipa-pta -fmodulo-sched -fmodulo-sched-allow-regmoves
-fsched-pressure -fsplit-paths
-fprofile-use -fprofile-partial-training -fprofile-correction
```

### Payload Optimizations

The payload stops the Pager's own program for the time of the game and starts it again afterwards, which takes a few seconds each way; Bluetooth and PineAP's scanning stop with it, since the game shares one small processor with them.

Firmware 1.1.2 and later can lend a payload the screen and the buttons instead (`UI_TAKEOVER` and `UI_RELEASE`), with the program still running: the menu is back the moment the game ends, and a game that stopped with an error is a dialog with its last words. The payload can do that (`TAKEOVER=ui` in `payload.sh`), but does not: on firmware 2.1.0 the program keeps its idle timers while its screen is lent, and since the game has the buttons it sees none, dims the screen after a few seconds and switches it off after a minute. The payload puts the light back when that happens, a moment late each time.

However a payload ends, also when it is stopped from the web interface, the Pager gets its screen and services back, the vibration motor is off and the D-pad lights are as they were. The lines that do this come from one place (`pager_payload_takeover` in `tools/pager-lib.sh`), and the test suite runs the payloads against stand-ins for the Pager's commands on firmware old and new.

## Files

```
├── build.sh              # Build, test, deploy
├── install-wads.sh       # WAD installer tool
├── screenshot.sh         # Pager screenshot utility
├── CHANGELOG.md          # What changed in each release
├── wads/                 # Your WADs, for install-wads.sh and the tests
├── img/                  # Screenshots
├── tests/                # Regression suite (tests/run)
├── tools/                # Build and emulation wrappers, sound and display test tools
├── perf/                 # Optimization and research notes
├── ansible/              # Deathmatch server playbook
├── build/                # Made by build.sh (not in git)
│   ├── doomgeneric/      #   the engine fork (github.com/lmacken/doomgeneric-pager)
│   ├── openwrt-sdk/      #   the compiler
│   └── pager/            #   the engine built for the Pager
└── payloads/             # The Pager payload
    └── user/games/
        └── doom/              # payload.sh, the engine, and wads/ with the
                               # shareware WAD (on the Pager also saves/)
```

## Future Ideas

- **Kernel module** (`doom_fb.ko`) for bypassing fbtft overhead
- **DMA transfers** for framebuffer writes
- **Dirty rectangle tracking** to only update changed screen regions
- **DOOM theme ringtone** using the piezoelectric buzzer
- **Boom and MBF map features**, for the many WADs that need them

## License

- [DOOM source code](https://github.com/id-Software/DOOM): GPL-2.0
- [doomgeneric](https://github.com/ozkl/doomgeneric): GPL-2.0
- [Chocolate Doom](https://github.com/chocolate-doom/chocolate-doom), which doomgeneric is made from and which more was taken from here (the DEHACKED reader, WAD merging, the OPL music player with DOSBox's DBOPL): GPL-2.0
- [Crispy Doom](https://github.com/fabiangreffrath/crispy-doom) (interpolation, Episodes 5 and 6, No Rest for the Living, the BEX half of the DEHACKED reader, the brightmap tables, which come from [Doom Retro](https://github.com/bradharding/doomretro)) and [Woof](https://github.com/fabiangreffrath/woof) (UMAPINFO's table of thing names): GPL-2.0

The changelog's [Credits](CHANGELOG.md#credits) say what was taken from each, and whose ideas were written again here.

- `doom1.wad`: [Shareware](https://doomwiki.org/wiki/DOOM1.WAD) (freely distributable)
