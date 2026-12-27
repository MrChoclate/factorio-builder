# Factorio builder

Ready-to-paste Factorio: Space Age blueprints for each stage of the game, published with GitHub Pages.

## Add a blueprint

Add two files to `blueprints/`:

- `<id>.txt`: the blueprint string exported from the game or a script
- `<id>.json`: its details

```json
{"id": "robot-mall", "title": "Robot factory", "stage": "robots", "order": 10,
 "summary": "One sentence.", "tested": "in-game",
 "inputs": [{"item": "iron-plate", "per_min": 120}],
 "outputs": [{"item": "construction-robot", "per_min": 5}],
 "power_kw": 1234, "requires": ["construction-robotics"],
 "steps": ["Paste it, then connect the belts."], "expansion": "Where to grow."}
```

`id`, `title`, `stage`, `summary` and `tested` (`in-game`, `calculated` or `no`) are required. Stages are in `stages.json`.
The site works out the preview, size and building list from the string.

## Calculator

`site/calculator.html` works out buildings, belts, power and raw materials for any Space Age item, using only the buildings marked as unlocked.
`site/solver.js` does the maths, and `node tools/test_solver.mjs` checks it. After a game update, refresh `site/calculator.json` with `tools/extract_game_data.py`.

## Run it locally

```sh
python3 tools/build_site.py && python3 -m http.server -d dist
```

Pushing to `main` publishes the site.
