# Goal-down optimiser

Builds a whole base from the goal (60 of each science a minute) instead of changing an existing one at random. A result is a candidate: only `goalpublish.py` changes the published base.

| Step | File | Does |
|---|---|---|
| 1. Numbers | `goaldown.py` | Exact machine counts and a build order for a base without a layout; a quick estimate, not used by the steps below |
| 2. Blocks | `blocks.py`, `mall.py`, `mallsearch.py`, `mallgen.py` | `mallsearch.py` arranges the first mall (`plan-mall.json`), `mallgen.py` lists what the second mall makes and lets `planner.py` arrange it. Library with inputs, outputs and rates; lays out the small blocks, reuses the published ones |
| 3. Plan | `goalbase.py` | From the science blocks down to plates and ore: one source per consumer, columns of furnaces made to measure |
| 4. Places | `layout.py` | Simulated annealing: short belts, few and short trips from the mall |
| 5. Belts and pipes | `compose.py`, `beltroute.c` | Splitters, pipes, then all belts at once |
| 6. Search | `goalsearch.py` | Many layouts, each with its pieces, belt crossings, ground and estimated time; seeded and bounded |
| 6b. Is a change better? | `bench.py` | Builds the same 8 layouts after every change of the generator and prints the means, in 45 seconds |
| 6c. Order of building | `schedule.py` | For one layout: moves parts between steps of the same stage and keeps what makes the estimate better; four minutes for 45 rounds |
| 6d. Roboports | `robotnet.py` | Adds roboports to a finished base on free ground and turns the mall's chests into provider chests; moves nothing |
| 6e. Underground trunks | `tunnel.py` | Replaces long straight belts of the steps after the robots by pairs of underground belts: 3,600 fewer pieces |
| 6e. Circuit mall | `loopmall.py` (`automall.py`) | Takes the second mall out of a finished base and puts six recipe-switching assemblers around a loop of belt in its place, with one mixed belt from the materials: `loopmall.py IN.pkl OUT.pkl` adds the roboports and the mall |
| 7. Check | `verify.py` | In five seconds: does every machine of every stage get its inputs, its power and an exit for its product |
| 8. Proof | `goalgame.py` | Runs the ten stages in a headless Factorio; `goalmap.py` draws the base |
| 9. Steps | `goalsteps.py`, `steps.py` | Cuts the base into 30 building steps with their materials, and scores the time to build them; `playthrough/play.py` lets a scripted player build them in the game |

    python3 scripts/goalsearch.py OUT --first 135 --n 14                     # about 10 minutes on 4 cores; needs networkx
    python3 scripts/verify.py OUT/188.pkl                                   # must end with "faults: 0"
    python3 scripts/goalsteps.py OUT/188.pkl steps.json && python3 scripts/steps.py steps.json      # estimated times
    python3 scripts/goalpublish.py OUT/188.pkl - "4 h 12 min" "4 h 30 min"  # writes blueprints/base-*; the times come from full games

Do not play the whole base for every change. Compare layouts with the estimate (it said 4 h 55 min for a base that took 4 h 45 min in the game), check them with `verify.py`, and use the game only for one block or a few steps when the script cannot settle a question:

    python3 scripts/goalgame.py FACTORIO_DIR OUT/188.pkl 1 15 1 20 10 25 15 30 180 1 1 > GAME_LOG      # full production test; give GAME_LOG instead of - to goalpublish.py
    python3 scripts/playthrough/play.py FACTORIO_DIR steps.json 95 --out PLAY --last 14                # the first 14 steps, 95 minutes of play

The published base is six books of small steps on one 32-tile grid, the ammo ring with its turrets, and the wall. The blueprint of a step also holds all steps before it, so it is clear where to paste it; its description lists only the new pieces. The first ten steps are the bootstrap (`bootstrap()` in `blocks.py`): burner drills and furnaces, then assemblers fed by hand that make the parts of the mall. The plan assumes that a burner drill may stand anywhere on ore.

