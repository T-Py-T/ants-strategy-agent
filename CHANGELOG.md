# Changelog

## Unreleased

- Added this documentation-only changelog to make project history explicit.
- Latest merged-main tip-cite: `d8eb4a74 #96`.
- This pointer records provenance only; it makes no release, readiness, benchmark,
  or hiring claim.
- Fixed bot commands for paths that contain spaces: `src/tools/playgame.py`
  parses commands with shell rules, the sandbox rewrites backslashes only on
  Windows, and `scripts/benchmark.py` and the helper scripts quote interpreter
  and bot paths.
- CI now runs `pre-commit` and the unit and integration steps through
  `scripts/ci-local.sh`, the same entry point contributors run locally. Every
  hook is an offline local hook.
- Added [`docs/QUICKSTART.md`](docs/QUICKSTART.md) and
  [`docs/DEPENDENCY_UPDATES.md`](docs/DEPENDENCY_UPDATES.md).
- Refreshed [`results/current-evidence-v1/`](results/current-evidence-v1/) at
  commit `31e1bc41`. The previous record named a commit that no longer shares
  history with `main`, and the path-quoting fix changed the benchmark runner's
  hash. The observed result is unchanged: 14 games, 14 draws, and the same
  deterministic result and replay.
- Added `scripts/compare_policies.py` and the
  [`results/policy-comparison-v1/`](results/policy-comparison-v1/) packet: 18
  seat-swapped games of `AdvancedBot` against `InfluenceBot` on three maps and
  three seeds, with `InfluenceBot` at 11 wins, 0 losses, and 7 draws. The
  packet is bounded by those maps, seeds, and a 300-turn cap; it makes no
  general strength claim and does not change the default policy.
- Added `tests/test_evidence_packets.py`, which checks both packets' manifests,
  pinned input hashes, environment records, and deterministic results.
