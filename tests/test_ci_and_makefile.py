"""Tests for the CI workflow, the shared ``scripts/ci-local.sh`` entry point,
the offline pre-commit hooks and the Makefile's interpreter, quoting and
probabilistic-match targets.

Sources of intent:
* Issue #119: CI must enforce the documented contributor gate,
  ``uv run --all-extras pre-commit run --all-files``.
* PR #124: concurrency, per-job timeouts, manual dispatch, a path-filtered
  Docker job, and one ``scripts/ci-local.sh`` entry point for local and cloud
  CI.
* Dependabot PR #129: ``astral-sh/setup-uv`` v10.4.2.
* Makefile defects: ``python3`` used instead of the uv venv, unquoted
  ``$(PWD)`` mounts, incomplete ``.PHONY``, and ``test-prob-*`` grepping for a
  ``score N N`` pattern the engine never prints, so every game read as 0-0.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "ci.yml"
CI_LOCAL = REPO_ROOT / "scripts" / "ci-local.sh"
PRECOMMIT = REPO_ROOT / ".pre-commit-config.yaml"
MAKEFILE = REPO_ROOT / "Makefile"

SETUP_UV_PIN = "astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951"
PATHS_FILTER_PIN = "dorny/paths-filter@de90cc6fb38fc0963ad72b210f1f284cd68cea36"

# RESULT lines printed by src/tools/playgame.py in real games on
# maps/random_walk/random_walk_02p_01.map and maps/maze/maze_02p_01.map, plus
# the line it prints when a bot fails to start.
RESULT_WIN = (
    "RESULT game_id=0 turns=213 winner=player_0 "
    "player_0=bot.py:rank=0,score=3,status=survived "
    "player_1=HoldBot.py:rank=1,score=1,status=eliminated"
)
RESULT_LOSS = (
    "RESULT game_id=0 turns=226 winner=player_1 "
    "player_0=HoldBot.py:rank=1,score=1,status=eliminated "
    "player_1=bot.py:rank=0,score=3,status=survived"
)
RESULT_TIE = (
    "RESULT game_id=0 turns=150 winner=tie(player_0,player_1) "
    "player_0=bot.py:rank=0,score=1,status=survived "
    "player_1=HoldBot.py:rank=0,score=1,status=survived"
)
RESULT_ERROR = (
    "RESULT game_id=0 turns=0 winner=error "
    "player_0=bot.py:rank=?,score=?,status=? "
    "player_1=HoldBot.py:rank=?,score=?,status=?"
)


def _workflow() -> dict:
    return yaml.safe_load(WORKFLOW.read_text())


def _triggers(workflow: dict) -> dict:
    # YAML 1.1 reads the bare key ``on`` as boolean True.
    return workflow.get("on", workflow.get(True))


def _ci_local(env: dict[str, str], *args: str) -> subprocess.CompletedProcess:
    clean = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith("RUN_") and k not in {"PYTHON_VERSION", "SKIP"}
    }
    clean.update(env)
    clean["DRY_RUN"] = "1"
    return subprocess.run(
        [str(CI_LOCAL), *args],
        cwd=str(REPO_ROOT),
        env=clean,
        capture_output=True,
        text=True,
        timeout=60,
    )


def _commands(output: str) -> list[str]:
    return [line[2:] for line in output.splitlines() if line.startswith("+ ")]


def _job_ci_local_env(job: dict, matrix: dict[str, str] | None = None) -> dict:
    """Return the env of the job step that runs ci-local.sh, with matrix
    expressions resolved."""

    steps = [s for s in job["steps"] if s.get("run") == "./scripts/ci-local.sh"]
    assert len(steps) == 1, "job should run ./scripts/ci-local.sh exactly once"
    env = {}
    for key, value in steps[0].get("env", {}).items():
        value = str(value)
        for name, resolved in (matrix or {}).items():
            value = value.replace("${{ matrix.%s }}" % name, resolved)
        env[key] = value
    return env


# --- .github/workflows/ci.yml ------------------------------------------------


def test_workflow_has_dispatch_concurrency_and_job_timeouts() -> None:
    workflow = _workflow()
    assert "workflow_dispatch" in _triggers(workflow)
    assert workflow["concurrency"] == {
        "group": "${{ github.workflow }}-${{ github.ref }}",
        "cancel-in-progress": True,
    }
    missing = [
        name
        for name, job in workflow["jobs"].items()
        if not isinstance(job.get("timeout-minutes"), int)
    ]
    assert not missing, f"jobs without timeout-minutes: {missing}"


def test_every_setup_uv_step_uses_the_v10_4_2_pin() -> None:
    uses = [
        step["uses"]
        for job in _workflow()["jobs"].values()
        for step in job["steps"]
        if step.get("uses", "").startswith("astral-sh/setup-uv@")
    ]
    assert uses, "workflow should install uv"
    assert set(uses) == {SETUP_UV_PIN}
    assert "# v10.4.2" in WORKFLOW.read_text()


def test_precommit_job_runs_the_contributor_gate() -> None:
    job = _workflow()["jobs"]["precommit"]
    assert "if" not in job and "needs" not in job, "pre-commit must run on every PR"
    result = _ci_local(_job_ci_local_env(job))
    assert result.returncode == 0, result.stderr
    commands = _commands(result.stdout)
    assert (
        "uv run --all-extras --python 3.13 pre-commit run --all-files "
        "--show-diff-on-failure"
    ) in commands
    assert not any("pytest" in c for c in commands)


@pytest.mark.parametrize("version", ["3.12", "3.13"])
def test_pytest_job_runs_pytest_through_ci_local(version: str) -> None:
    workflow = _workflow()
    job = workflow["jobs"]["pytest"]
    assert "if" not in job, "unit tests must run on documentation-only PRs too"
    assert version in job["strategy"]["matrix"]["python-version"]
    result = _ci_local(_job_ci_local_env(job, {"python-version": version}))
    assert result.returncode == 0, result.stderr
    assert _commands(result.stdout) == [
        f"uv python install {version}",
        f"uv sync --all-extras --python {version}",
        f"uv run --all-extras --python {version} pytest -v",
    ]


def test_integration_job_runs_make_test_through_ci_local() -> None:
    job = _workflow()["jobs"]["integration"]
    result = _ci_local(_job_ci_local_env(job))
    assert result.returncode == 0, result.stderr
    commands = _commands(result.stdout)
    assert commands[-1] == "make test"
    assert not any("pytest" in c or "pre-commit" in c for c in commands)


def test_docker_job_runs_only_on_dispatch_or_image_input_changes() -> None:
    jobs = _workflow()["jobs"]
    filter_step = next(
        s for s in jobs["changes"]["steps"] if s.get("id") == "filter"
    )
    assert filter_step["uses"] == PATHS_FILTER_PIN
    filters = yaml.safe_load(filter_step["with"]["filters"])
    assert sorted(filters["docker"]) == sorted(
        ["Dockerfile", "pyproject.toml", "uv.lock", "Makefile", "src/**"]
    )
    docker = jobs["docker"]
    assert "changes" in docker["needs"]
    assert docker["if"] == (
        "github.event_name == 'workflow_dispatch' || "
        "needs.changes.outputs.docker == 'true'"
    )


# --- scripts/ci-local.sh -----------------------------------------------------


def test_ci_local_is_executable() -> None:
    assert os.access(CI_LOCAL, os.X_OK)


def test_every_shell_script_in_scripts_is_executable() -> None:
    """Makefile and contributor docs invoke ``./scripts/*.sh`` directly."""

    scripts_dir = REPO_ROOT / "scripts"
    shell_scripts = sorted(scripts_dir.glob("*.sh"))
    assert shell_scripts, "expected shell scripts under scripts/"
    non_executable = [
        path.name for path in shell_scripts if not os.access(path, os.X_OK)
    ]
    assert not non_executable, f"scripts missing executable bit: {non_executable}"


def test_ci_local_defaults_run_precommit_and_unit_tests_once() -> None:
    result = _ci_local({}, "-k", "not slow")
    assert result.returncode == 0, result.stderr
    assert _commands(result.stdout) == [
        "uv python install 3.13",
        "uv sync --all-extras --python 3.13",
        "uv run --all-extras --python 3.13 pre-commit run --all-files "
        "--show-diff-on-failure",
        "uv run --all-extras --python 3.13 pytest -v -k not\\ slow",
    ]
    # The pre-commit pytest hook is skipped because the unit-test step follows.
    assert "SKIP=pytest" in result.stdout


def test_ci_local_targets_only_the_requested_docker_step() -> None:
    result = _ci_local(
        {"RUN_PRECOMMIT": "0", "RUN_UNIT_TESTS": "0", "RUN_DOCKER": "1",
         "CONTAINER_ENGINE": "podman"}
    )
    assert result.returncode == 0, result.stderr
    assert _commands(result.stdout) == [
        "podman build -t ants-strategy-agent:ci .",
        "podman run --rm ants-strategy-agent:ci make test",
    ]


def test_ci_local_rejects_a_flag_that_is_not_0_or_1() -> None:
    result = _ci_local({"RUN_INTEGRATION": "yes"})
    assert result.returncode == 2
    assert "RUN_INTEGRATION must be 0 or 1" in result.stderr
    assert _commands(result.stdout) == []


# --- .pre-commit-config.yaml -------------------------------------------------


def _hooks() -> dict[str, dict]:
    config = yaml.safe_load(PRECOMMIT.read_text())
    return {
        hook["id"]: hook
        for repo in config["repos"]
        for hook in repo["hooks"]
    }


def test_every_hook_is_local() -> None:
    config = yaml.safe_load(PRECOMMIT.read_text())
    assert [repo["repo"] for repo in config["repos"]] == ["local"]
    hooks = _hooks()
    assert hooks["staged-diff-check"]["entry"] == "git diff --cached --check"
    assert hooks["pytest"]["entry"] == "uv run --all-extras pytest -q"


def _run_hook(hook_id: str, files: list[Path]) -> subprocess.CompletedProcess:
    pytest.importorskip("pre_commit")
    if shutil.which("uv") is None and hook_id != "merge-conflict-markers":
        pytest.skip("uv is not on PATH")
    env = {k: v for k, v in os.environ.items() if k != "GIT_INDEX_FILE"}
    return subprocess.run(
        [sys.executable, "-m", "pre_commit", "run", hook_id,
         "--files", *map(str, files)],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )


def test_merge_conflict_hook_flags_markers_only(tmp_path: Path) -> None:
    conflicted = tmp_path / "conflicted.md"
    conflicted.write_text(
        "intro\n" + "<" * 7 + " HEAD\nours\n" + "=" * 7 + "\ntheirs\n"
        + ">" * 7 + " branch\n"
    )
    heading = tmp_path / "heading.md"
    heading.write_text("Title\n" + "=" * 12 + "\n\n" + "<" * 8 + "\n")

    flagged = _run_hook("merge-conflict-markers", [conflicted])
    assert flagged.returncode == 1
    for line_no in (2, 4, 6):
        assert f"conflicted.md:{line_no}:" in flagged.stdout

    clean = _run_hook("merge-conflict-markers", [heading])
    assert clean.returncode == 0, clean.stdout


def test_structured_file_hook_reports_each_invalid_file(tmp_path: Path) -> None:
    files = {
        "bad.json": '{"name": "ants",}\n',
        "bad.toml": "[project]\nname = \n",
        "bad.yaml": "jobs: [pytest\n",
        "good.json": '// JSONC comment\n{"name": "ants"}\n',
        "good.toml": '[project]\nname = "ants"\n',
        "good.yml": "on: [push]\n",
    }
    for name, text in files.items():
        (tmp_path / name).write_text(text)

    result = _run_hook("structured-file-syntax", sorted(tmp_path.iterdir()))
    assert result.returncode == 1
    reported = {
        name for name in files if f"{name}:" in result.stdout
    }
    assert reported == {"bad.json", "bad.toml", "bad.yaml"}


def test_large_file_hook_flags_files_over_5_mib(tmp_path: Path) -> None:
    limit = 5 * 1024 * 1024
    at_limit = tmp_path / "at_limit.bin"
    over = tmp_path / "over.bin"
    with at_limit.open("wb") as handle:
        handle.truncate(limit)
    with over.open("wb") as handle:
        handle.truncate(limit + 1)

    result = _run_hook("large-files", [at_limit, over])
    assert result.returncode == 1
    assert f"over.bin: {limit + 1} bytes" in result.stdout
    assert "at_limit.bin" not in result.stdout


# --- Makefile ----------------------------------------------------------------

needs_make = pytest.mark.skipif(shutil.which("make") is None, reason="make missing")


def _make(args: list[str], cwd: Path, env: dict | None = None,
          timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["make", "--no-print-directory", "-f", str(cwd / "Makefile"), *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


@needs_make
@pytest.mark.parametrize("has_venv", [True, False])
def test_make_uses_the_uv_venv_when_present(tmp_path: Path, has_venv: bool) -> None:
    shutil.copy(MAKEFILE, tmp_path / "Makefile")
    if has_venv:
        venv_python = tmp_path / ".venv" / "bin" / "python"
        venv_python.parent.mkdir(parents=True)
        venv_python.write_text("#!/bin/sh\n")
        venv_python.chmod(0o755)
    expected = '".venv/bin/python"' if has_venv else '"python3"'

    result = _make(["-n", "test", "benchmark-quick", "visualize-evidence"], tmp_path)
    assert result.returncode == 0, result.stderr
    assert f"{expected} src/tools/playgame.py" in result.stdout
    assert f"{expected} scripts/benchmark.py --quick" in result.stdout
    assert f"{expected} visualizer/visualize_locally.py" in result.stdout


@needs_make
def test_every_make_target_is_phony(tmp_path: Path) -> None:
    """A file named like a target must not make that target a no-op."""

    shutil.copy(MAKEFILE, tmp_path / "Makefile")
    targets = sorted(
        set(re.findall(r"^([a-zA-Z][a-zA-Z0-9_-]*)\s*:(?!=)", MAKEFILE.read_text(),
                       flags=re.MULTILINE))
    )
    assert "test-prob-random" in targets
    for target in targets:
        (tmp_path / target).write_text("")

    result = _make(["-n", *targets], tmp_path)
    up_to_date = [line for line in result.stdout.splitlines()
                  if "is up to date" in line]
    assert not up_to_date, up_to_date


@needs_make
@pytest.mark.parametrize("target", ["docker-test", "docker-run"])
def test_docker_mounts_keep_a_path_with_spaces_whole(
    tmp_path: Path, target: str
) -> None:
    workdir = tmp_path / "dir with spaces"
    workdir.mkdir()
    shutil.copy(MAKEFILE, workdir / "Makefile")
    engine = tmp_path / "engine.py"
    engine.write_text(
        "import json, sys\nprint(json.dumps(sys.argv[1:]))\n"
    )
    env = dict(os.environ, PWD=str(workdir))
    result = _make(
        [target, f"CONTAINER_ENGINE={shlex.quote(sys.executable)} {shlex.quote(str(engine))}"],
        workdir,
        env=env,
    )
    assert result.returncode == 0, result.stderr
    argv = json.loads(result.stdout.strip().splitlines()[-1])
    mount = argv[argv.index("-v") + 1]
    suffix = "/game_logs:/app/game_logs" if target == "docker-test" else ":/app"
    assert mount == f"{workdir}{suffix}"


FAKE_PLAYGAME = """\
import json, sys
args = sys.argv[1:]
seed = args[args.index("--player_seed") + 1]
with open(sys.argv[0] + ".calls", "a") as calls:
    calls.write(json.dumps(args) + "\\n")
lines = json.loads({lines!r})
if seed in lines:
    print("running game")
    print(lines[seed])
else:
    sys.exit(1)
"""


@needs_make
@pytest.mark.parametrize(
    "target, opponent",
    [
        ("test-prob-random", "RandomBot"),
        ("test-prob-hunter", "HunterBot"),
        ("test-prob-greedy", "GreedyBot"),
        ("test-prob-lefty", "LeftyBot"),
    ],
)
def test_prob_targets_count_outcomes_from_the_result_line(
    tmp_path: Path, target: str, opponent: str
) -> None:
    # Seeds are PROB_SEED + 1 .. PROB_SEED + PROB_GAMES; game 5 has no
    # RESULT line, as when the engine crashes.
    lines = {"101": RESULT_WIN, "102": RESULT_LOSS, "103": RESULT_TIE,
             "104": RESULT_ERROR}
    fake = tmp_path / "playgame.py"
    fake.write_text(FAKE_PLAYGAME.format(lines=json.dumps(lines)))
    playgame = f"{shlex.quote(sys.executable)} {shlex.quote(str(fake))}"

    result = _make(
        [target, "PROB_GAMES=5", "PROB_TURNS=77", "PROB_SEED=100",
         f"PLAYGAME={playgame}"],
        REPO_ROOT,
    )
    assert result.returncode == 0, result.stderr
    out = result.stdout
    assert "Game 1/5 seed=101: win (score 3-1, winner=player_0)" in out
    assert "Game 2/5 seed=102: loss (score 1-3, winner=player_1)" in out
    assert "Game 3/5 seed=103: draw (score 1-1, winner=tie(player_0,player_1))" in out
    assert "Game 4/5 seed=104: error (score ?-?, winner=error)" in out
    assert "Game 5/5 seed=105: error (score ?-?, winner=none)" in out
    assert (
        f"{opponent}: 1 wins, 1 losses, 1 draws, 2 errors (20.0% win rate)" in out
    )

    calls = [json.loads(line) for line in
             (tmp_path / "playgame.py.calls").read_text().splitlines()]
    assert len(calls) == 5
    for call in calls:
        assert call[call.index("--turns") + 1] == "77"
        assert call[-1] == f"python3 src/sample_bots/python/{opponent}.py"


@needs_make
def test_prob_target_parses_a_real_game() -> None:
    logs = REPO_ROOT / "game_logs"
    before = set(logs.iterdir())
    try:
        result = _make(
            ["test-prob-random", "PROB_GAMES=1", "PROB_TURNS=20"],
            REPO_ROOT,
            timeout=300,
        )
    finally:
        for created in set(logs.iterdir()) - before:
            created.unlink()
    assert result.returncode == 0, result.stderr
    game = next(l for l in result.stdout.splitlines() if "Game 1/1" in l)
    outcome = game.split(": ", 1)[1].split(" ", 1)[0]
    assert outcome in {"win", "loss", "draw"}, game
    assert re.search(r"\(score \d+-\d+, winner=(player_[01]|tie\(.*\))\)$", game), game
    assert "0 errors" in result.stdout
