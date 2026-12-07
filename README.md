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

## Supported WADs

| | |
|:---:|:---:|
| ![Pager Menu](img/menu-1.png) | ![Games Menu](img/menu-2.png) |

**Bring your own WADs!** Only the shareware `doom1.wad` is included. Place your legally obtained WAD files in the `wads/` directory to play the full games.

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
| [SIGIL](https://doomwiki.org/wiki/SIGIL) | `sigil.wad` | `doom.wad` | ✅ Works (Episode 5; `SIGIL_COMPAT`: Episode 3) |
| [SIGIL II](https://doomwiki.org/wiki/SIGIL_II) | `sigil2.wad` | `doom.wad` | ✅ Works (Episode 6) |

| | |
|:---:|:---:|
| ![SIGIL](img/sigil-wad-0.png) | ![SIGIL Gameplay](img/sigil-wad-6.png) |
| ![Master Levels](img/masterlevels-wad-1.png) | ![No Rest for the Living](img/doom2-wad-nrftl.png) |

### Installing Additional WADs

1. Place your WAD files in the `wads/` directory
2. Run the installer:

```bash
./install-wads.sh list      # Show available configurations
./install-wads.sh install   # Create payload directories
./install-wads.sh deploy    # Deploy to Pager via SSH
```

### WAD Compatibility Notes

- **The add-ons describe themselves.** A WAD that puts its maps into the places of DOOM's has to tell the engine what is different about them: which map follows which, what a level is called, its sky and music, where the game ends. The recent releases of all four add-ons (and of TNT and Plutonia) do so in a [UMAPINFO](https://doomwiki.org/wiki/UMAPINFO) lump, and the engine reads it (`u_mapinfo.c`; what an entry means is as in [Woof](https://github.com/fabiangreffrath/woof)): the order of the maps by either exit, level names, sky, music, par time, the texts between maps, the ending (a picture or the cast), the episodes of the menu, and what the death of the last boss of a kind sets off. `-nomapinfo` leaves the lumps unread. A WAD can also bring a [DEHACKED](https://doomwiki.org/wiki/DeHackEd) patch as a lump, which changes the game's own tables (a monster's hit points, the frames of its animation, weapons, par times, texts), and that is read as well: the reader is [Chocolate Doom](https://github.com/chocolate-doom/chocolate-doom)'s, which this engine comes from, with what [Crispy Doom](https://github.com/fabiangreffrath/crispy-doom) adds for patches in Boom's form (`[PARS]`, `[CODEPTR]`, flags by name, no header line). `-nodehlump` leaves the lumps unread, `-deh FILE` reads a patch from a file. A patch that goes beyond DOOM's own tables (DEHEXTRA, MBF, MBF21, DSDHacked) is read as far as it stays within them, with a warning for the rest. For a release of a WAD without the lumps, and for the few things they do not carry, the engine has the rules of Crispy Doom for SIGIL, SIGIL II and No Rest for the Living.
- **SIGIL** and **SIGIL II** are Episodes 5 and 6: an entry of their own in the episode menu (the fifth, when one of the two is loaded), with their level names, intermission picture, music, secret level, closing text and credits. SIGIL's par times and the 9000 hit points of SIGIL II's last boss are in the WADs' DEHACKED patches (the patch gives every spider mastermind 9000; the engine keeps DOOM's 3000 outside Episode 6). Not from a lump: the sky, for which the lump names a picture of 240 rows made for engines in which the player can look up; this one draws the 128-row picture that both WADs bring as well. SIGIL II is loaded with `-merge`: it adds a flat and patches that `-file` does not find.
- **Either SIGIL with an older engine.** The WAD payloads run the engine of the base DOOM payload, and look at it when they start. One from before Episodes 5 and 6 gets a file that takes another episode's place: for SIGIL the `SIGIL_COMPAT` file of the same download (Episode 3; put it into `wads/` beside the regular one, as `sigil_compat.wad` or under its own name), for SIGIL II a copy that `install-wads.sh` converts (`tools/make-sigil2-compat.py`; Episode 1, because only there the secret exit of map 3 leads back to map 4). Those keep the level names on the automap, the par times and the closing text of DOOM's own episode. A game saved in one form is not a game of the other, so each has its own directory in the payload (`.savegame`, and `.savegame-episode5` or `.savegame-episode6`). `./install-wads.sh deploy` says which form the engine on the Pager will play.
- **No Rest for the Living** takes the place of the first nine maps of DOOM II and is a game of its own: its level names, par times, music and skies, the secret exit of map 4 to map 9 and from there to map 5, no story text after map 6, and after map 8 its closing text and the cast. Its lump and the engine's own rules (which know the WAD by its file name, `nerve.wad`) give the same game; the tests play both. An engine from before either plays the maps with DOOM II's rules: the secret exit of map 4 does not reach the secret level, DOOM II's story text appears after map 6, and after map 8 the game goes on to map 9 and DOOM II's map 10.
- The **Master Levels** (the 21 maps in one file of the 2024 release) take the place of the first 21 maps of DOOM II, and all that is theirs is in the lump: the order, with the secret level Bad Dream behind map 18 and the way back to map 19; level names, the three skies and the music of each map; the way that opens when the mancubi of maps 19 and 20 have died; no story text of DOOM II's after maps 6 and 11, and their own text and the cast after map 20. No par times are shown: the WAD gives none, and DOOM II's are for other maps. An engine from before plays them as DOOM II's maps 1 to 21: DOOM II's level names on the automap, its skies, music, par times and story texts, the secret exit of map 18 leading on to map 19, the secret level as map 21 after map 20, and DOOM II's map 22 after that.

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

## Multiplayer Deathmatch

Connect to our public DOOM servers for multiplayer deathmatch!

| | |
|:---:|:---:|
| ![Deathmatch Options](img/pager-deathmatch-options.png) | ![Server Browser](img/pager-lobby-browser.png) |
| ![Lobby](img/pager-lobby.png) | ![Deathmatch Gameplay](img/deathmatch-1.png) |

Run the **DOOM Deathmatch** payload from: Payloads → Games

**Connection Modes:**
- **Auto** - Instant matchmaking to best available server
- **Browse** - Manual server selection with real-time status
- **Direct** - Connect to specific IP:port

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
./build.sh
```

This will:
1. Download the OpenWrt SDK (~400MB, cached in `build/`)
2. Clone our [doomgeneric fork](https://github.com/lmacken/doomgeneric-pager) (`pager` branch)
3. Cross-compile for MIPS
4. Deploy to Pager (if connected)

For experimental builds, use `./build.sh --dev` which pulls from the `dev` branch and creates a separate `DOOM DEV` payload.

### Requirements

- Linux (tested on Ubuntu/Debian)
- `curl`, `git`, `make`
- `qemu-user-static` (on non-x86_64 hosts)

```bash
sudo apt install curl git make qemu-user-static
```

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
- **Display**: 222×480 [RGB565](https://en.wikipedia.org/wiki/High_color) via SPI (~20 FPS refresh limit)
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
- 16-bit RGB565 framebuffer support with direct writes
- 90° CCW rotation for portrait display orientation
- Full-screen stretched scaling with widened FOV (gameplay)
- Aspect-correct rendering with letterboxing (menus/title)
- Precomputed lookup tables for X/Y scaling (32-byte cache-aligned)

**Frame Pacing**
- Default 35 FPS cap matches DOOM's native [TICRATE](https://doomwiki.org/wiki/Tic)
- `clock_nanosleep()` with absolute timing for precise frame pacing
- Reduces CPU usage and heat compared to uncapped rendering
- Display limited to ~20 FPS via SPI, but 35 FPS ensures smooth game logic

**Input System**
- GPIO button mapping (red/green buttons)
- Button combo detection with proper state tracking
- Strafe combos: Green+Left/Right for strafing
- USB keyboard support (detected at startup)

**Performance Optimizations**

| Optimization | Status | Notes |
|--------------|--------|-------|
| **Link-Time Optimization (LTO)** | ON | Cross-module inlining, 10% smaller binary |
| **GCC Auto-Prefetch** | ON | `-fprefetch-loop-arrays` adds ~140 prefetch instructions |
| **GCC 13 IPA Optimizations** | ON | `-fipa-pta`, `-fmodulo-sched`, `-fsched-pressure`, `-fsplit-paths` |
| **Precomputed Row Offsets** | ON | Eliminates multiply in inner render loop |
| **RGB565 Palette Precomputation** | ON | 256-entry palette converted to RGB565 once at load |
| **4-Pixel Loop Unrolling** | ON | Inner render loop processes 4 pixels per iteration |
| **Cache-Aligned Tables** | ON | Lookup tables aligned to 32-byte cache lines |
| **DSP Indexed Loads** | ON | ~1000 `lbux`/`lwx` instructions (`-march=24kec` auto-enables `-mdsp`) |
| **mobj_t Cache Layout** | ON | Hot fields grouped in first 2 cache lines |
| **Binary Stripping** | ON | ~700KB vs 1.4MB with debug symbols |

**Compiler Flags (MIPS 24KEc @ 580MHz, GCC 13.3)**
```
-O3 -flto -march=24kec -mtune=24kec -mbranch-likely
-ffast-math -funroll-loops -fomit-frame-pointer -finline-functions
-fprefetch-loop-arrays
-fipa-pta -fmodulo-sched -fsched-pressure -fsplit-paths
```

### Payload Optimizations

The payload scripts stop background services before launching DOOM to maximize available CPU and RAM:

```bash
# Services stopped during gameplay
/etc/init.d/php8-fpm stop    # PHP FastCGI
/etc/init.d/nginx stop        # Web server  
/etc/init.d/bluetoothd stop   # Bluetooth daemon
/etc/init.d/pineapplepager stop
/etc/init.d/pineapd stop
```

All services are automatically restored when DOOM exits.

## Files

```
├── build.sh              # Main build script
├── install-wads.sh       # WAD installer tool
├── screenshot.sh         # Pager screenshot utility
├── doomgeneric/          # Engine fork (github.com/lmacken/doomgeneric-pager)
├── wads/                 # Place your WAD files here
├── img/                  # Screenshots
├── ansible/              # Deathmatch server playbook
└── payloads/             # Pager payload directories
    └── user/games/
        ├── doom/              # Base DOOM (shareware)
        ├── doom-deathmatch/   # Multiplayer
        ├── doom2/             # DOOM II
        ├── doom-sigil/        # SIGIL
        ├── doom-sigil2/       # SIGIL II
        └── ...
```

## Future Ideas

- **Kernel module** (`doom_fb.ko`) for bypassing fbtft overhead and direct USB bulk transfers
- **DMA transfers** for framebuffer writes (CH347 USB-to-SPI bridge currently lacks DMA)
- **Dirty rectangle tracking** to only update changed screen regions
- **Vibrate when hit** using the Pager's vibration motor
- **DOOM theme ringtone** using the piezoelectric buzzer

## License

- [DOOM source code](https://github.com/id-Software/DOOM): GPL-2.0
- [doomgeneric](https://github.com/ozkl/doomgeneric): GPL-2.0
- `doom1.wad`: [Shareware](https://doomwiki.org/wiki/DOOM1.WAD) (freely distributable)