The published base is layout 188 (`bench.py --seeds 188 --keep OUT`) with the building order of `schedule.py`, then `robotnet.py`, `loopmall.py` and `tunnel.py`: roboports right after the robots site (nine first, nine two steps later) and a circuit mall. Its plan also uses `first modules`, `boost`, `quick`, `last` and `yellow first` (see `cut()` in `goalsteps.py`). The bootstrap comes from `boot` and `loose` in the plan. The scripted player has the last piece at 4 h 12 min, and all six sciences at 60 a minute at about 4 h 30 min. The estimate says 5 h 8 min: it knows nothing of the second loose assembler. The same game run again gives exactly the same times, but a change that should not matter (the second loose assembler one step later) moves the end by 6 minutes, so a gain below that proves little. The versions before needed 4 h 16 min, 4 h 20 min, 4 h 24 min, 4 h 27 min to 4 h 31 min, the ones before that 4 h 42 min and 5 h 27 min. Compare times only between runs of the same version of the estimate: it was made slower twice to fit the game.

The score of handwork (`handwork()` in `score.py`): 2 seconds for each turn of a piece, a new aim for each row of inserters that is not beside the last one, less time for a machine that touches an equal one in line, more for one that is out of line, and one drag for a straight belt. Ore, coal, stone, water and oil count as supplied where a belt or pipe for them starts.

## The plan of the base
- One site per product. Only smelters, and green circuits, stand at more than one place, because one red belt cannot carry them. Parts such as cable, gears and pipes are made beside their users, because they need more belt than what they become.
- Sites that must run before purple science start with assembler 2. A late step turns them into assembler 3 with modules and beacons on the same spot; the workshop makes these.
- Ore for purple and yellow science comes in from the east. Which smelter feeds which site is chosen with a planarity test (`tangle()` in `goalbase.py`): the belts between sites form a graph, and the fewest links that have to go before it can be drawn flat is a floor for the crossings.
- All ammo comes from the military site. Its belt passes the science first and the rest goes to the ring. The filter of one inserter decides between yellow and red ammo for the ring.

- The bootstrap stands outside the ammo ring beside the ore. No belt leaves it: the player collects what it makes and builds the first smelters (`FIRST` in `goalbase.py`) and the mall with it.
- All smelting stands in two lines, one at each edge. Steel columns stand in the line too: a belt below the column brings their plates to the side where the others get ore (`smelter_block()`). The east line serves purple, yellow and the silo. The mall gets its bricks from the line as well.
- Walls are made and stored at the military site, at the end of the wall belt, so science takes them first.
- A site is split only when one item in or out needs more than a red belt (1,800 a minute): smelters, steel, and green circuits (1,875 copper). The second circuit site and the second row of advanced circuits come after robots.
- The mall (`mall.py`): machines in rows with a shared pair of belts on each side, one input lane per material, so that few belts serve many machines. The makers of parts stand in the middle, and the makers of belts last, because they use the most.

- The base uses small poles only. Wood comes from a chest in the mall that the player fills.
- The makers of belts, inserters and labs stand beside red and green science (`hub.py`), which needs the same parts. Science stands first on every belt and the makers take what is left. The first mall (`mall.py`) makes the rest. Both get iron belts of their own (`Column.mine` in `goalbase.py`) until red belts exist.
- Yellow science starts with assembler 2 and gets assembler 3 with modules one step later, because the wait for 19 of them was 50 minutes.
- The second mall stands last (stage 10) and makes every building that needs no space science and that no other site makes. The base runs without it. It is a circuit: a constant combinator holds the wanted amounts, a latch looks every six seconds at what is missing, and each assembler gets the first missing item of its own list as recipe. Requester chests would be simpler, but they need space science.
- Inserters of one type and direction stand side by side where the machines allow it (`group_arms()` in `bplib.py`).

## How to work on it
1. Find what costs the most time (`steps.py --log`), change one thing, run `bench.py`. Drop a change that does not gain within a quarter of an hour of work.
2. `schedule.py` on the best layout.
3. `playthrough/play.py ... 160 --last 16` builds the first two hours in the game in three minutes. Do this after every change of the bootstrap or the mall: the estimate said that three of four bootstraps were good, and the game showed 10 to 40 minutes of waiting for one starved part.
4. Read the list below before a round: that robots do not speed up the science steps was already in it, and was tried again.
5. The log line `not even in the mall` of the scripted player names the parts that a step really waits for.

