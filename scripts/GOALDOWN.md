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

    python3 scripts/goalsearch.py OUT --first 2000 --n 40 --rounds 3 --jobs 3       # 3.5 minutes, 160 layouts
    python3 scripts/goalgame.py FACTORIO_DIR OUT/2125.pkl 3 80                      # 80 minutes of game in about 4

## What we learned
- A trip to the mall costs as much time as placing many belts. Counting trips per kind of machine, instead of machines, took the score from 3:45 to 3:20.
- The game found what the checker missed: a pipe beside a fluid port that the recipe does not use fills with the wrong fluid (`shut()` in `blocks.py`), and one block made 17 instead of 20 a minute because its lanes were uneven.
- A long base needs about 50 minutes to fill its belts; measure after that.

## Not in a generated base
Power plant, mining, defence and ammo belt, robots, rocket silo, modules and beacons. Some intermediates are made in several blocks (circuits, gears).
