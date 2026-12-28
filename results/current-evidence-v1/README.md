# Current-SHA deterministic evidence packet

This packet records the exact `current-evidence-v1` workload executed against
commit `d2b621ce1dabfc45aaca04cff9b3dc57934a6375`.

## Why this packet was refreshed

`src/bots/bot.py`, the bot under test, changed: AdvancedBot no longer reissues
the standing order of an ant that died, which the engine had rejected as "not
player ant". That fix changed the bot hash pinned in the frozen spec.

The workload itself is unchanged: the same maps, opponents, runner, master
seed, games per matchup, and turn cap, with the same SHA-256 hashes in the
spec. Only `code_sha` and the bot under test's hash were updated. The previous
refresh, at commit `31e1bc41`, followed `main` drift and a runner path fix.

## Result

All 14 games completed without an engine error. Every game was a draw: zero
wins, zero losses, 14 draws. That is the complete observed result, not a claim
that the agent is generally strong or weak. The workload uses one master seed,
two games per matchup, a 200-turn cap, and fixed local opponents.

Two consecutive runs at this commit produced the same deterministic result.
It is also identical to the one retained from the previous packet, so the bot
fix changed no recorded result in this workload. The final four-player game
replays the same game, so
[`replay/four-player-final.replay`](replay/four-player-final.replay) is kept
unchanged.

## Artifacts

- [`../../benchmarks/current-evidence-v1.json`](../../benchmarks/current-evidence-v1.json) freezes code, maps, opponents, hashes, seeds, rules, and limitations.
- [`benchmark-raw.json`](benchmark-raw.json) is the benchmark runner's unedited machine-readable output, including non-deterministic wall-clock durations.
- [`deterministic-result.json`](deterministic-result.json) removes only the timing fields `duration_s` and `avg_time` and is the byte-stable result projection used for reproduction checks.
- [`benchmark-summary.md`](benchmark-summary.md) is the runner's human-readable summary, with its generation timestamp trimmed to the date.
- [`replay/four-player-final.replay`](replay/four-player-final.replay) is the final four-player game's portable replay data. The engine writes it without a trailing newline; the retained copy ends with one.
- [`environment.json`](environment.json) records the local toolchain without hostname or absolute paths.
- [`manifest.json`](manifest.json) hashes every other retained artifact, including the frozen spec.

## Reproduce

From commit `d2b621ce1dabfc45aaca04cff9b3dc57934a6375`:

```bash
uv sync --all-extras
uv run python scripts/benchmark.py --quick --seed 42 \
  --log-dir /tmp/ants-current-evidence/logs \
  --output-dir /tmp/ants-current-evidence/summary
```

Compare matchups, seeds, turns, winners, outcomes, player ranks, scores, and
statuses to `deterministic-result.json`. Do not compare wall-clock durations.
The final game's replay is written to `/tmp/ants-current-evidence/logs/0.replay`.

Check the manifest and the pinned input hashes with:

```bash
uv run --all-extras pytest tests/test_evidence_packets.py
```

The local visualizer can load the retained replay with:

```bash
python3 visualizer/visualize_locally.py \
  results/current-evidence-v1/replay/four-player-final.replay --nolaunch
```

The generated HTML is a disposable local rendering and is not retained in this
packet.
