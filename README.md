# DOOM for WiFi Pineapple Pager

Play the classic 1993 FPS on your [WiFi Pineapple Pager](https://shop.hak5.org/products/wifi-pineapple-pager)!

[![Darren Kitchen playing DOOM on the Pager](doomdarren.png)](https://www.youtube.com/live/Er7XwjwmfIU?si=CsJcLTFFy_HVQuCv&t=15302)
*Darren Kitchen demoing DOOM on the Pager — [watch the full video](https://www.youtube.com/live/Er7XwjwmfIU?si=CsJcLTFFy_HVQuCv&t=15302)*

**[Install](#install)** · **[Add your WADs](#add-your-wads)** · **[Controls](#controls)** · **[Pager extras](#pager-extras)** · **[Deathmatch](#multiplayer-deathmatch)** · **[Build](#build-from-source)** · **[Changelog](CHANGELOG.md)**

[![tests](https://github.com/lmacken/doom-pager/actions/workflows/tests.yml/badge.svg?branch=ci-staging)](https://github.com/lmacken/doom-pager/actions/workflows/tests.yml)

## Features

- 🖥️ **A sharp, full-screen picture** at the panel's own 480×222, at about 25 frames a second
- 💡 **Smooth lighting**, see-through fireballs, and lamps that stay bright in the dark
- 🔊 **Sound effects and music** through the Pager's buzzer
- 📂 **Your own WADs**: the full games, the official add-ons, SIGIL and many more
- 🌐 **Online deathmatch** against other Pagers and desktop players
- 🎮 **Made for the Pager**: doors that open as you walk up to them, autosave, vibration and D-pad lights

| | |
|:---:|:---:|
| ![A Cyberdemon and a pack of arch-viles in Plutonia](img/cyberdemon-plutonia.png) | ![Firing the BFG at cacodemons in No Rest for the Living](img/nerve-map06.png) |
| ![The plasma gun under the galaxy sky in TNT: Evilution](img/tnt-map20.png) | ![A deathmatch duel in DOOM II](img/deathmatch-dead-simple.png) |
| ![A cacodemon in DOOM II](img/doom2-cacodemon.png) | ![A lost soul in SIGIL II](img/sigil2-e6m8.png) |

## Install

Connect the Pager to your computer, then run:

```bash
git clone --depth 1 https://github.com/lmacken/doom-pager
cd doom-pager
scp -r payloads/user/games/doom root@172.16.52.1:/root/payloads/user/games/
```

On the Pager, open **Payloads → Games → DOOM**. The shareware game is included, so you can play right away.

Pager firmware **2.1.0 or later** is recommended. Older versions have no sound and a lower frame rate.

> You can also install DOOM from the Pager itself: run the `Pull Payload PR` payload and enter PR `130`.

## Add Your WADs

Copy your own, legally obtained WAD files into the payload's `wads/` folder on the Pager:

```bash
scp doom.wad sigil.wad root@172.16.52.1:/root/payloads/user/games/doom/wads/
```

They appear in the list the next time you start DOOM.

| Game | File | Also needs |
|------|------|------------|
| [DOOM Shareware](https://doomwiki.org/wiki/DOOM1.WAD) | `doom1.wad` (included) | |
| [The Ultimate DOOM](https://doomwiki.org/wiki/DOOM.WAD) | `doom.wad` | |
| [DOOM II](https://doomwiki.org/wiki/DOOM2.WAD) | `doom2.wad` | |
| [TNT: Evilution](https://doomwiki.org/wiki/TNT:_Evilution) | `tnt.wad` | |
| [The Plutonia Experiment](https://doomwiki.org/wiki/The_Plutonia_Experiment) | `plutonia.wad` | |
| [SIGIL](https://doomwiki.org/wiki/SIGIL) (Episode 5) | `sigil.wad` | `doom.wad` |
| [SIGIL II](https://doomwiki.org/wiki/SIGIL_II) (Episode 6) | `sigil2.wad` | `doom.wad` |
| [No Rest for the Living](https://doomwiki.org/wiki/No_Rest_for_the_Living) | `nerve.wad` | `doom2.wad` |
| [Master Levels](https://doomwiki.org/wiki/Master_Levels_for_Doom_II) | `masterlevels.wad` | `doom2.wad` |

| | | |
|:---:|:---:|:---:|
| ![The list of games on the Pager](img/wad-chooser.png) | ![DOOM](img/title-doom1.png) | ![DOOM II](img/title-doom2.png) |
| ![TNT: Evilution](img/title-tnt.png) | ![The Plutonia Experiment](img/title-plutonia.png) | ![SIGIL](img/title-sigil.png) |
| ![SIGIL II](img/title-sigil2.png) | ![No Rest for the Living](img/title-nerve.png) | ![Master Levels](img/title-masterlevels.png) |

SIGIL and SIGIL II also work under their release names, such as `SIGIL_V1_23.wad`. Use the regular file, not the `COMPAT` one.

**Other WADs** appear in the list too. An add-on runs on top of DOOM or DOOM II, depending on its maps, so you need the full version of that game as well. WADs that need Boom, MBF or MBF21 features are not supported. [More about WADs](docs/ADVANCED.md#wads)

## Controls

| Button | Action |
|--------|--------|
| D-pad | Move and turn |
| Red | Fire |
| Power | Next weapon |
| Green | Select (in menus) |
| Green + Up | Open doors and use switches |
| Green + Down | Show or hide the map |
| Green + Left/Right | Strafe |
| Green + Power | Quicksave |
| Red + Power | Quickload |
| Red + Green | Open or close the menu |

To quit, open the menu and choose **Quit Game**.

A USB keyboard works too, if you plug it in **before** starting the game.

## Pager Extras

These settings are in the game's menu, under **Options → Pager extras**. Your choices are saved.

| | |
|:---:|:---:|
| ![The Pager extras page](img/pager-extras.png) | ![The crosshair](img/native-crosshair.png) |

| Setting | What it does | Default |
|---------|--------------|---------|
| Always run | You always run instead of walking | Off |
| Auto use | Opens doors and presses switches as you walk up to them, except exits | On |
| Autosave | Saves at the start of each level, apart from your own saves. If you die, you go back to your last save in that level. To continue after quitting, choose the last entry in **Load Game** | On |
| Secret message | Tells you when you find a secret | On |
| Crosshair | Off, On, or Target, which turns red when a shot would hit | Off |
| Status bar | The HUD, or DOOM's classic status bar in one of two sizes | HUD |
| Vibration | Off, Hits (when you are hurt), or All (also your shots and pickups) | All |
| D-pad lights | The lights flash red when you are hurt | On |
| Music | OPL (closest to the original), Pulse (clearest), Pulse+Drums, or Off | OPL |

You can also change the field of view, colours and lighting: see [launch options](docs/ADVANCED.md#launch-options).

## Multiplayer Deathmatch

With the Pager connected to the internet, start **DOOM** and pick **Deathmatch (online)** from the list.

| | |
|:---:|:---:|
| ![How to find a match](img/deathmatch-list.png) | ![Server browser](img/pager-lobby-browser.png) |
| ![An opponent in deathmatch](img/deathmatch-duel.png) | ![Three opponents at once](img/deathmatch-four.png) |

- **Find a match** joins the best available server
- **Browse servers** lets you choose one
- **Direct connect** asks for a server's IP address

Friends can join from a computer with [Chocolate Doom](https://www.chocolate-doom.org/):

```bash
chocolate-doom -iwad doom1.wad -connect 64.227.99.100:2342
```

## Build from Source

You don't need this to play. On Linux, this builds the engine and copies it to the Pager if one is connected:

```bash
./build.sh
```

[Development](docs/DEVELOPMENT.md) lists what you need to install, and explains how to run the tests and how the engine works.

## Credits and License

Built on [id Software's DOOM](https://github.com/id-Software/DOOM), [doomgeneric](https://github.com/ozkl/doomgeneric), [Chocolate Doom](https://github.com/chocolate-doom/chocolate-doom) (with DOSBox's OPL emulator), [Crispy Doom](https://github.com/fabiangreffrath/crispy-doom) and [Woof](https://github.com/fabiangreffrath/woof). The brightmap tables were made for [Doom Retro](https://github.com/bradharding/doomretro) and come from Crispy Doom. The changelog's [Credits](CHANGELOG.md#credits) say what was taken from each, and who wrote it.

The engine, the payload and the tools are free software under the [GNU GPL, version 2](LICENSE).

`doom1.wad` is the shareware version of DOOM, which may be freely distributed.
