# Advanced Settings and WAD Details

More than you need to play: how the game list works, which WADs are supported, the music settings and the launch options. For installation and controls, see the [README](../README.md).

## The Game List

The payload looks in its `wads/` folder each time it starts, and lists the games in alphabetical order, with deathmatch last. The list needs Pager firmware 1.0.8 or later. On older firmware, the payload starts the shareware game.

- **Names:** a WAD is listed by the title in its `GAMECONF` lump, if it has one. Otherwise, well-known WADs are recognised by file name, so `sunlust.wad` appears as "Sunlust", and any other WAD is listed by its file name.
- **Add-ons (PWADs):** an add-on runs on the game named in its `GAMECONF` lump. Without one, it runs on DOOM II if its maps are named `MAP01` and so on, and on DOOM otherwise. That means the full `doom.wad`: the shareware game does not accept add-ons. If the game is missing, the payload tells you which file to add when you pick the add-on.
- **Full games (IWADs):** these run on their own.
- **"(no maps)":** this marks a WAD that only contains things like textures or sounds. It does nothing by itself.

Each game has its own folder for saved games, under `saves/` in the payload. The shareware game is the exception: its saves are in `.savegame/`.

## Copying Many WADs at Once

Put your WADs into the `wads/` folder of this repository, then run:

```bash
./install-wads.sh list      # show what each file is, and what it will be called on the Pager
./install-wads.sh deploy    # copy the ones that are not on the Pager yet, and check each copy
```

If you are upgrading from v6.0 or earlier, `deploy` also moves the WADs and saved games of the old DOOM payloads into the new one, and removes the old payloads.

## WADs

- **Map format:** maps must be in DOOM's original format. The engine does not warn you when a WAD needs Boom, MBF or MBF21.
- **UMAPINFO:** the engine reads [UMAPINFO](https://doomwiki.org/wiki/UMAPINFO) lumps, which describe a WAD's level names, map order, skies, music and endings. It follows [Woof](https://github.com/fabiangreffrath/woof)'s interpretation.
- **DEHACKED:** the engine reads [DEHACKED](https://doomwiki.org/wiki/DeHackEd) patches, which change things like monsters, weapons and texts. Boom's extended format (BEX) works too. Parts of a patch that go beyond DOOM's own tables (DEHEXTRA, MBF, MBF21, DSDHacked) are skipped with a warning.
- **SIGIL and SIGIL II** are Episodes 5 and 6 in the episode menu, with their own level names, music, secret levels and endings.
- **No Rest for the Living** is a separate game with its own level names, par times, music, skies and ending. Its secret exit, on map 4, leads to map 9 and then back to map 5.
- **Master Levels** is a separate game too. It needs the single-file version from the 2024 release, which has 21 maps. The secret level, Bad Dream, comes after map 18. The WAD has no par times, so none are shown.

## Music

The Pager's buzzer has almost no bass, so the music cannot sound the way it does on a sound card. These three settings sounded best in listening tests on the Pager:

| Setting | What you hear |
|---------|---------------|
| OPL | An emulated Sound Blaster FM chip, as in 1993, with the bass filtered out and louder drums |
| Pulse | The music on two square-wave voices, two octaves higher, where the buzzer is loud. This is the clearest setting |
| Pulse+Drums | The same as Pulse, with drums |

All three play DOOM's own music and the MIDI music that some WADs bring.

The volume sliders are under **Options → Sound Volume**. Music starts at full volume because the buzzer is quiet, and effects start at the middle.

Music uses a little processor time: about 6 % for OPL and 1 % for Pulse, which costs up to half a frame a second. When it is off, it uses none.

## Launch Options

To change how the game starts, edit the `LOOK=` line in the payload's `payload.sh`. By default it contains `-direct -truelight -translucent -brightmaps`. Remove all four for DOOM's original lighting and effects.

Settings you change on the Pager extras page are kept separately, in `extras.cfg` in the payload folder, and apply to every game.

### Display

| Option | What it does |
|--------|--------------|
| `-direct` | Draws the game straight into the panel's 16-bit image, which takes 16 % less work per frame. The next three options need it |
| `-truelight` | Uses 64 smooth light levels instead of DOOM's 32, which removes the stripes on walls and floors. `-lightlevels 32` goes back to 32 levels, and `-nolightdither` turns off dithering |
| `-translucent` | Makes fireballs, plasma, smoke, teleport fog and explosions see-through |
| `-brightmaps` | Keeps the lit parts of walls, such as lamps and exit signs, bright in dark rooms |
| `-fov <60..125>` | Sets the field of view in degrees (default 117) |
| `-sky linear\|cyl\|vanilla` | Sets how the sky is drawn. `linear` (default) keeps its shape, `cyl` is an alternative, and `vanilla` is DOOM's own, which stretches towards the edges |
| `-saturation <percent>`, `-panelgamma <percent>` | Adjust the colours. 100 means no change |
| `-nointerp` | Turns off the smoothing of motion between game steps |

### Sound

| Option | What it does |
|--------|--------------|
| `-gamevol <0..15>` | Sets both volume sliders at the start |
| `-sndpc <1\|2>` | Plays the PC speaker effects instead of the normal ones (1), or both together (2) |
| `-nomusic` | Turns off music completely, whatever the Music setting says |
| `-nosound` | Turns off all sound |

### Pager Extras

These set the starting value of each setting on the Pager extras page. Settings saved in `extras.cfg` take priority over them.

| Option | Values |
|--------|--------|
| `-alwaysrun`, `-autouse`, `-autosave`, `-secrets`, `-leds` | 0 off, 1 on |
| `-crosshair` | 0 off, 1 on, 2 target |
| `-statusbar` | 0 HUD, 1 full-width bar, 2 bar at its original size |
| `-vibrate` | 0 off, 1 hits, 2 all |
| `-music` | 0 off, 1 OPL, 2 Pulse, 3 Pulse+Drums |

### WADs

| Option | What it does |
|--------|--------------|
| `-nomapinfo` | Ignores UMAPINFO lumps |
| `-nodehlump` | Ignores DEHACKED lumps |
| `-deh <file>` | Loads a DEHACKED patch from a file |
