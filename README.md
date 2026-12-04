# Day & Night

A gen1recomp mod for Pokémon Emerald, Ruby and Sapphire. It adds a time of day to
outdoor maps (morning, day, evening and night), following the game's own clock.
After dark, town windows and doors light up.

## What it does
- **Four periods**, using the Gen 5/6 hours that pokeemerald-expansion uses:

  | Period  | Hours       |
  |---------|-------------|
  | Morning | 4:00–11:00  |
  | Day     | 11:00–18:00 |
  | Evening | 18:00–21:00 |
  | Night   | 21:00–4:00  |

  Day is the game's normal look. Morning is a soft warm tint, evening is
  orange, and night is a dark blue.
- **Gradual changes.** During the last hour of each period, the tint moves
  toward the next one in four 15-minute steps (20%, 40%, 60% and 80% of the
  way). It reaches the new period on the hour.
- **Lights in the evening and at night.** In every town and city these light
  up:
  - house windows;
  - the glass doors of Poké Marts, Pokémon Centers and Gyms;
  - the Battle Tents on Emerald, and the Contest Halls that stand in the same
    spots on Ruby and Sapphire;
  - Rustboro's street lamps.

  On Emerald the Battle Frontier is lit too. Only buildings with people inside
  get lit doors.
- **Outdoors only.** Indoor maps, text boxes and menus keep their normal
  colours.
- **TIME OF DAY option** (in the mod's settings):
  - **CLOCK** (the default) follows the game's clock.
  - **MORNING**, **DAY**, **EVENING** or **NIGHT** locks that period.

  When you change the option, the new look fades in over four quick steps.

## Install
Copy the `day_night` folder into gen1recomp's `mods/` folder. To uninstall,
delete it.

Requires gen1recomp 0.4 or later. Tested on 0.4.8 on macOS with Emerald, Ruby
and Sapphire.

## Limits
- Lights exist only in towns and cities. Routes, caves and the sea get the
  tint without lights.
- Ruby and Sapphire share one set of light maps, because their town maps are
  identical.

## How the light maps are made
`day_night/lights/` holds one small zlib-compressed RGBA file per town, with
one texel per map pixel:
- red: street-lamp glow;
- green: lamp tile;
- blue: 255 for a lit window or door pixel, otherwise the warm spill around
  it.

No game graphics are included. The files only say which pixels light up.

They are baked offline by the scripts in `tools/`:
- `render_map.py` renders a town from a pret decomp tree.
- `lights.py` holds the Emerald window, door and Battle Tent rules. These were
  reviewed by hand, town by town.
- `rs_lights.py` carries the Emerald rules over to Ruby and Sapphire. The R/S
  towns use the same metatile numbers in the same cells, but many windows were
  re-coloured or re-drawn, so for each window it lights the R/S pane (out to
  its frame) where Emerald has a lit window. It also has a few R/S-only rules:
  Rustboro's dark panes, Mossdeep's houses and Space Center, and the Contest
  Hall doors.
- `bake_all.py` writes the files and `index.txt`.

To rebuild them (plain Python 3, no extra packages):

```bash
PEE_ROOT=/path/to/pokeemerald-expansion RUBY_ROOT=/path/to/pokeruby BUILD_DIR=build python3 tools/bake_all.py day_night/lights
```

## Credits
- Emerald map, tileset and warp data used to bake the light maps:
  [pokeemerald-expansion](https://github.com/rh-hideout/pokeemerald-expansion)
  (rh-hideout) and the [pret](https://github.com/pret) pokeemerald decomp
  it builds on.
- Ruby/Sapphire map, tileset and warp data:
  [pret/pokeruby](https://github.com/pret/pokeruby).
- Time-of-day hours: pokeemerald-expansion.

## License
MIT. See [LICENSE](LICENSE). Pokémon is © Nintendo / Creatures Inc. / GAME
FREAK inc. This is an unofficial fan project.
