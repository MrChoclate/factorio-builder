# Scripted playthrough (work in progress)

`bot.lua` plays a base in the real game from one assembler and one furnace: it crafts, carries, places and researches.
`orders.py` logs the score's build order, `gen.py [player]` writes `plan.json`, `run.py NAME MINUTES PLAN` runs it headless.
The paths still point at `/tmp/gd` and a headless Factorio 2.1 in `/tmp/fac/factorio`.

Assumed speeds: walk 9 tiles/s with a detour factor 1.3, reach 10 tiles, 0.35 s per machine placed, 0.10 s per dragged piece, 2 s to turn the piece in hand, the other placing costs of score.handwork spread over the pieces of a step,
0.5 s per pick-up (plus 0.02 s per item from a belt), 0.35 s per item type put into a machine.
Simplified: mines, power plant and oil wells are paid for and take placing time but do not stand on the map; power needs no poles;
ore for hand feeding is at hand; no biters, no robots.
