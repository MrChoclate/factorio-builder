# Goal-down optimiser

Builds a whole base from the goal (60 of each science a minute) instead of changing an existing one at random. A result is a candidate: only `goalpublish.py` changes the published base.

| Step | File | Does |
|---|---|---|
| 1. Numbers | `goaldown.py` | Exact machine counts and a build order for a base without a layout; a quick estimate, not used by the steps below |
| 2. Blocks | `blocks.py` | Library with inputs, outputs and rates; lays out the small blocks, reuses the published ones |
| 3. Plan | `goalbase.py` | From the science blocks down to plates and ore: one source per consumer, columns of furnaces made to measure |
| 4. Places | `layout.py` | Simulated annealing: short belts, few and short trips from the mall |
| 5. Belts and pipes | `compose.py`, `beltroute.c` | Splitters, pipes, then all belts at once |
| 6. Search | `goalsearch.py` | Many layouts with the real score, then small changes of the best ones; seeded and bounded |
| 7. Proof | `goalgame.py` | Runs the ten stages in a headless Factorio; `goalmap.py` draws the base |
| 8. Steps | `goalsteps.py`, `steps.py` | Cuts the base into 28 building steps with their materials, and scores the time to build them; `playthrough/play.py` lets a scripted player build them in the game |

    python3 scripts/goalsearch.py OUT --first 25000 --n 68 --jobs 4       # 3 minutes; --from OLD/log.jsonl goes on from an earlier search
    python3 scripts/goalgame.py FACTORIO_DIR OUT/80014.pkl 1 15 1 30 15 15 1 35 5 70 > GAME_LOG      # minutes per stage; ring and wall come last
    python3 scripts/goalsteps.py OUT/80014.pkl steps.json && python3 scripts/steps.py steps.json --log
    python3 scripts/goalpublish.py OUT/80014.pkl GAME_LOG "4 h 21 min"               # writes blueprints/base-*

The published base is four books of small steps on one 32-tile grid, the ammo ring with its turrets, and the wall. The blueprint of a step also holds all steps before it, so it is clear where to paste it; its description lists only the new pieces. The first ten steps are the bootstrap (`bootstrap()` in `blocks.py`): burner drills and furnaces, then assemblers fed by hand that make the parts of the mall. The plan assumes that a burner drill may stand anywhere on ore.

## What we learned
- A trip to the mall costs as much time as placing many belts. Counting trips per kind of machine, instead of machines, took the score from 3:45 to 3:20.
- The game found what the checker missed: a pipe beside a fluid port that the recipe does not use fills with the wrong fluid (`shut()` in `blocks.py`), and one block made 17 instead of 20 a minute because its lanes were uneven.
- The score does not see that the mall hangs on one belt. In the game its iron lane ran dry, so gears got their own iron belt, whose rest refills the lane for the south row (`makers` in `base.py`).
- The wall costs about 80 minutes when it has to stand before stage 2 starts, and about 20 (with the ring) when it can wait.
- A stage needs 30 to 50 minutes to fill its belts, and the older sciences run slower meanwhile.

- Nothing flows in a pipe network wider or taller than 320 tiles (`PIPE_SPAN` in `layout.py`). The model did not know, and in the game production died at the purple stage.
- Upgrading smelters in place (`Column` and `upgrade()` in `goalbase.py`: steel furnaces, and red belts above one yellow belt) halves the smelting area: 15 columns instead of 27. The upgrades are building steps of their own, late (`WAIT` in `goalsteps.py`): when they came as soon as a stage needed them, the player waited an hour for red belts and steel furnaces.
- The game replaces old pieces by better ones only with a super forced paste (Ctrl+Shift); a normal or forced paste skips them without a word.
- The mall is so long that it only fits at the east end. Before `layout.py` knew that, nine of ten layouts were useless.
- Play every candidate with `playthrough/play.py` before publishing it. The score does not see an empty lane in the mall, and layouts within 1 % of each other in the score differ by up to 30 minutes in the game.
- Eight inserters of the bootstrap faced the wrong way and pushed gears and inserters onto the mall's iron belts. The production test passed all the same; only the played game showed it. The correction alone saved 50 minutes.
- In the mall, bricks (six furnaces) and steel are what refineries, poles and steel furnaces wait for. Order on the belts matters: with the steel furnace maker last on the steel belt, a run took an hour longer.
- Construction robots for the late steps are not worth it here. Their research ends at 3 h 02 min, and from then on the mall's yellow belts set the pace. With the player's walking and placing cut to 55 % from there, the last piece came 6 minutes earlier, and with it cut to 5 %, 18 minutes earlier. Neither run paid for the roboports.
- An arm moves only 50 pieces a minute and a long one about 70, so the arms and not the assemblers limited the mall: three belt makers stood full while the player waited for belts. Two arms and two chests behind each yellow belt maker, and three arms in front of the makers of belts, undergrounds and fast belts, saved 16 minutes.
- The mall needs chests as big as the biggest step and full belts of iron, or the player waits for it (seen in the scripted game run, not in the score).
- Bigger steps are faster than many small ones once the mall runs, because every step costs a walk. Only the bootstrap gains from tiny steps, since each pair of drill and furnace pays for the next.
- Gears are the bottleneck of the first hour. One more gear assembler, fed by a belt instead of by hand, brings the mall forward by 15 minutes in the score.
- The silo goes last: its concrete takes long, and science does not wait for it.
- Advanced oil needs blue science, so the refineries have to start on basic oil.

## Not in a generated base
Power plant, mines, pumpjacks, modules and beacons. Some intermediates are made in several blocks (circuits, gears). Red chests were replaced by steel chests, because the mall has no advanced circuits.
