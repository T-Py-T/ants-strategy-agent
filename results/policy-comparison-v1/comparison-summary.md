# Policy comparison: policy-comparison-v1

AdvancedBot versus InfluenceBot, seat-swapped, at code revision `d2b621ce1dabfc45aaca04cff9b3dc57934a6375`.
3 maps x 3 seeds x 2 seatings = 18 games, 300-turn cap.

## Outcomes (dimension 2)

| Policy | Games | Wins | Losses | Draws | Errors | Win rate | Mean score diff |
|---|---:|---:|---:|---:|---:|---:|---:|
| AdvancedBot | 18 | 0 | 11 | 7 | 0 | 0% | -1.56 |
| InfluenceBot | 18 | 11 | 0 | 7 | 0 | 61% | +1.56 |

| Policy | Seat | Games | Wins | Losses | Draws | Mean score diff |
|---|---|---:|---:|---:|---:|---:|
| AdvancedBot | player_0 | 9 | 0 | 5 | 4 | -1.33 |
| AdvancedBot | player_1 | 9 | 0 | 6 | 3 | -1.78 |
| InfluenceBot | player_0 | 9 | 6 | 0 | 3 | +1.78 |
| InfluenceBot | player_1 | 9 | 5 | 0 | 4 | +1.33 |

Seat-swapped pairs: InfluenceBot edge: 1, InfluenceBot sweep: 5, level: 3

## Reliability (dimension 1)

| Policy | Engine errors | Crashed | Timeout | Invalid status | Invalid orders | Ignored orders | Stderr lines |
|---|---:|---:|---:|---:|---:|---:|---:|
| AdvancedBot | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| InfluenceBot | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## Growth, coverage, and survival (dimensions 3 to 5)

| Policy | Mean peak ants | Mean final ants | Mean ant-turns | Mean food | Mean explored | Mean ant survival | Hills lost | Hills razed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| AdvancedBot | 10.6111 | 4.0556 | 1863.3333 | 10.6667 | 16% | 41% | 6 | 0 |
| InfluenceBot | 65.4444 | 65.0556 | 7157.7222 | 116.7778 | 90% | 95% | 0 | 6 |

## Games (dimensions 4 and 6)

| Map | Size | Seed | player_0 | player_1 | Turns | Cutoff | Scores | player_0 result |
|---|---|---:|---|---|---:|---|---|---|
| maps/maze/maze_02p_01.map | 60x96 | 42 | AdvancedBot | InfluenceBot | 300 | turn limit reached | 1-1 | draw |
| maps/maze/maze_02p_01.map | 60x96 | 42 | InfluenceBot | AdvancedBot | 300 | turn limit reached | 1-1 | draw |
| maps/maze/maze_02p_01.map | 60x96 | 101 | AdvancedBot | InfluenceBot | 300 | turn limit reached | 1-1 | draw |
| maps/maze/maze_02p_01.map | 60x96 | 101 | InfluenceBot | AdvancedBot | 300 | turn limit reached | 1-1 | draw |
| maps/maze/maze_02p_01.map | 60x96 | 202 | AdvancedBot | InfluenceBot | 300 | turn limit reached | 1-1 | draw |
| maps/maze/maze_02p_01.map | 60x96 | 202 | InfluenceBot | AdvancedBot | 300 | turn limit reached | 1-1 | draw |
| maps/maze/maze_02p_02.map | 72x72 | 42 | AdvancedBot | InfluenceBot | 267 | lone survivor | 1-3 | loss |
| maps/maze/maze_02p_02.map | 72x72 | 42 | InfluenceBot | AdvancedBot | 210 | lone survivor | 3-1 | win |
| maps/maze/maze_02p_02.map | 72x72 | 101 | AdvancedBot | InfluenceBot | 300 | turn limit reached | 1-1 | draw |
| maps/maze/maze_02p_02.map | 72x72 | 101 | InfluenceBot | AdvancedBot | 184 | lone survivor | 3-0 | win |
| maps/maze/maze_02p_02.map | 72x72 | 202 | AdvancedBot | InfluenceBot | 276 | lone survivor | 1-3 | loss |
| maps/maze/maze_02p_02.map | 72x72 | 202 | InfluenceBot | AdvancedBot | 273 | rank stabilized | 3-0 | win |
| maps/random_walk/random_walk_02p_01.map | 64x64 | 42 | AdvancedBot | InfluenceBot | 193 | rank stabilized | 0-3 | loss |
| maps/random_walk/random_walk_02p_01.map | 64x64 | 42 | InfluenceBot | AdvancedBot | 187 | lone survivor | 3-1 | win |
| maps/random_walk/random_walk_02p_01.map | 64x64 | 101 | AdvancedBot | InfluenceBot | 272 | rank stabilized | 0-3 | loss |
| maps/random_walk/random_walk_02p_01.map | 64x64 | 101 | InfluenceBot | AdvancedBot | 209 | lone survivor | 3-0 | win |
| maps/random_walk/random_walk_02p_01.map | 64x64 | 202 | AdvancedBot | InfluenceBot | 210 | lone survivor | 1-3 | loss |
| maps/random_walk/random_walk_02p_01.map | 64x64 | 202 | InfluenceBot | AdvancedBot | 196 | rank stabilized | 3-0 | win |

Cutoff reasons: lone survivor: 7, rank stabilized: 4, turn limit reached: 7

## Limitations

- Each (map, seed) pair is two games; the seed and map counts bound how far any win rate generalizes.
- Turn time is wall-clock (game_rules.turntime ms); a heavily loaded machine can turn a slow move into a timeout and change the result.
- Explored coverage is recomputed offline from ant moves with the engine's vision radius; it counts water squares seen and is not an engine field.
- Food gathered counts food the engine credited to one player; contested food that vanished is credited to nobody.
- Results describe this exact code revision, maps, seeds, and turn cap only.
