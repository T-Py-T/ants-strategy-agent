# Contributing

The repository is optimized for reproducible local work and one hosted merge
gate per pull request. A useful contribution leaves a reviewer able to follow
the problem, the change, the validation, and the limits of the evidence.

New to the project? [`docs/QUICKSTART.md`](docs/QUICKSTART.md) walks through
install, tests, one real game, and the retained replay in a few minutes.

## Set up

```bash
git clone https://github.com/T-Py-T/ants-strategy-agent.git
cd ants-strategy-agent
uv sync --all-extras
uv run --all-extras pre-commit install
```

Use a focused branch name that describes the change. Do not commit generated
files from `game_logs/`, local environments, credentials, or editor settings.

Before choosing a larger piece of work, check the
[`OPEN_PROBLEMS.md`](docs/OPEN_PROBLEMS.md) inventory. It records scoped open
and held work, including what evidence would close an item.

## Validate locally

Run the local gate before opening or updating a pull request:

```bash
uv run --all-extras pre-commit run --all-files
make pytest
uv run make test
```

`pre-commit` is enforced in two places: locally, through the installed hook and
[`scripts/ci-local.sh`](scripts/ci-local.sh), and in CI whenever GitHub Actions
runs for a pull request. CI calls the same script, so
`RUN_INTEGRATION=1 ./scripts/ci-local.sh` reproduces the hosted hooks, unit
tests, and integration game locally. Hosted Actions runs can be held by
account billing, so a pull request may arrive without hosted results. The local
gate is therefore mandatory: run it and report its result in the pull request
rather than relying on hosted checks.

Changes to benchmark behavior should also run the smallest relevant named
match or benchmark target. Record the code revision, map, opponents, seeds,
turn cap, raw results, and limitations with any result presented as evidence.
Use the [open-problems evidence guidance](docs/OPEN_PROBLEMS.md) when a result
addresses or reduces an inventory item.

GitHub Actions is the hosted merge gate for pull requests targeting `main`.
Routine branch pushes should not be used as a test runner.

Dependency and Dependabot updates follow
[`docs/DEPENDENCY_UPDATES.md`](docs/DEPENDENCY_UPDATES.md), which says when to
run the quick benchmark and when a retained evidence packet must be refreshed.

## Pull requests

- Report security vulnerabilities privately per [SECURITY.md](SECURITY.md);
  do not open a public issue for them.
- Keep one concern per pull request.
- Explain the bounded problem, the behavior being changed, and link its
  implementation and evidence.
- Add or update tests for executable behavior.
- Preserve historical bot behavior unless the change explicitly creates a new
  policy or fixes a demonstrated compatibility defect.
- Keep performance and win-rate claims narrower than the retained evaluation
  supports.
- State important trade-offs, limitations, and follow-up work; link follow-up
  work to the relevant entry in [`OPEN_PROBLEMS.md`](docs/OPEN_PROBLEMS.md).

## Make the work easy to review

Make the path inspectable rather than relying on a headline claim:

1. State the problem and the scope of the proposed change.
2. Point to the relevant implementation and explain the key design choice.
3. Show the exact validation command and the retained result or replay when
   the change affects match behavior.
4. Call out what was not tested, what the evidence does not establish, and
   what remains open.

This keeps engineering evidence separate from headline performance claims and
gives the next contributor a clear starting point.

## Licensing and provenance

Contributions are accepted under Apache-2.0. The authoritative component
boundary is maintained in [`docs/LICENSING.md`](docs/LICENSING.md). Before
adding third-party source or assets, record the origin, revision, license, and
local treatment in
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).
