# Goal-down optimiser: where it stands (paused 27 December 2026)

Paused on the user's decision until purple, yellow and the rocket silo are online. Nothing here is published or tested in the game.

| File | Does | State |
|---|---|---|
| `goaldown.py` | Exact machine counts, then a seeded search over the build order, led by what the score says orders waited for | Runs |
| `blocks.py` | Library of blocks with inputs, outputs and rates; lays out small blocks for military, purple and yellow | Builds in about 50 s, blocks not tested in the game |
| `layout.py` | Block positions in columns by simulated annealing | Runs, about 4 s |
| `compose.py`, `beltroute.c` | Producers to consumers, splitters, pipes, then all belts at once | Never finished a whole base |
| `goalbase.py` | Driver for the first whole base | Stopped after about 2 minutes inside `compose()`, before it reported belts to draw |

`blocks.py` needs the newer `planner.py`, `realize.py`, `build.py`, `oil.py`, `bplib.py` and `recipes.json` of the base thread (in the project's shared `scripts/` folder on that date), not the versions on this branch.

## Measured (abstract model: average distances and pieces per machine, no real layout, before the connection check)
- The current base's machines, with the missing part filled in: 2:29. The same base scored from its real blueprints: 3:05. The gap is mostly distance and walking.
- Best plans found: 2:08 with 600 scores per seed and free order settings, 2:15 with 1,500 per seed, steel furnaces allowed and only the 5 standard order settings. Seeds spread from 2:08 to 2:25, so the search has not settled.
- Both plans use 62 to 90 labs and 110 to 190 red and green a minute early on: more than the target needs.

## Next
1. Start with the distance between the mall and the other blocks: `cost()` in `layout.py` weighs it only lightly.
2. Suspected cause of the stall, not confirmed: `bplib.route` searches pipes over the whole map without a direction. Route long pipes another way or keep oil users together.
3. Score plans with the connection check now in `score.py` (`flow.py`), then compare with the mutation program at equal computing time, then test in the game.
