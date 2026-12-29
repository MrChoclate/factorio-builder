# Factorio builder

Ready-to-paste Factorio: Space Age blueprints for each stage of the game, published with GitHub Pages.

## Generate and test the blueprints

`python3 scripts/build.py` writes the single blocks that the whole base is made from to `scripts/parts/`. They are not on the site. It takes about a minute. `python3 scripts/test_ingame.py <factorio dir>` builds them in a headless game and records the ones that pass in `scripts/tested.json`; run `build.py` again afterwards.

The whole base (`blueprints/base-*`) is made by the goal-down optimiser, see `scripts/GOALDOWN.md`: `goalsearch.py` finds a layout, `goalgame.py` builds it stage by stage in the game, `goalsteps.py` cuts it into small building steps, and `goalpublish.py` writes those as blueprint books.

`python3 scripts/score.py stage1.txt stage2.txt ...` estimates how long a base takes to build from one assembler and one furnace until the rocket silo is researched and every Nauvis science runs at 60 per minute. Lower is better. It first traces every item along the real belts, pipes and power poles (`flow.py`), so a machine that is not connected does not count, and it names the place of each fault. Modules and beacons count too, with their speed, power and cost. It takes about three seconds for the whole base and does not need the game; the options and what it leaves out are at the top of the file.

`python3 scripts/mutate.py block.txt` changes a block at random for about 50 seconds (removes, moves, downgrades and squeezes pieces), throws away every version that breaks a connection or makes less, and writes the best one to a new file. `--compare old.txt new.txt` only says which of two versions scores better. Add `--game <Factorio folder>`: the headless game then checks the steps, which the model alone sometimes gets wrong.

## Update the preview graphics

The site build warns when a blueprint uses a building that has no preview picture; the preview then shows a box with its icon. `python3 scripts/make_sprites.py <folder>` cuts the graphics the blueprints use into `site/sprites.webp`; the folder holds `data-raw*.json` and the `factorio-graphics-*.zip` files. Commit the two `site/sprites.*` files with the blueprint. The icons of what machines make come from `site/icons.webp`. The graphics belong to Wube Software and are only used on this site.

## Add a blueprint

Add two files to `blueprints/`:

- `<id>.txt`: the blueprint string exported from the game or a script
- `<id>.json`: its details

```json
{"id": "robot-mall", "title": "Robot factory", "stage": "robots", "order": 10,
 "summary": "One sentence.", "tested": "in-game",
 "inputs": [{"item": "iron-plate", "per_min": 120, "where": "west side, top belt"}],
 "outputs": [{"item": "construction-robot", "per_min": 5}],
 "power_kw": 1234, "requires": ["construction-robotics"],
 "steps": ["Paste it, then connect the belts."], "expansion": "Where to grow."}
```

`id`, `title`, `stage`, `summary`, `tested` (`in-game`, `calculated` or `no`), `inputs` and `outputs` are required. Use `[]` when a blueprint has no input or no output. `where` is optional and says where the item connects. Stages are in `stages.json`. A planned entry with an `id` disappears from the site once a blueprint with that id exists.
The site works out the preview, size and building list from the string.

## Calculator

`site/calculator.html` works out buildings, belts, power and raw materials for any Space Age item, using only the buildings marked as unlocked. It can also plan upcycling to a better quality, keep to the planets you build on and draw the flow of items.
`site/solver.js` does the maths, and `node tools/test_solver.mjs` checks it. `site/layout.js` turns a plan into a blueprint, with beacons where they save buildings, and `node tools/test_layout.mjs` draws one for every item on every planet. After a game update, refresh `site/calculator.json` with `tools/extract_game_data.py`,
and the icons with `tools/build_icons.py`.

## Run it locally

```sh
python3 tools/build_site.py && python3 -m http.server -d dist
```

Pushing to `main` publishes the site.
