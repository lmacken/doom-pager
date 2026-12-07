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
| [No Rest for the Living](https://doomwiki.org/wiki/No_Rest_for_the_Living) | `nerve.wad` | `doom2.wad` | ✅ Works |
| [Master Levels](https://doomwiki.org/wiki/Master_Levels_for_Doom_II) | `masterlevels.wad` | `doom2.wad` | ✅ Works |
| [SIGIL](https://doomwiki.org/wiki/SIGIL) | `sigil.wad` | `doom.wad` | ✅ Works (Episode 3) |
| [SIGIL II](https://doomwiki.org/wiki/SIGIL_II) | `sigil2.wad` | `doom.wad` | ✅ Works (Episode 1, converted on install) |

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

- **SIGIL** uses the "compat" version which replaces Episode 3 (select Episode 3 in menu)
- **SIGIL II** keeps its maps in Episode 6 slots, which an engine can only reach with [UMAPINFO](https://doomwiki.org/wiki/UMAPINFO) support. This engine has none, so `install-wads.sh` converts the WAD (`tools/make-sigil2-compat.py`): SIGIL II takes the place of Episode 1, with its own menu entry, level names, intermission picture, sky and demos, and is loaded with `-merge`. Select SIGIL II, the first episode. Episode 1 because only there the secret exit of map 3 leads back to map 4. The level names on the automap, the par times and the closing text stay those of DOOM's Episode 1.
- **No Rest for the Living** and the **Master Levels** replace the first maps of DOOM II. Their maps play, and No Rest for the Living brings its own title picture, intermission picture and level names. The engine has no rules of its own for either, so what happens between maps is DOOM II's. In No Rest for the Living that shows in three places: the secret exit of map 4 does not reach the secret level (it starts map 4 again, or leads to map 1 when the game was started or loaded on map 4), DOOM II's story text appears after map 6, and after map 8 the game goes on to map 9 (the secret level) and DOOM II's map 10 instead of ending.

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
        ├── doom-sigil2/       # SIGIL II (as Episode 1)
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
