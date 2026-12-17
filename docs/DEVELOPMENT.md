# Development

How to build and test DOOM for the WiFi Pineapple Pager, and how it works inside. If you only want to play, see the [README](../README.md).

## Requirements

- Linux with `curl`, `git`, `zstd`, `tar` and `make`
- On a computer that is not x86-64, `qemu-user-static` (on Fedora, `qemu-user-static-x86`), because the compiler is an x86-64 program
- Optional: `podman`, for the profile-guided build and the tests. Run `tools/setup.sh` once to create the container images. With them, you don't need `make` on the computer itself

On Debian or Ubuntu:

```bash
sudo apt install curl git zstd tar make qemu-user-static podman
```

## Building

```bash
./build.sh            # build, then deploy if a Pager is connected
./build.sh build      # build the engine and put it into the payload
./build.sh test       # run the regression tests
./build.sh deploy     # copy the payload and your WADs to the Pager, without building
./build.sh all        # build, test, and deploy if every test passed
./build.sh status     # show the source, the build and what is on the Pager
./build.sh rollback   # restore the engine that the last deploy replaced
./build.sh update     # update the engine's source to the latest version
```

The first build downloads the OpenWrt SDK (about 400 MB) and clones the [engine's source](https://github.com/lmacken/doomgeneric-pager) into `build/doomgeneric`. You can edit the source there: a build never resets it. The finished engine goes into `payloads/user/games/doom`.

You can pass settings to a build:

- `./build.sh build PGO=0` skips the profile, which is quicker while you work on the engine.
- `./build.sh build HIRES=0` builds the older 320×200 engine.

**Profile-guided build:** the script first builds the engine with counters in it and plays the game under emulation. The compiler then optimises the code that ran most often. This takes a few minutes and is repeated only when the source changes. Without the container images, the script makes a plain build instead and tells you so. Releases should always use a profiled build.

**Deploying:** only files that differ are copied, and every copy is checked. A deploy stops if DOOM is running on the Pager. To use a Pager at another address, set `PAGER=root@host`.

## Testing

`./build.sh test` plays the engine under emulation and compares the results with recorded pictures and checksums. It also fails if a frame needs 2 % more instructions than before. The quick set has 192 cases and takes about half a minute once everything is built. `./build.sh test --full` runs 412 cases, including every map of the eight supported WAD sets. See [tests/README.md](../tests/README.md) for details.

GitHub Actions runs the quick set, with and without the address sanitizer, on every pull request and on every push to a branch other than `main`. Commercial WADs are never uploaded, so the cases that need them run only on your own computer.

`main` accepts only commits that have passed the tests. To publish a commit:

1. Push the engine's branch first, if it changed. The tests use the engine commit named in `engine.rev`, which `./build.sh build` updates.
2. Run `tools/push-main.sh`. It pushes the commit to the `ci-staging` branch, waits for the tests, and then pushes it to `main`.

`tools/ci-status.sh` shows the latest test runs, and whether the engine commit is on GitHub.

## Taking Screenshots

This saves what is on the Pager's screen. It needs `python3` with Pillow.

```bash
./screenshot.sh                  # landscape
./screenshot.sh -n               # portrait, as the panel stores it
./screenshot.sh my_shot.png      # choose the file name
```

## Hardware

- **Processor:** [MIPS 24KEc](https://en.wikipedia.org/wiki/MIPS_architecture#MIPS32/64_Release_2) at 580 MHz, without a floating-point unit
- **Memory:** 256 MB DDR2
- **Display:** 222×480 [RGB565](https://en.wikipedia.org/wiki/High_color) over SPI, mounted sideways. With firmware 2.1.0, sending a full frame takes about 40 ms, which limits the game to 25 frames a second
- **Sound:** a piezo buzzer, available as an ALSA device since firmware 2.1.0
- **Input:** the Pager's buttons and USB keyboards, read from `/dev/input`

## How the Engine Works

**Display**
- A level is drawn at 480×222, straight into the panel's 16-bit image and already rotated. The title, the automap, the screens between levels and the view with the status bar are drawn in DOOM's 256 colours first, then converted.
- A separate thread sends each frame to the panel as soon as it is drawn.
- Motion is interpolated between game steps, using code from Crispy Doom.
- The engine draws at most 35 frames a second, DOOM's own [tic rate](https://doomwiki.org/wiki/Tic).

**Sound**
- A mixer thread writes directly to the kernel's sound device, because the Pager has no libasound.
- The buzzer is almost silent below 1 kHz. Sound effects are clipped on purpose, which adds higher harmonics that the buzzer can play.
- OPL music uses Chocolate Doom's player with DOSBox's DBOPL emulator.

**Network**
- The engine speaks the protocol of [Chocolate Doom](https://www.chocolate-doom.org/) 3.1 and works with its standard server.

### Rendering Limits

DOOM's [static limits](https://doomwiki.org/wiki/Static_limits) are too small for complex maps such as SIGIL's, so they have been raised:

| Limit | Original | Here |
|-------|----------|------|
| [MAXVISPLANES](https://doomwiki.org/wiki/Visplane) | 128 | 1024 |
| [MAXVISSPRITES](https://doomwiki.org/wiki/Sprite) | 128 | 512 |
| [MAXDRAWSEGS](https://doomwiki.org/wiki/Drawseg) | 256 | 4096 |

The most that any supported map was measured to need is 591 visplanes and 1777 drawsegs, both in SIGIL. The 180 KB limit on saved games is gone too, because some maps in SIGIL and SIGIL II need up to 218 KB.

### Performance

These changes made the most difference:

| Optimisation | Effect |
|--------------|--------|
| Drawing straight into the panel's image | 16 % less work per frame on the Pager |
| Profile-guided build | 3 % less work per frame on the Pager |
| Shared address bases (`-fsection-anchors`) | 3 % fewer instructions per frame, and 12 KB less code |
| No division for hidden wall columns | About 850 of 1,486 divisions per frame removed |
| DSP instructions (`lbux`, `lwx`, `lhx`, `extr.w`) | Faster table lookups, and fixed-point multiplication in two instructions instead of six |
| Light tables in the panel's colours | Pain and pickup flashes only switch a pointer |
| Loops unrolled 16 times | Twice GCC's usual limit |

The changelog's [Performance](../CHANGELOG.md#performance) section has all the measurements, including what was tried and left out. The compiler flags are in the engine's `Makefile.mipsel` and in `tools/pgo-profile.sh`.

## How the Payload Works

The payload stops the Pager's own program, Bluetooth and PineAP scanning while you play, because the game needs the whole processor. It starts them again when the game ends, even if the payload is stopped from the web interface. This takes a few seconds each way.

Firmware 1.1.2 and later can lend the screen to a payload without stopping the Pager's program (`TAKEOVER=ui` in `payload.sh`). This is off by default because, on firmware 2.1.0, the Pager still dims the screen and switches it off during the game.

## Files

```
├── build.sh              # build, test and deploy
├── install-wads.sh       # copy WADs to the Pager
├── screenshot.sh         # save a picture of the Pager's screen
├── payloads/             # the DOOM payload, as installed on the Pager
├── wads/                 # your WADs
├── docs/                 # this page and the advanced settings
├── img/                  # screenshots
├── tests/                # regression tests
├── tools/                # build, emulation, sound and display tools
├── perf/                 # optimisation notes
├── ansible/              # deathmatch server setup
└── build/                # created by build.sh, not in git
```

## Future Ideas

- A kernel module or DMA transfers, to send frames to the panel faster
- Sending only the parts of the screen that changed
- A DOOM ringtone for the buzzer
- Support for Boom and MBF maps
