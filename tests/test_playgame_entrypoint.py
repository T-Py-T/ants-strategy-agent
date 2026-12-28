"""Tests for src/tools/playgame.py — the engine driver script.

Locks in the fix that allowed playgame.py to be invoked without the caller
having to set ``PYTHONPATH=.`` first; previously a bare invocation failed
with ``ModuleNotFoundError: No module named 'visualizer'`` because the
script imported relative to the repo root (which it did not put on sys.path
itself).

Also locks in how bot command lines are read and launched when their paths
hold spaces (see the bot command tests below).
"""

from __future__ import annotations

import importlib.util
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
PLAYGAME = REPO_ROOT / "src" / "tools" / "playgame.py"
SAMPLE_DIR = REPO_ROOT / "src" / "sample_bots" / "python"


def _run(*, cwd: Path, with_pythonpath: bool) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    if with_pythonpath:
        env["PYTHONPATH"] = str(REPO_ROOT)
    else:
        env.pop("PYTHONPATH", None)
    return subprocess.run(
        [sys.executable, str(PLAYGAME), "--help"],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
    )


def test_playgame_help_runs_from_repo_root_without_pythonpath() -> None:
    """The original regression: ``python src/tools/playgame.py --help`` must
    work from the repo root with no ``PYTHONPATH`` override."""

    proc = _run(cwd=REPO_ROOT, with_pythonpath=False)
    assert proc.returncode == 0, (
        f"playgame --help failed without PYTHONPATH:\n"
        f"stdout={proc.stdout[:400]}\nstderr={proc.stderr[:400]}"
    )
    assert "playgame.py [options]" in proc.stdout


def test_playgame_help_runs_from_unrelated_cwd(tmp_path: Path) -> None:
    """Should also work from an unrelated working directory (e.g. ``/tmp``)."""

    proc = _run(cwd=tmp_path, with_pythonpath=False)
    assert proc.returncode == 0, (
        f"playgame --help failed from cwd={tmp_path}:\n"
        f"stdout={proc.stdout[:400]}\nstderr={proc.stderr[:400]}"
    )
    assert "playgame.py [options]" in proc.stdout


def test_playgame_help_still_works_with_pythonpath_set() -> None:
    """Belt-and-braces: setting ``PYTHONPATH`` (the legacy Makefile path)
    must also continue to work."""

    proc = _run(cwd=REPO_ROOT, with_pythonpath=True)
    assert proc.returncode == 0
    assert "playgame.py [options]" in proc.stdout


# ---------------------------------------------------------------------------
# Bot command lines whose paths hold spaces
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def playgame():
    """Import playgame.py by file path. colorama is hidden while it loads,
    because its import-time ``colorama.init()`` rewraps this process's
    stdout and stderr, which pytest owns."""

    with pytest.MonkeyPatch.context() as mp:
        mp.setitem(sys.modules, "colorama", None)
        spec = importlib.util.spec_from_file_location("playgame_under_test", PLAYGAME)
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("quoting", ["quoted", "unquoted"])
def test_bot_command_paths_with_spaces_stay_whole(
    playgame, tmp_path: Path, quoting: str
) -> None:
    """Regression: under ``.../Application Support/...`` the command was split
    at the space, and an existing file named ``.../Application`` was taken
    for the bot, so the sandbox started the wrong program (SandboxError)."""

    (tmp_path / "Application").write_text("")
    spaced = tmp_path / "Application Support"
    (spaced / "bin").mkdir(parents=True)
    (spaced / "bots").mkdir()
    interpreter = spaced / "bin" / "python"
    interpreter.symlink_to(sys.executable)
    bot = spaced / "bots" / "HoldBot.py"
    shutil.copy(SAMPLE_DIR / "HoldBot.py", bot)
    if quoting == "quoted":
        command = shlex.join([str(interpreter), str(bot)])
    else:
        command = "{0} {1}".format(interpreter, bot)

    working_dir, launch = playgame.get_cmd_wd(command)

    assert working_dir == os.path.realpath(spaced / "bots")
    assert shlex.split(launch) == [str(interpreter), "HoldBot.py"]
    assert playgame.get_cmd_name(command) == "HoldBot.py"


def test_bot_name_falls_back_to_last_word_when_no_path_exists(playgame) -> None:
    """A command naming no existing file (a program on PATH, or a typo) once
    gave ``None`` as the bot name, which the RESULT line printed as-is."""

    assert playgame.get_cmd_name("python3 missing/dir/MyBot.py") == "MyBot.py"


@pytest.mark.skipif(os.name == "nt", reason="backslashes become slashes on Windows")
def test_bot_launch_keeps_shell_backslashes(tmp_path: Path) -> None:
    """The sandbox turned every backslash into ``/`` before splitting, which
    breaks POSIX escapes and quoted words. A quoted backslash must reach the
    bot unchanged."""

    spec = importlib.util.spec_from_file_location(
        "sandbox_under_test", REPO_ROOT / "src" / "ants" / "sandbox.py"
    )
    assert spec and spec.loader
    sandbox = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sandbox)

    house = sandbox.House(str(tmp_path))
    house.start(
        shlex.join([sys.executable, "-c", "import sys; print(sys.argv[1])", "a\\b"])
    )
    try:
        line = house.read_line(timeout=30)
    finally:
        house.kill()
        house.release()

    assert line == "a\\b"
