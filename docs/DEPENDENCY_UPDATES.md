# Dependency updates

This is the review playbook for dependency updates, including the pull requests
Dependabot opens from [`.github/dependabot.yml`](../.github/dependabot.yml).
Dependabot checks two ecosystems weekly, with at most five open pull requests
each:

| Ecosystem | What it updates |
|-----------|-----------------|
| `pip` | Packages declared in `pyproject.toml` and locked in `uv.lock`. |
| `github-actions` | Action versions pinned by commit in `.github/workflows/`. |

A dependency pull request is reviewed like any other change: it merges only
after the local gate passes, and it refreshes retained evidence only when the
rules below say so.

## 1. Run the local gate

Check out the update branch, sync, and run the same gate every contributor
runs:

```bash
uv sync --all-extras
uv run --all-extras pre-commit run --all-files
make pytest
uv run make test
```

[`scripts/ci-local.sh`](../scripts/ci-local.sh) runs the same steps as hosted
CI and can stand in for these commands:
`RUN_INTEGRATION=1 ./scripts/ci-local.sh` runs the hooks, the unit tests, and
the integration game. Run the
gate locally even when hosted GitHub Actions also runs: hosted runs can be
unavailable, for example when account billing holds them, and a green hosted
check does not replace the local gate.

## 2. Decide whether to run the quick benchmark

Run the quick benchmark when the update could change how a game executes or
how the benchmark runner reports it:

```bash
make benchmark-quick SEED=42
```

Run it for any change in the second row of the table below. It is optional for
a change in the first row, and useful when a reviewer is unsure which row
applies.

## 3. Decide whether the evidence packets must be refreshed

| Kind of change | Examples | Packet refresh |
|----------------|----------|----------------|
| Development or CI only | GitHub Actions pins; `pytest`, `pytest-cov`, `pre-commit`; the `analysis` extras (`pandas`, `numpy`, `matplotlib`, `seaborn`, `scipy`) when they only feed tests and offline analysis | Not required. The gate must pass and the manifest check below must still pass. |
| Runtime, Python floor, engine, or runner | `colorama`; the `requires-python` floor or the `Dockerfile` base image; anything under `src/` or `maps/`; `scripts/benchmark.py` or `scripts/compare_policies.py` | Re-run the frozen workloads. Refresh the packet when a manifest hash or a deterministic result changes. |

### Manifest check

The retained packet's `manifest.json` hashes every artifact, and the frozen
workload in `benchmarks/current-evidence-v1.json` hashes the runner, the bot
under test, the opponents, and the maps. This check confirms both still match:

```bash
uv run python - <<'EOF'
import hashlib, json, pathlib

def sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()

manifest = json.loads(pathlib.Path("results/current-evidence-v1/manifest.json").read_text())
spec = json.loads(pathlib.Path("benchmarks/current-evidence-v1.json").read_text())
pinned = [(a["path"], a["sha256"]) for a in manifest["artifacts"]]
pinned.append(("scripts/benchmark.py", spec["runner_sha256"]))
pinned.append((spec["bot_under_test"]["path"], spec["bot_under_test"]["sha256"]))
pinned += [(o["path"], o["sha256"]) for o in spec["opponents"]]
pinned += [(m["path"], m["sha256"]) for m in spec["maps"]]
changed = [path for path, digest in pinned if sha(path) != digest]
print("hashes match" if not changed else f"hashes changed: {changed}")
EOF
```

A development or CI update that makes this check report changed hashes is not
development-only: treat it as a runtime change.

The unit suite runs the same check for every retained packet, including
`results/policy-comparison-v1/` and its spec, in
[`tests/test_evidence_packets.py`](../tests/test_evidence_packets.py):

```bash
uv run --all-extras pytest tests/test_evidence_packets.py
```

### Re-running a frozen workload

For a runtime, Python-floor, engine, or runner change, re-run the frozen
workload as its packet README describes, writing output outside the
repository:

```bash
uv run python scripts/benchmark.py --quick --seed 42 \
  --log-dir "$TMPDIR/ants-evidence/logs" \
  --output-dir "$TMPDIR/ants-evidence/summary"
```

Then compare the new `summary_*.json` with the retained
`deterministic-result.json`, ignoring only the wall-clock fields `duration_s`
and `avg_time`. Matchups, seeds, turns, winners, outcomes, ranks, scores, and
statuses must be identical.

- If the hashes and the deterministic result are unchanged, the packet stays as
  it is. Say so in the pull request.
- If either changed, refresh the packet in the same pull request or in one that
  merges first: update the frozen spec, raw and deterministic results, summary,
  replay, environment record, and `manifest.json`, and state why the refresh
  happened. Report only the observed outcomes.

The same rule applies to any other retained packet under `results/`: re-run the
workload its own README names.

## 4. Merge

A dependency pull request is ready when:

- the local gate passes on the update branch;
- the quick benchmark ran, if the change is in the runtime row;
- the manifest check passes, or the packet was refreshed with the reason
  stated; and
- the pull request names which row of the table applied.

The status of the dependency-update automation is tracked in
[`ROADMAP.md`](../ROADMAP.md). For setup and the general validation gate, see
[`CONTRIBUTING.md`](../CONTRIBUTING.md).
