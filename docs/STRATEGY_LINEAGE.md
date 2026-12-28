# Strategy lineage and attribution

This repository separates three algorithmic policies from a future learned
policy track. The separation matters: a runnable historical baseline is useful
evaluation infrastructure, but inherited strategy code is not original project
authorship and a local regression opponent is not automatically equivalent to
the competition winner it references.

## Policy inventory

| Policy | Repository entry point | Lineage | Current role |
| --- | --- | --- | --- |
| `AdvancedBot` | `src/bots/bot.py` | Replaced the initial bot in commit `ec7515f` and was subsequently maintained in this repository | Current default algorithmic policy |
| `InfluenceBot` / `IForOneWelcomeOurNewInsectOverlords` | `src/bots/influence_bot.py` | Historical strategy imported in commit `fd85c05`; its original header credits Tim Whitson | Attributed influence-map baseline, adapted to the current protocol and covered by characterization tests |
| Partial `XathisBot` | `src/bots/xathis_bot.py` | Taylor-authored Python integration that directly adapts structures and methods from the preserved historical Java source | Mixed-provenance regression opponent only; not strategically equivalent to the winner |
| Historical Xathis Java source | `docs/reference/xathis/` | Preserved first-place reference implementation | Fidelity reference; broader executable comparison remains unresolved |

Licensing is documented centrally: [`LICENSING.md`](LICENSING.md) owns the
component boundary, while
[`../THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md) owns exact upstream
revisions and exceptions.

The recovered source depended on tuple-shaped movement helpers, a vision matrix,
and a setup callback that the current bot protocol does not provide. Its adapter
computes the same toroidal vision circle locally, translates tuple calls to the
current helper API, initializes lazily on the first turn, and annotates a copy
of the runtime map so strategy markers cannot corrupt protocol state. Food,
stale-visibility, combat, hill-defense, wave, and order-selection logic remain
the historical algorithm.

## What must be measured before changing the default

`InfluenceBot` is recovered, not crowned. A default-policy decision requires a
frozen comparison across multiple seeds and maps with, at minimum:

1. engine errors and timeouts;
2. wins, losses, draws, and score differential;
3. food gathered and colony growth over time;
4. explored-map coverage over time;
5. ant survival and hill outcomes; and
6. exact code revision, map, opponent revision, seeds, turn cap, and replays.

`make test-influence-vs-current` and `make test-influence-vs-xathis` provide
single-match diagnostics. `make benchmark-influence` provides repeated local
matchups. Results against `src/bots/xathis_bot.py` characterize a partial port,
not the historical leaderboard winner. A claim about matching or beating the
winner requires retained, multi-map, multi-seed results from the preserved Java
bot or a validated faithful port; the existing isolated Java run does not meet
that bar. The README lists the current benchmark results and their limitations.

## Retained comparison: `policy-comparison-v1`

[`../results/policy-comparison-v1/`](../results/policy-comparison-v1/) is the
first retained comparison against the bar above. The matrix is frozen in
[`../benchmarks/policy-comparison-v1.json`](../benchmarks/policy-comparison-v1.json)
and was run by `scripts/compare_policies.py` at commit
`d2b621ce1dabfc45aaca04cff9b3dc57934a6375`:

- maps: `maps/maze/maze_02p_01.map`, `maps/maze/maze_02p_02.map`, and
  `maps/random_walk/random_walk_02p_01.map`;
- seeds 42, 101, and 202, used as both engine and player seed;
- a 300-turn cap with the `playgame.py` default rules; and
- each map and seed played twice with the seats swapped, so each policy
  starts as `player_0` in 9 games and as `player_1` in 9: 18 games in all.

The packet reports all six measurements above. Its observed counts:

| Measurement | `AdvancedBot` | `InfluenceBot` |
| --- | --- | --- |
| Wins, losses, draws | 0, 11, 7 | 11, 0, 7 |
| Mean score differential | -1.56 | +1.56 |
| Engine errors, crashes, timeouts | 0, 0, 0 | 0, 0, 0 |
| Orders rejected by the engine | 0 | 0 |
| Games eliminated | 7 | 0 |
| Own hills lost, opposing hills razed | 6, 0 | 0, 6 |
| Mean peak ants | 10.6 | 65.4 |
| Mean food gathered | 10.7 | 116.8 |
| Mean explored fraction of the map | 16% | 90% |

By map, all 6 games on `maze_02p_01` ended in 1-1 draws at the turn cap.
`InfluenceBot` won 5 of 6 games on `maze_02p_02`, with one draw at the cap,
and all 6 games on `random_walk_02p_01`. Of the 9 seat-swapped pairs,
`InfluenceBot` won both games in 5, won one and drew one in 1, and 3 were
level. No pair was split by seat. Two runs at the same commit produced the same
game records.

The packet was refreshed at this commit after a fix to `AdvancedBot`. The
earlier run, at commit `31e1bc41`, had the same wins, losses, and draws in
every game, but the engine rejected 132 `AdvancedBot` orders as "not player
ant": the bot kept reissuing the standing order of an ant that had died. With
the fix no order was rejected. Turn counts, two `AdvancedBot` scores, and the
growth and survival counts above changed in some games.

What it establishes: on this exact revision, matrix, and rule set,
`InfluenceBot` scored at least as high as `AdvancedBot` in every game, from
both seats. Neither policy had an order rejected, and `InfluenceBot`'s growth,
coverage, and survival counts were higher.

What it does not establish:

- It is not a universal winner claim. Three of the bundled two-player maps,
  three seeds, and one 300-turn horizon bound every number above; on one of the
  three maps neither policy separated within the cap.
- It does not change the default. `AdvancedBot` remains the default policy
  until broader maps (including the multi-hill mazes), games with more than
  two players, the 1000-turn competition horizon, more seeds, and opponents
  beyond these two are measured.
- It says nothing about the historical Xathis winner or the partial
  `XathisBot` port.
- Turn time is wall-clock, so a much slower or heavily loaded machine can turn
  a slow move into a timeout and change a result. Reproduce from the packet
  README before repeating any count.

## Algorithmic baseline versus reinforcement learning

The algorithmic policies are deterministic, inspectable baselines. The future
RL track should remain a separate entry point and artifact family.

The executable historical Xathis Java bot is the fixed competitive benchmark
for this track. It supplies the outcome metric for trained policies; its
presence does not imply a performance claim for the current algorithmic policy.

The RL track should:

- train several model/policy variants from explicit observations, actions, and
  episodic outcomes;
- freeze maps, opponents, seeds, budgets, and scoring before comparison;
- retain checkpoints, configuration, learning curves, raw match results, and
  replays;
- compare learned policies against both algorithmic baselines; and
- promote a model only when held-out results support the claim.

Until that evidence exists, the repository demonstrates a local game-agent
evaluation platform and multiple algorithmic baselines—not a trained RL agent.
