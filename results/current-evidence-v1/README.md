# Current-SHA deterministic evidence packet

This packet records the exact `current-evidence-v1` workload executed against
commit `31e1bc41c8210f7ce3bd4478d2ed52e4ed8a72c9`.

## Why this packet was refreshed

The previous packet recorded commit `69bc75d6`, which shares no history with
the current `main` branch, so its code revision could no longer be checked out
from `main` ([issue #117](https://github.com/T-Py-T/ants-strategy-agent/issues/117)).
Since then `scripts/benchmark.py` changed: it builds each bot command with
`shlex.join`, so an interpreter or checkout path that contains spaces stays one
word. That fix changed the runner hash pinned in the frozen spec.

The workload itself is unchanged: the same maps, bot under test, opponents,
master seed, games per matchup, and turn cap. Their SHA-256 hashes in the spec
are unchanged; only `code_sha` and `runner_sha256` were updated.

## Result

All 14 games completed without an engine error. Every game was a draw: zero
wins, zero losses, 14 draws. That is the complete observed result, not a claim
that the agent is generally strong or weak. The workload uses one master seed,
two games per matchup, a 200-turn cap, and fixed local opponents.

Two consecutive runs at this commit produced the same deterministic result.
It is also identical to the one retained from the previous packet, and the
final four-player game replays the same game, so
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

From commit `31e1bc41c8210f7ce3bd4478d2ed52e4ed8a72c9`:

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
