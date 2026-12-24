# Quickstart

This is the shortest inspectable path through the project: install it, run the
unit tests, play one real game, and open the retained four-player replay. On a
machine that already has [`uv`](https://docs.astral.sh/uv/) installed, the
whole path takes a few minutes and needs no network access after the install.

## 1. Clone and install

```bash
git clone https://github.com/T-Py-T/ants-strategy-agent.git
cd ants-strategy-agent
uv sync --all-extras
```

`uv sync --all-extras` creates `.venv/` with the runtime dependency and the
`test`, `analysis`, and `dev` extras declared in `pyproject.toml`.

## 2. Run the unit tests

```bash
make pytest
```

The suite covers the engine parser, the bots, the benchmark parser, the
visualizer replay loader, and documentation consistency checks.

## 3. Play one real game

```bash
uv run make test
```

This plays a 30-turn, two-player game on a fixed seed through the local engine.
`uv run` puts the project environment on `PATH`, so the Makefile's `python3`
calls use the synced interpreter. The game log and replay are written to
`game_logs/`, which is ignored by Git.

## 4. Open the retained replay

Render the retained four-player replay without opening a browser:

```bash
uv run python visualizer/visualize_locally.py \
  results/current-evidence-v1/replay/four-player-final.replay --nolaunch
```

The visualizer writes `results/current-evidence-v1/replay/replay.html` beside
the replay. To render it and open it in the default browser in one step:

```bash
make visualize-evidence
```

The generated HTML is a disposable local rendering, not part of the evidence
packet. Delete `results/current-evidence-v1/replay/replay.html` when you are
done so it is not committed.

## Where to look next

| Destination | What it holds |
|-------------|---------------|
| [`results/current-evidence-v1/`](../results/current-evidence-v1/) | Retained quick benchmark packet: frozen workload, raw and deterministic results, replay, and hash manifest. |
| [`results/policy-comparison-v1/`](../results/policy-comparison-v1/) | Multi-seed, seat-swapped AdvancedBot versus InfluenceBot comparison packet ([issue #120](https://github.com/T-Py-T/ants-strategy-agent/issues/120)); [`docs/STRATEGY_LINEAGE.md`](STRATEGY_LINEAGE.md#retained-comparison-policy-comparison-v1) states what it does and does not establish. |
| [`docs/STRATEGY_LINEAGE.md`](STRATEGY_LINEAGE.md) | Policy inventory and attribution, and what must be measured before the default policy changes. |
| [`docs/OPEN_PROBLEMS.md`](OPEN_PROBLEMS.md) | Scoped open and held work, with the evidence that would close each item. |
| [`docs/DEPENDENCY_UPDATES.md`](DEPENDENCY_UPDATES.md) | How dependency and Dependabot updates are reviewed, and when evidence packets must be refreshed. |
| [`CONTRIBUTING.md`](../CONTRIBUTING.md) | Setup, the local validation gate, and pull request expectations. |

## What this path does and does not show

- The quick packet in `results/current-evidence-v1/` recorded 14 games, all
  draws. It is a deterministic smoke and evidence sample on one master seed,
  two maps, a 200-turn cap, and fixed local opponents. It is not a proof of
  general playing strength in either direction.
- `make test` checks that a real game runs end to end. Its outcome is a
  diagnostic, not a score.
- This guide reports no scores beyond what the retained packets already hold.
  A new result belongs in a new or refreshed packet with its manifest, not in
  prose.
