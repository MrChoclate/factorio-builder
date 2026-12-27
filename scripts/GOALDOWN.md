# Goal-down optimiser

Builds a whole base from the goal (60 of each science a minute) instead of changing an existing one at random. A result is a candidate: nothing here replaces the published base.

| Step | File | Does |
|---|---|---|
| 1. Numbers | `goaldown.py` | Exact machine counts and a build order for a base without a layout; a quick estimate, not used by the steps below |
| 2. Blocks | `blocks.py` | Library with inputs, outputs and rates; lays out the small blocks, reuses the published ones |
| 3. Plan | `goalbase.py` | From the science blocks down to plates and ore: one source per consumer, columns of furnaces made to measure |
| 4. Places | `layout.py` | Simulated annealing: short belts, few and short trips from the mall |
| 5. Belts and pipes | `compose.py`, `beltroute.c` | Splitters, pipes, then all belts at once |
| 6. Search | `goalsearch.py` | Many layouts with the real score, then small changes of the best ones; seeded and bounded |
| 7. Proof | `goalgame.py` | Runs a stage in a headless Factorio; `goalmap.py` draws it |

    python3 scripts/goalsearch.py OUT --first 3000 --n 48 --rounds 5 --jobs 4       # 9 minutes, 288 layouts
    python3 scripts/goalgame.py FACTORIO_DIR OUT/3244.pkl 30 40 20 80               # pastes ring, wall and the four stages over each other; minutes per stage
    python3 scripts/goalpublish.py OUT/3244.pkl GAME_LOG                             # writes blueprints/base-*

A finished base is six blueprints on one 32-tile grid: stages 1 to 4 (each contains the ones before it), the ammo ring with its turrets, and the wall.

## What we learned
- A trip to the mall costs as much time as placing many belts. Counting trips per kind of machine, instead of machines, took the score from 3:45 to 3:20.
- The game found what the checker missed: a pipe beside a fluid port that the recipe does not use fills with the wrong fluid (`shut()` in `blocks.py`), and one block made 17 instead of 20 a minute because its lanes were uneven.
- The score does not see that the mall hangs on one belt. In the game its iron lane ran dry, so gears got their own iron belt, whose rest refills the lane for the south row (`makers` in `base.py`).
- The wall costs about 80 minutes when it has to stand before stage 2 starts, and about 20 (with the ring) when it can wait.
- A stage needs 30 to 50 minutes to fill its belts, and the older sciences run slower meanwhile.

## Not in a generated base
Power plant, mines, pumpjacks, modules and beacons. Some intermediates are made in several blocks (circuits, gears). Red chests were replaced by steel chests, because the mall has no advanced circuits.