## What we learned
- The mall's pipe makers stand last on the iron belt and get nothing in the first two hours. A pipe maker in the bootstrap ended a wait of ten minutes for three pipes.
- Gears hold up the bootstrap: more makers of drills and splitters took them away from everything else and cost 40 minutes, two more gear makers saved 15.
- The first smelters stand at the bottom of the west line, beside the mall (`upend()` in `layout.py`), so the first belts are short.
- Water for the power plant comes from the south: the pipe from the east needed 190 pipes before the first real machine ran.
- The estimate jumped by 25 minutes between nearly equal layouts, because the spare first assembler helped either with cable or with nothing. It now helps the machine that would finish last (`by_hand()` in `score.py`), and good layouts differ by a few minutes only.
- Steps of up to 3,300 pieces are about 20 minutes faster than steps of up to 2,500, because fewer steps wait for a full set of materials.
- Layouts with four columns fail with the second mall, because their pipes get too long.
- In the mall the arms limit most makers, not the machines. One drill maker with fast arms on the near belts makes as many as two with slow long arms (a double maker is worth it only for yellow belts, red belts, pipes and steel furnaces). Without that, the estimate rose from 4 h 13 to 5 h 9 min.
- The mall was short of green circuits because of copper: 100 a minute feed 65 circuits, and the busiest step needs 121.
- Ground until robots is mostly the sites themselves (74 %); belts between sites are 20 %, pipes and poles 6 %. Tighter gaps and more weight on that ground (`small` in `goalsearch.py`) gave 33,000 to 32,000 tiles instead of 35,000, but with 25 to 45 % more crossings until robots and up to 10 minutes more. A gap under 8 tiles between columns fails. The room left is inside the oil, circuit and military sites, which keep space free for machines of later stages.
- Why a compact mall is better: the old one had 18 belts per machine and its chests were 123 tiles apart. The first compact one made the same with 1,093 pieces instead of 1,490, and in the game with 80 % more value a minute after 40 minutes. In the first 11 minutes it makes a little less.
- Modules, beacons and steel furnaces take the shops half an hour. The steps that need them come after yellow science is placed, so the player builds meanwhile: 45 minutes less in the game.
- A belt full of yellow ammo does not block red ammo: turrets take what comes once they are empty. With 190 firing turrets none ran dry in two hours after the switch.
- Four silo beacons without power cost 40 % of the rockets, and nothing complained. `dark()` in `goalgame.py` now checks every machine before a game starts.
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
- Construction robots pay as soon as the player's hands are the limit. With the first mall of layout 188 that is after the first hour: walking, turning and placing took 18,000 of 21,600 seconds, waiting 1,200, nearly all of it at the start. Eighteen roboports and 150 robots right after the robots site cut 53 minutes in the game. With an older, slower mall the same thing brought nothing. 50 robots place about 37 pieces a minute 112 tiles from the mall (measured with real robots; the estimate says 33).
- Robots build in any order. Where they placed belt joints, one item filled both lanes and military science stood still. The player places those joints (`mk2` in `play.py`).
- Improvement loop: read the player's seconds in `RATE` lines of a played game (waiting, taking, walking, feeding, placing, turning), take the largest entry, change one thing that removes pieces or ways, test that block alone in the game (about a minute), and play the whole base only after that.
- A loop of mixed belt jams when parts of old recipes fill it. What keeps it going: each cell has its own list of items, so finishing one item does not change the recipes of the others; what waits to join the loop counts as on the loop; an arm takes everything above the wanted amount back into the chest; the arms that fill the mixed belt stop at a limit per item. Coal or stone that shares a belt with ore is no good source: the lane is empty where the furnaces do not take it.
- After robots the game takes 1.5 times as long as the estimate, because steps wait for the mall. Tried on layouts 138 and 142, each in a full game: better furnaces for the first steel smelter right after blue science, 600 instead of 300 iron a minute, three makers of steel furnaces, two of electric drills. Each removed one shortage (steel furnaces, inserters, pipes to ground) and showed the next (assembling machine 2, red belts). Robots came about 10 minutes earlier, yellow science did not. Two full games of nearly equal bases differ by about 10 minutes, so smaller gains cannot be seen.
- Order of building matters, also for a person. An inserter that stands before its machine takes any item from the belt and stays stuck with it. A belt that joins from the side before the belt behind the joint lies there turns the joint into a bend: one item fills both lanes and the other never gets through (`mk` in `play.py`). The same happens where two belts meet head on. `stubs()` in `goalbase.py` puts one belt behind such a place; where there is no room, the joint itself has to come last. Military science and one copper cable maker were dead in some games because of it.
- Many differences between nearly equal games came from the scripted player: 20 science packs at once in the only assembler while one lab was missing (15 minutes), and feeding science by hand while the belts for the next step lay ready in a chest further away (25 to 50 minutes). With both fixed, three layouts agree within 8 minutes. Compare bases only with the same player.
- Two of nine refineries were never connected to the petroleum pipe, because the row ran underground where they join it. The checker did not see it; the game showed one refinery with full output at every check. `oil_one()` now tests every refinery. Speed modules make nine refineries drink up to 343 crude a second, so the plan has 34 pumpjacks instead of 18. Before that, yellow science stood at 20 to 40 a minute in some games.
- Coal for grenades came three steps after the iron on the other lane of the same belt, so iron filled both lanes and military science never ran. Where a joint has no room for a belt behind it, `finish()` puts the last belt of both sides into the step of the joint.
- Status numbers in the log: 1 works, 31 lacks an ingredient, 32 full output. `NEVER` lists machines that have not made anything and what their inserters see.
- Giving the last branch of the mall's iron belt priority starved the inserters and cost over an hour.
- An arm moves only 50 pieces a minute and a long one about 70, so the arms and not the assemblers limited the mall: three belt makers stood full while the player waited for belts. Two arms and two chests behind each yellow belt maker, and three arms in front of the makers of belts, undergrounds and fast belts, saved 16 minutes.
- One silo makes a rocket a minute: the parts for the next rocket are made while the last one takes off. Measured with four productivity modules: 149 seconds a rocket without beacons, 60 with four beacons (two speed modules each), 52 with six.
- The last stage (`ROCKET` in `goalbase.py`) stands east of the other columns and has smelters of its own. When its smelting was mixed into the earlier columns, the sciences came later.
- The power plant (`plant()` in `blocks.py`, `energize()` in `goalbase.py`) is built in the steps that need it. Machines take 47 % of their full power up to the silo and 70 % with everything running; drills take all of theirs.
- The bootstrap needs free ground for the first assembler and furnace (`room` in `bootstrap()`). When belts ran there, the player stood 50 tiles away and lost 29 minutes by step 12.
- The silo step waits long for its 200 processing units, so it is the very last step.
- Purple science takes every productivity module from the belt, and the player waited an hour for four of them. A chest beside one module maker (`module_chest()`) keeps enough, and the step then waits for nothing.
- Test the last stage for three hours, not one. The first version made a rocket a minute until its belts were empty, then fell to 0.65: each fuel site has one plant for cracking light oil, which is too few, so light oil backed up, the refineries ran at 71 % and petroleum gas ran short. Productivity modules in the solid fuel plants did not help. Three speed modules in each of the four crackers did: 0.97 rockets a minute in the staged test and 1.05 when everything is pasted at once, both steady for more than an hour.
- Machines whose modules come later (`late()` in `goalsteps.py`) stand without them first; pasting the later step adds the modules.
- Layout 94047 in the game: all science sites at 4 h 21 min, last piece at 5 h 30 min, power plant included. Layout 719, with one site per product: 4 h 18 min and 4 h 45 min.
- Small differences of the estimate (ten minutes or less) are noise: taking turning away made it later. For a base with robots the games decide: three at a time, twelve minutes. Compare times only with the same scripted player.
- The player who finishes every spot before moving on turns 2,500 times. Counting a turn as two seconds and a step beyond reach four times its walking time puts what faces the same way down over a larger area first: 4,300 s of turning became 920 s, the walking stayed the same, and the last piece came 21 minutes earlier on one base but only 2 on the one before it, where modules held up the end. `schedule.py --from 6` leaves the order before the robots alone, because the mall starves when it changes.
- The labs stood idle for 40 minutes: automation 3 (500 purple packs) was in front of the silo's technologies, which need no purple science. The player now researches what the labs can work on at once.
- Advanced circuits hold up everything between the robots and the end: 600 speed modules (five each), blue and purple science. Before the upgrade their 28 makers give 210 a minute. What helped, each in a full game: the module workshop in the first step after the robots site, 56 speed modules for these makers while they are still assemblers 2 (`first modules` in the plan), and their fast assemblers before all others (`quick`). More machines of this site before the robots made the robots 20 minutes later.
- Coal for a smelter column comes through the columns between it and the coal belt. Copper column 2 stood cold for 30 minutes because the brick column beside it came three steps later; nobody saw it, since the estimate looked at ore only. `lit()` in `goalsteps.py` keeps the order now, and `steps.py` counts a smelter only once its coal arrives. To find such things, compare how much was made per five minutes (`MADE`, `SMELT` in the game log) with what stands.
- Yellow science takes every electric engine, and the silo then waits for its 200. `last` in the plan builds yellow science right after the silo; built just before it, the silo waited up to 40 minutes in one game and not at all in the next.
- Tried and dropped: workshop, second green circuits and copper before the robots (an hour later), five instead of nine roboports first (4 h 46 instead of 4 h 42).
- The first three hours, in short games of 15 to 21 steps (`--last`, two minutes each): the blue stage waited 14 minutes for 600 red belts that nothing needs before the robots, so it starts with yellow belts and stone furnaces (`yellow first`, `SLOW` in `goalsteps.py`) and robots bring the fast ones. The first mall is a step of its own before red and green science. The blue stage and the last smelters are split, so that the player places one part while the mall makes the next. Placing science and labs before the large smelters was slower.
- One loose assembler made all chests, splitters, poles, undergrounds and drills one after the other until the mall ran. A second one (`LOOSE` in `play.py`, the step that brings it) gains 8 to 15 minutes, a third one nothing.
- The scripted player chose errands by distance and left the last chest of the step in hand for ten minutes; `PRI` in `play.py` now weighs the step first. It also fed 30 labs by hand although their belts ran.
- The bootstrap again, in games of 50 minutes that take 45 seconds: the first step waited four minutes for eight drills, so the first column stands alone (`boot` in the plan gives pieces of the bootstrap another step, `loose` the burner drills per step). All 44 poles of the bootstrap came with the first lab; now a pole comes with its machine. The player made poles and pipes before the ten packs for automation; packs come first now (`EARLY` in `play.py`) and the lab starts with two of them. Tried without gain: assemblers before more iron, the five assemblers in two steps, more iron in two steps, the second iron belt in two steps.
- Nine roboports before the workshop and the steel smelters (`at`: 0) instead of after them: ten minutes later, because nothing else is placed while their parts are made.
- `slowarms.py LAYOUT.pkl` lists the machines that their own inserters hold back, and `quicken()` gives them fast ones: a roboport took 107 seconds because one slow inserter fed its gear maker. In the first mall fast inserters cost more than they bring, so only from stage 2 on.
- The silo waited 13 minutes for 200 electric engines: blue science, its engines and the mall share the first steel smelter, and the last engine makers got no steel. Its furnaces are now upgraded before the large smelters (`robots.steel`: a stage, or the name of the step before it).
- Consumers that hang on one belt through splitters in a row get a half, a quarter, an eighth. Blue science was the third on the first steel belt, after the mall and the red ammo makers. An output priority for it saves 4 to 5 minutes and costs nothing in a blueprint. Red ammo last as well is 4 minutes faster to the last piece, but leaves military science at zero for half an hour.
- The silo's machine goes on with spare silos and holds the processing units of two of them, so yellow science crept at 37 a minute for 40 minutes. The splitter before it now serves yellow science first.
- The second hundred of robots comes with the second nine roboports instead of the step before (`robots.more`: [0, 100]): 4 minutes, because that step waited for robots only. Tried on top without gain: the second circuit site placed by robots (3 to 5 minutes later), and a mall stock of 1,700 red belts with or without faster inserters at their makers (3 to 7 minutes later, they take the iron of everything else).
- Robot speed 2 as soon as it can be researched saves 3 to 4 minutes (`robots.speed`: [1, 3]). Tried without gain: 300 robots, the second circuit site placed by robots, no packs carried to labs that have a belt (`LEAN`).
- `PROBE=recipe` makes the player log the machines of one recipe every five minutes, with what they hold and what the belt before them carries.
- The mall needs chests as big as the biggest step and full belts of iron, or the player waits for it (seen in the scripted game run, not in the score).
- Bigger steps are faster than many small ones once the mall runs, because every step costs a walk. Only the bootstrap gains from tiny steps, since each pair of drill and furnace pays for the next.
- Gears are the bottleneck of the first hour. One more gear assembler, fed by a belt instead of by hand, brings the mall forward by 15 minutes in the score.
- The silo goes last: its concrete takes long, and science does not wait for it.
- Advanced oil needs blue science, so the refineries have to start on basic oil.

## Not in a generated base
Mines, pumpjacks and the two offshore pumps. Red chests were replaced by steel chests, because the mall has no advanced circuits.
