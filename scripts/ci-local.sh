#!/usr/bin/env bash
# Single entry point for the CI gates, shared by GitHub Actions and local runs.
#
# Environment (each RUN_* flag is 0 or 1):
#   PYTHON_VERSION  interpreter uv installs and syncs        (default 3.13)
#   RUN_PRECOMMIT   pre-commit run --all-files               (default 1)
#   RUN_UNIT_TESTS  pytest -v; extra arguments go to pytest  (default 1)
#   RUN_INTEGRATION make test, a real 30-turn game           (default 0)
#   RUN_DOCKER      build the image and run make test in it  (default 0)
#   CONTAINER_ENGINE docker or podman for RUN_DOCKER          (default docker)
#   DRY_RUN         1 prints each command instead of running it
#
# Examples:
#   ./scripts/ci-local.sh
#   RUN_INTEGRATION=1 PYTHON_VERSION=3.12 ./scripts/ci-local.sh
#   RUN_PRECOMMIT=0 ./scripts/ci-local.sh -k 'not slow'

set -euo pipefail

PYTHON_VERSION="${PYTHON_VERSION:-3.13}"
RUN_PRECOMMIT="${RUN_PRECOMMIT:-1}"
RUN_UNIT_TESTS="${RUN_UNIT_TESTS:-1}"
RUN_INTEGRATION="${RUN_INTEGRATION:-0}"
RUN_DOCKER="${RUN_DOCKER:-0}"
CONTAINER_ENGINE="${CONTAINER_ENGINE:-docker}"
DRY_RUN="${DRY_RUN:-0}"

for flag in RUN_PRECOMMIT RUN_UNIT_TESTS RUN_INTEGRATION RUN_DOCKER DRY_RUN; do
    case "${!flag}" in
        0 | 1) ;;
        *)
            echo "ci-local: $flag must be 0 or 1, got '${!flag}'" >&2
            exit 2
            ;;
    esac
done

cd "$(dirname "${BASH_SOURCE[0]}")/.."

run() {
    printf '+'
    printf ' %q' "$@"
    printf '\n'
    if [ "$DRY_RUN" = 0 ]; then
        "$@"
    fi
}

step() {
    printf '\n== %s\n' "$1"
}

if [ "$RUN_PRECOMMIT$RUN_UNIT_TESTS$RUN_INTEGRATION" != 000 ]; then
    step "Sync Python $PYTHON_VERSION environment (all extras)"
    run uv python install "$PYTHON_VERSION"
    run uv sync --all-extras --python "$PYTHON_VERSION"
fi

if [ "$RUN_PRECOMMIT" = 1 ]; then
    step "pre-commit hooks"
    # The pytest hook repeats the unit-test step below; skip it when that step
    # runs so one invocation does not run the suite twice.
    if [ "$RUN_UNIT_TESTS" = 1 ]; then
        export SKIP="${SKIP:+$SKIP,}pytest"
        echo "SKIP=$SKIP"
    fi
    run uv run --all-extras --python "$PYTHON_VERSION" \
        pre-commit run --all-files --show-diff-on-failure
fi

if [ "$RUN_UNIT_TESTS" = 1 ]; then
    step "Unit tests (Python $PYTHON_VERSION)"
    run uv run --all-extras --python "$PYTHON_VERSION" pytest -v "$@"
fi

if [ "$RUN_INTEGRATION" = 1 ]; then
    step "Integration game (make test)"
    # Bots are started as plain python3; putting the synced venv first on PATH
    # runs them under the same interpreter as the engine.
    export PATH="$PWD/.venv/bin:$PATH"
    run make test
fi

if [ "$RUN_DOCKER" = 1 ]; then
    step "Container image ($CONTAINER_ENGINE)"
    run "$CONTAINER_ENGINE" build -t ants-strategy-agent:ci .
    run "$CONTAINER_ENGINE" run --rm ants-strategy-agent:ci make test
fi
