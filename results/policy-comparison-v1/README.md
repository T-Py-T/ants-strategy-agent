# Policy comparison packet: policy-comparison-v1

This packet records a frozen, seat-swapped comparison of AdvancedBot and InfluenceBot at commit `d2b621ce1dabfc45aaca04cff9b3dc57934a6375`.

## Result

18 games, 0 engine errors. From AdvancedBot's side: 0 wins, 11 losses, 7 draws, mean score differential -1.56. This is the complete observed result for this workload, not a general strength claim.

## Artifacts

- [`../../benchmarks/policy-comparison-v1.json`](../../benchmarks/policy-comparison-v1.json) freezes code, maps, bots, hashes, seeds, rules, and limitations.
- [`comparison-raw.json`](comparison-raw.json) is the runner's full output, including wall-clock durations and captured bot stderr.
- [`deterministic-result.json`](deterministic-result.json) removes only `duration_s` and `stderr_excerpt`; compare it byte for byte when reproducing.
- [`comparison-summary.md`](comparison-summary.md) summarizes outcomes, reliability, growth, coverage, and survival.
- [`replay/representative.replay`](replay/representative.replay) is the replay of the first game: `maps/maze/maze_02p_01.map`, seed 42, AdvancedBot as player_0.
- [`environment.json`](environment.json) records the toolchain without hostname or local paths.
- [`manifest.json`](manifest.json) hashes every other file here and the spec.

## Reproduce

From commit `d2b621ce1dabfc45aaca04cff9b3dc57934a6375`:

```bash
uv sync --all-extras
uv run python scripts/compare_policies.py --benchmark-id policy-comparison-v1 --maps maps/maze/maze_02p_01.map maps/maze/maze_02p_02.map maps/random_walk/random_walk_02p_01.map --seeds 42,101,202 --turns 300
```

Check the packet hashes with the same command plus `--verify`.
