"""End-to-end check that ``submission_test/TestBot.py`` plays a whole game.

``scripts/test_bot.sh`` runs a bot against ``TestBot.py`` on
``submission_test/test.map``; ``TestBot.py`` uses its own copy of the starter
kit in ``submission_test/ants.py``. That copy predates Python 3, so any call
the current interpreter lacks makes ``TestBot.py`` fail on turn 1. Its error
handler swallows the exception and never sends ``go``, so the game reports a
TestBot timeout instead of a real result.
"""

from __future__ import annotations

import re
import shlex
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PLAYGAME = REPO_ROOT / "src" / "tools" / "playgame.py"

RESULT_RE = re.compile(r"^RESULT\s+game_id=\d+\s+turns=(?P<turns>\d+)\s+.*$", re.MULTILINE)
PLAYER_RE = re.compile(
    r"player_(?P<idx>\d+)=(?P<name>[^:]+):rank=-?\d+,score=-?\d+,status=(?P<status>\S+)"
)
PLAYERTURNS_RE = re.compile(r"^playerturns\s+(?P<turns>[\d ]+)$", re.MULTILINE)


def _bot_command(relative_bot: str) -> str:
    # The interpreter path may contain spaces (for example a checkout under
    # "Application Support"), so it is quoted; the bot path stays relative to
    # the repository root, as scripts/test_bot.sh passes it.
    return shlex.join([sys.executable, relative_bot])


def test_testbot_plays_the_test_bot_game_to_a_real_result(tmp_path: Path) -> None:
    """Mirror ``scripts/test_bot.sh`` with HoldBot as the bot under test."""

    cmd = [
        sys.executable, str(PLAYGAME),
        "--engine_seed", "42",
        "--player_seed", "42",
        "--food", "none",
        "--end_wait=0.25",
        "--verbose",
        "--log_dir", str(tmp_path),
        "--turns", "30",
        "--map_file", "submission_test/test.map",
        _bot_command("src/sample_bots/python/HoldBot.py"),
        _bot_command("submission_test/TestBot.py"),
        "--nolaunch", "-e", "--strict", "--capture_errors",
    ]
    proc = subprocess.run(
        cmd, cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=180,
    )
    output = proc.stdout + proc.stderr
    assert proc.returncode == 0, output[-2000:]
    assert "Traceback" not in output, output[-2000:]

    result = RESULT_RE.search(proc.stdout)
    assert result, "no RESULT line:\n" + output[-2000:]
    players = {int(p.group("idx")): p for p in PLAYER_RE.finditer(result.group(0))}
    testbot = players[1]
    assert testbot.group("name") == "TestBot.py"
    assert testbot.group("status") in {"survived", "eliminated"}, result.group(0)

    game_turns = int(result.group("turns"))
    assert game_turns > 1, result.group(0)
    playerturns = PLAYERTURNS_RE.search(proc.stdout)
    assert playerturns, output[-2000:]
    assert [int(t) for t in playerturns.group("turns").split()] == [game_turns, game_turns]
