#!/usr/bin/env python3
"""Frozen, seat-swapped policy comparison: AdvancedBot versus InfluenceBot.

Runs every (map, seed) pair twice, once with each policy in the player_0
seat, and writes a frozen benchmark spec plus a hashed evidence packet that
covers the six measurements ``docs/STRATEGY_LINEAGE.md`` requires before a
default-policy decision:

1. engine errors, crashes, invalid orders, and timeouts;
2. wins, losses, draws, and score differential per policy (seat-controlled);
3. food gathered and colony growth over time;
4. explored-map coverage over time, map size, game length, and cutoff;
5. ant survival and hill outcomes; and
6. provenance: code revision, maps, bots, seeds, turn cap, and replays.

Games run in-process through ``src.ants.engine.run_game`` rather than through
``src/tools/playgame.py``. Each bot starts in its own directory with a
``shlex``-quoted interpreter and a bare script name, so an interpreter or
checkout path containing spaces cannot split the command.

Usage::

    uv run python scripts/compare_policies.py
    uv run python scripts/compare_policies.py --seeds 42,101 --turns 200 \\
        --maps maps/maze/maze_02p_01.map maps/random_walk/random_walk_02p_01.map
    uv run python scripts/compare_policies.py --verify
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

SCHEMA_VERSION = 1
REPOSITORY = "T-Py-T/ants-strategy-agent"
DEFAULT_BENCHMARK_ID = "policy-comparison-v1"
# The 138-column multi-hill maze is left out of the default matrix: its
# 300-turn games took 30 to 60 seconds each, four times the other maps, and
# heavier turns sit closer to the wall-clock turn limit that decides timeouts.
DEFAULT_MAPS = (
    "maps/maze/maze_02p_01.map",
    "maps/maze/maze_02p_02.map",
    "maps/random_walk/random_walk_02p_01.map",
)
DEFAULT_SEEDS = (42, 101, 202)
DEFAULT_TURNS = 300

# Keys whose values depend on wall-clock timing or bot stderr wording rather
# than on game state. The deterministic projection removes them at any depth.
NONDETERMINISTIC_KEYS = frozenset({"duration_s", "stderr_excerpt"})

# Mirrors the playgame.py defaults so a comparison plays the same rules as the
# single-match Makefile targets.
GAME_RULES: Dict[str, Any] = {
    "attack": "focus",
    "kill_points": 2,
    "food": "symmetric",
    "viewradius2": 77,
    "attackradius2": 5,
    "spawnradius2": 1,
    "loadtime": 3000,
    "turntime": 1000,
    "food_rate": [5, 11],
    "food_turn": [19, 37],
    "food_start": [75, 175],
    "food_visible": [3, 5],
    "cutoff_turn": 150,
    "cutoff_percent": 0.85,
    "end_wait": 0.1,
}

SHA_RE = re.compile(r"^[0-9a-f]{40}$")
ACTION_HEADER_RE = re.compile(r"^turn\s+\d+ bot \d+ (invalid|ignored) actions:$")
TIMEOUT_RE = re.compile(r"^turn\s+\d+ bot \d+ timed out$")
CRASH_RE = re.compile(r"^turn\s+\d+ bot \d+ crashed$")
AIM = {"n": (-1, 0), "e": (0, 1), "s": (1, 0), "w": (0, -1)}

RAW_NAME = "comparison-raw.json"
DETERMINISTIC_NAME = "deterministic-result.json"
SUMMARY_NAME = "comparison-summary.md"
ENVIRONMENT_NAME = "environment.json"
README_NAME = "README.md"
MANIFEST_NAME = "manifest.json"
REPLAY_DIR = "replay"
REPRESENTATIVE_REPLAY = "representative.replay"


@dataclass(frozen=True)
class Policy:
    name: str
    path: str  # repository-relative POSIX path to the bot script

    @property
    def abs_path(self) -> Path:
        return REPO_ROOT / self.path


POLICIES: Tuple[Policy, Policy] = (
    Policy("AdvancedBot", "src/bots/bot.py"),
    Policy("InfluenceBot", "src/bots/influence_bot.py"),
)


class ComparisonError(Exception):
    """A configuration problem that stops the comparison before any game."""


# ---------------------------------------------------------------------------
# Provenance helpers
# ---------------------------------------------------------------------------


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_inside_repo(path: Path) -> bool:
    try:
        Path(path).resolve().relative_to(REPO_ROOT)
    except ValueError:
        return False
    return True


def display_path(path: Path) -> str:
    """Repository-relative POSIX path, or the bare name outside the checkout.

    Published artifacts must never carry an absolute local path.
    """
    resolved = Path(path).resolve()
    try:
        return resolved.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return resolved.name


def resolve_code_sha(explicit: Optional[str]) -> str:
    if explicit is not None:
        sha = explicit.strip().lower()
        if not SHA_RE.match(sha):
            raise ComparisonError(
                "--code-sha must be a full 40-character hexadecimal commit id"
            )
        return sha
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ComparisonError(
            "could not read the code revision with git; pass --code-sha"
        ) from exc
    if not SHA_RE.match(out):
        raise ComparisonError("git rev-parse HEAD returned {0!r}".format(out))
    return out


def worktree_clean() -> Optional[bool]:
    """True when tracked and untracked files match HEAD; None without git."""
    try:
        out = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.strip() == ""


def parse_seeds(text: str) -> List[int]:
    parts = [p.strip() for p in text.split(",") if p.strip()]
    if not parts:
        raise ComparisonError("--seeds needs at least one integer")
    try:
        seeds = [int(p) for p in parts]
    except ValueError as exc:
        raise ComparisonError("--seeds must be comma-separated integers") from exc
    if len(set(seeds)) != len(seeds):
        raise ComparisonError("--seeds contains a duplicate seed")
    return seeds


def read_map_header(path: Path) -> Dict[str, int]:
    header: Dict[str, int] = {}
    with open(path, "r") as handle:
        for line in handle:
            key, _, value = line.strip().partition(" ")
            if key in ("rows", "cols", "players"):
                header[key] = int(value)
    if set(header) != {"rows", "cols", "players"}:
        raise ComparisonError(
            "{0} is not an Ants map (rows, cols, players)".format(path.name)
        )
    return header


def resolve_maps(paths: Sequence[str]) -> List[Path]:
    resolved = []
    for raw in paths:
        path = Path(raw)
        if not path.is_absolute() and not path.exists():
            path = REPO_ROOT / raw
        path = path.resolve()
        if not path.is_file():
            raise ComparisonError("map not found: {0}".format(raw))
        if read_map_header(path)["players"] != 2:
            raise ComparisonError(
                "{0} is not a 2-player map; head-to-head needs exactly 2".format(
                    display_path(path)
                )
            )
        resolved.append(path)
    if len({display_path(p) for p in resolved}) != len(resolved):
        raise ComparisonError("--maps lists the same map twice")
    return resolved


def bot_command(policy: Policy) -> Tuple[str, str]:
    """(working directory, command) as the engine sandbox expects.

    The sandbox runs ``shlex.split`` on the command, so the interpreter is
    quoted and the script is a bare name relative to its own directory.
    """
    script = policy.abs_path
    cmd = "{0} {1}".format(shlex.quote(sys.executable), shlex.quote(script.name))
    return str(script.parent), cmd


def seatings() -> List[Tuple[Policy, Policy]]:
    return [(POLICIES[0], POLICIES[1]), (POLICIES[1], POLICIES[0])]


# ---------------------------------------------------------------------------
# Running one game
# ---------------------------------------------------------------------------


class ActionLog:
    """Error-log sink that counts what the engine reports for one bot.

    ``run_game`` writes an ``invalid actions:`` or ``ignored actions:`` header
    as one write and the offending orders as the next write; timeouts and
    crashes arrive as ``turn N bot B timed out|crashed`` lines followed by the
    bot's own stderr lines.
    """

    def __init__(self) -> None:
        self.counts: Counter = Counter()
        self._pending: Optional[str] = None

    def write(self, data: str) -> None:
        lines = data.splitlines()
        if self._pending is not None:
            self.counts[self._pending + "_orders"] += sum(1 for l in lines if l.strip())
            self._pending = None
            return
        for line in lines:
            header = ACTION_HEADER_RE.match(line)
            if header:
                self.counts[header.group(1) + "_turns"] += 1
                self._pending = header.group(1)
            elif TIMEOUT_RE.match(line):
                self.counts["timeout_events"] += 1
            elif CRASH_RE.match(line):
                self.counts["crash_events"] += 1
            elif line.strip():
                self.counts["stderr_lines"] += 1

    def flush(self) -> None:
        pass

    def close(self) -> None:
        pass

    def summary(self) -> Dict[str, int]:
        keys = (
            "invalid_turns",
            "invalid_orders",
            "ignored_turns",
            "ignored_orders",
            "timeout_events",
            "crash_events",
            "stderr_lines",
        )
        return {k: int(self.counts.get(k, 0)) for k in keys}


def redact(text: str) -> str:
    """Strip local paths from captured bot stderr before it is retained."""
    for prefix, label in ((str(REPO_ROOT), "<REPO>"), (str(Path.home()), "<HOME>")):
        text = text.replace(prefix, label)
    return text


@dataclass
class GameRun:
    result: Dict[str, Any]  # what run_game returns, replaydata included
    logs: List[Dict[str, int]]  # ActionLog.summary() per seat
    duration_s: float
    game: Any  # the finished Ants instance, for cross-checks


def play_game(
    *, map_path: Path, seed: int, seating: Sequence[Policy], turns: int
) -> GameRun:
    """Play one game in-process with the frozen rules."""
    from src.ants.ants import Ants
    from src.ants.engine import run_game

    game_options = {
        k: tuple(v) if isinstance(v, list) else v
        for k, v in GAME_RULES.items()
        if k != "end_wait"
    }
    game_options.update(
        map=map_path.read_text(),
        turns=turns,
        engine_seed=seed,
        player_seed=seed,
        scenario=False,
    )
    game = Ants(game_options)
    logs = [ActionLog() for _ in seating]
    engine_options = {
        "loadtime": GAME_RULES["loadtime"],
        "turntime": GAME_RULES["turntime"],
        "turns": turns,
        "serial": False,
        "strict": False,
        "capture_errors": True,
        "secure_jail": False,
        "end_wait": GAME_RULES["end_wait"],
        "game_id": 0,
        "error_logs": logs,
    }
    started = time.monotonic()
    result = run_game(game, [bot_command(p) for p in seating], engine_options)
    elapsed = time.monotonic() - started
    return GameRun(result, [log.summary() for log in logs], elapsed, game)


# ---------------------------------------------------------------------------
# Replay metric extraction
# ---------------------------------------------------------------------------


def vision_offsets(radius2: int) -> List[Tuple[int, int]]:
    """Every offset an ant sees, including its own square (engine rule)."""
    reach = int(math.isqrt(radius2))
    return [
        (dr, dc)
        for dr in range(-reach, reach + 1)
        for dc in range(-reach, reach + 1)
        if dr * dr + dc * dc <= radius2
    ]


def first_visit_turns(
    ants: Iterable[Sequence[Any]], player: int, rows: int, cols: int
) -> Dict[Tuple[int, int], int]:
    """Earliest turn each square held one of ``player``'s living ants.

    Replay ants are ``[row, col, spawn_turn, end_turn, owner, orders]``: the
    order at index k moves the ant during turn ``spawn_turn + 1 + k``, and the
    ant is alive at the end of turn t when ``t < end_turn``. An ant killed in
    combat on turn t is therefore excluded from that turn's vision, matching
    the engine, which updates vision after attacks.
    """
    first: Dict[Tuple[int, int], int] = {}
    for row, col, spawn, end, owner, orders in ants:
        if owner != player:
            continue
        loc = (row, col)
        if spawn < end and first.get(loc, spawn + 1) > spawn:
            first[loc] = spawn
        for k, order in enumerate(orders):
            turn = spawn + 1 + k
            if turn >= end:
                break
            dr, dc = AIM.get(order, (0, 0))
            loc = ((loc[0] + dr) % rows, (loc[1] + dc) % cols)
            if first.get(loc, turn + 1) > turn:
                first[loc] = turn
    return first


def explored_by_turn(
    first_visits: Dict[Tuple[int, int], int],
    rows: int,
    cols: int,
    radius2: int,
    checkpoints: Sequence[int],
) -> List[int]:
    """Cumulative squares seen at each checkpoint turn (water included)."""
    offsets = vision_offsets(radius2)
    seen: set = set()
    counts = []
    ordered = sorted(first_visits.items(), key=lambda item: item[1])
    i = 0
    for checkpoint in checkpoints:
        while i < len(ordered) and ordered[i][1] <= checkpoint:
            (row, col), _ = ordered[i]
            for dr, dc in offsets:
                seen.add(((row + dr) % rows, (col + dc) % cols))
            i += 1
        counts.append(len(seen))
    return counts


def timeline_checkpoints(game_length: int, turn_limit: int) -> List[int]:
    step = max(1, turn_limit // 10)
    return sorted(set(range(0, game_length + 1, step)) | {game_length})


def series_value(series: Sequence[int], turn: int) -> int:
    if not series:
        return 0
    return int(series[min(turn, len(series) - 1)])


def extract_player_metrics(
    result: Dict[str, Any], player: int, turn_limit: int
) -> Dict[str, Any]:
    """Growth, coverage, survival, and hill metrics for one seat of one game."""
    replay = result["replaydata"]
    game_length = int(result["game_length"])
    rows, cols = int(replay["map"]["rows"]), int(replay["map"]["cols"])
    total_squares = rows * cols

    owned = [a for a in replay["ants"] if a[4] == player]
    alive_delta = [0] * (game_length + 2)
    for ant in owned:
        spawn, end = int(ant[2]), min(int(ant[3]), game_length + 1)
        if spawn < end:
            alive_delta[spawn] += 1
            alive_delta[end] -= 1
    alive = []
    running = 0
    for turn in range(game_length + 1):
        running += alive_delta[turn]
        alive.append(running)

    gathered_turns = sorted(
        int(f[3]) for f in replay["food"] if len(f) > 4 and f[4] == player
    )

    checkpoints = timeline_checkpoints(game_length, turn_limit)
    visits = first_visit_turns(replay["ants"], player, rows, cols)
    explored = explored_by_turn(
        visits, rows, cols, int(replay["viewradius2"]), checkpoints
    )

    scores = replay["scores"][player]
    hive = replay["hive_history"][player]
    timeline = []
    for checkpoint, seen in zip(checkpoints, explored):
        timeline.append(
            {
                "turn": checkpoint,
                "ants": alive[checkpoint],
                "food_gathered": sum(1 for t in gathered_turns if t <= checkpoint),
                "explored_fraction": round(seen / total_squares, 4),
                "score": series_value(scores, checkpoint),
            }
        )

    peak = max(alive)
    hills = [h for h in replay["hills"] if h[2] == player]
    hills_lost = sum(1 for h in hills if int(h[3]) <= game_length)
    opponent_hills = [h for h in replay["hills"] if h[2] != player]
    final_ants = alive[game_length]
    spawned = len(owned)
    if not hills:
        hill_outcome = "none"
    elif hills_lost == 0:
        hill_outcome = "intact"
    elif hills_lost < len(hills):
        hill_outcome = "partially_razed"
    else:
        hill_outcome = "all_razed"

    return {
        "growth": {
            "initial_ants": alive[0],
            "ants_spawned": spawned,
            "peak_ants": peak,
            "peak_ants_turn": alive.index(peak),
            "final_ants": final_ants,
            "ant_turns": sum(alive),
            "food_gathered": len(gathered_turns),
            "hive_peak": max(hive) if hive else 0,
            "hive_final": series_value(hive, game_length),
            "score_peak": max(scores) if scores else 0,
        },
        "coverage": {
            "explored_squares": explored[-1],
            "explored_fraction": round(explored[-1] / total_squares, 4),
            "squares_occupied": len(visits),
        },
        "survival": {
            "ants_lost": sum(1 for a in owned if int(a[3]) <= game_length),
            "ant_survival_rate": round(final_ants / spawned, 4) if spawned else 0.0,
            "hills_owned": len(hills),
            "hills_lost": hills_lost,
            # In a 2-player game every razed opposing hill was razed by us.
            "opponent_hills_razed": sum(
                1 for h in opponent_hills if int(h[3]) <= game_length
            ),
            "hill_outcome": hill_outcome,
        },
        "timeline": timeline,
    }


def outcome_for(score: int, opponent_score: int) -> str:
    if score > opponent_score:
        return "win"
    if score < opponent_score:
        return "loss"
    return "draw"


def build_game_record(
    *,
    result: Dict[str, Any],
    logs: Sequence[Dict[str, int]],
    duration_s: float,
    map_path: Path,
    seed: int,
    seating: Sequence[Policy],
    turn_limit: int,
) -> Dict[str, Any]:
    """Flatten one engine result into the comparison's per-game record."""
    map_name = display_path(map_path)
    header = read_map_header(map_path)
    record: Dict[str, Any] = {
        "map": map_name,
        "seed": seed,
        "seating": [p.name for p in seating],
        "turn_limit": turn_limit,
        "map_rows": header["rows"],
        "map_cols": header["cols"],
        "duration_s": round(duration_s, 3),
    }
    if "error" in result:
        record.update(
            engine_error=redact(str(result["error"])),
            game_length=None,
            cutoff=None,
            reached_turn_limit=False,
            players=[
                {
                    "seat": "player_{0}".format(i),
                    "policy": p.name,
                    "outcome": "error",
                    "reliability": dict(logs[i]),
                }
                for i, p in enumerate(seating)
            ],
        )
        return record

    replay = result["replaydata"]
    water = sum(row.count("%") for row in replay["map"]["data"])
    record.update(
        engine_error=None,
        land_squares=header["rows"] * header["cols"] - water,
        game_length=int(result["game_length"]),
        cutoff=replay.get("cutoff"),
        reached_turn_limit=replay.get("cutoff") == "turn limit reached",
        winning_turn=replay.get("winning_turn"),
        ranking_turn=replay.get("ranking_turn"),
    )
    captured = result.get("errors") or [""] * len(seating)
    players = []
    for i, policy in enumerate(seating):
        opponent = 1 - i
        score = int(result["score"][i])
        opp_score = int(result["score"][opponent])
        status = str(result["status"][i])
        reliability = dict(logs[i])
        reliability.update(
            status=status,
            player_turns=int(result["playerturns"][i]),
            crashed=status.startswith("crashed"),
            timed_out=status == "timeout",
            invalid=status == "invalid",
        )
        player = {
            "seat": "player_{0}".format(i),
            "policy": policy.name,
            "outcome": outcome_for(score, opp_score),
            "score": score,
            "opponent_score": opp_score,
            "score_diff": score - opp_score,
            "rank": int(result["rank"][i]),
            "reliability": reliability,
            "stderr_excerpt": redact(captured[i] or ""),
        }
        player.update(extract_player_metrics(result, i, turn_limit))
        players.append(player)
    record["players"] = players
    return record


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------


def _tally() -> Dict[str, Any]:
    return {"games": 0, "wins": 0, "losses": 0, "draws": 0, "errors": 0, "score_diff_total": 0}


def _add(tally: Dict[str, Any], player: Dict[str, Any]) -> None:
    tally["games"] += 1
    key = {"win": "wins", "loss": "losses", "draw": "draws", "error": "errors"}[
        player["outcome"]
    ]
    tally[key] += 1
    tally["score_diff_total"] += int(player.get("score_diff", 0))


def _finish(tally: Dict[str, Any]) -> Dict[str, Any]:
    decided = tally["games"] - tally["errors"]
    tally["win_rate"] = round(tally["wins"] / decided, 4) if decided else 0.0
    tally["score_diff_mean"] = (
        round(tally["score_diff_total"] / decided, 4) if decided else 0.0
    )
    return tally


def _mean(values: Sequence[float]) -> float:
    return round(sum(values) / len(values), 4) if values else 0.0


def aggregate(games: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Per-policy totals, seat and map splits, and seat-swapped pair results."""
    policies: Dict[str, Dict[str, Any]] = {}
    for policy in POLICIES:
        policies[policy.name] = {
            "overall": _tally(),
            "by_seat": {"player_0": _tally(), "player_1": _tally()},
            "by_map": {},
            "_rows": [],
        }

    for game in games:
        for player in game["players"]:
            entry = policies[player["policy"]]
            _add(entry["overall"], player)
            _add(entry["by_seat"][player["seat"]], player)
            _add(entry["by_map"].setdefault(game["map"], _tally()), player)
            entry["_rows"].append(player)

    for name, entry in policies.items():
        rows = entry.pop("_rows")
        played = [r for r in rows if r["outcome"] != "error"]
        rel = [r["reliability"] for r in rows]
        entry["overall"] = _finish(entry["overall"])
        entry["by_seat"] = {k: _finish(v) for k, v in entry["by_seat"].items()}
        entry["by_map"] = {k: _finish(v) for k, v in sorted(entry["by_map"].items())}
        entry["reliability"] = {
            "engine_error_games": sum(1 for r in rows if r["outcome"] == "error"),
            "crashed_games": sum(1 for r in rel if r.get("crashed")),
            "timeout_games": sum(1 for r in rel if r.get("timed_out")),
            "invalid_status_games": sum(1 for r in rel if r.get("invalid")),
            "eliminated_games": sum(1 for r in rel if r.get("status") == "eliminated"),
            "invalid_orders": sum(r.get("invalid_orders", 0) for r in rel),
            "ignored_orders": sum(r.get("ignored_orders", 0) for r in rel),
            "stderr_lines": sum(r.get("stderr_lines", 0) for r in rel),
        }
        entry["growth"] = {
            "mean_peak_ants": _mean([r["growth"]["peak_ants"] for r in played]),
            "mean_final_ants": _mean([r["growth"]["final_ants"] for r in played]),
            "mean_ant_turns": _mean([r["growth"]["ant_turns"] for r in played]),
            "mean_food_gathered": _mean([r["growth"]["food_gathered"] for r in played]),
            "total_food_gathered": sum(r["growth"]["food_gathered"] for r in played),
        }
        fractions = [r["coverage"]["explored_fraction"] for r in played]
        entry["coverage"] = {
            "mean_explored_fraction": _mean(fractions),
            "min_explored_fraction": min(fractions) if fractions else 0.0,
            "max_explored_fraction": max(fractions) if fractions else 0.0,
        }
        entry["survival"] = {
            "mean_ant_survival_rate": _mean(
                [r["survival"]["ant_survival_rate"] for r in played]
            ),
            "total_ants_lost": sum(r["survival"]["ants_lost"] for r in played),
            "hills_lost": sum(r["survival"]["hills_lost"] for r in played),
            "opponent_hills_razed": sum(
                r["survival"]["opponent_hills_razed"] for r in played
            ),
            "games_hills_intact": sum(
                1 for r in played if r["survival"]["hill_outcome"] == "intact"
            ),
            "games_survived": sum(
                1 for r in played if r["reliability"].get("status") == "survived"
            ),
        }

    pairs = pair_results(games)
    pair_counts: Counter = Counter(p["result"] for p in pairs)
    lengths = [g["game_length"] for g in games if g["game_length"] is not None]
    return {
        "games": len(games),
        "engine_errors": sum(1 for g in games if g["engine_error"]),
        "turn_limit_games": sum(1 for g in games if g["reached_turn_limit"]),
        "mean_game_length": _mean(lengths),
        "cutoff_reasons": dict(
            sorted(Counter(g["cutoff"] for g in games if g["cutoff"]).items())
        ),
        "pairs": {
            "total": len(pairs),
            "results": dict(sorted(pair_counts.items())),
        },
        "policies": policies,
    }


def pair_results(games: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Combine the two seatings of each (map, seed) into one paired result.

    ``<policy> sweep`` means that policy won from both seats; ``split`` means
    each policy won from one seat, which points at a seat effect rather than a
    policy effect.
    """
    grouped: Dict[Tuple[str, int], List[Dict[str, Any]]] = {}
    for game in games:
        grouped.setdefault((game["map"], game["seed"]), []).append(game)
    pairs = []
    a, b = POLICIES[0].name, POLICIES[1].name
    for (map_name, seed), group in sorted(grouped.items()):
        points = {a: 0.0, b: 0.0}
        outcomes = []
        errored = False
        for game in group:
            for player in game["players"]:
                if player["outcome"] == "error":
                    errored = True
                points[player["policy"]] += {"win": 1.0, "draw": 0.5}.get(
                    player["outcome"], 0.0
                )
            p0 = game["players"][0]
            outcomes.append(
                {"player_0": p0["policy"], "player_0_outcome": p0["outcome"]}
            )
        wins = {
            name: sum(
                1
                for g in group
                for pl in g["players"]
                if pl["policy"] == name and pl["outcome"] == "win"
            )
            for name in (a, b)
        }
        if errored or len(group) != 2:
            result = "incomplete"
        elif wins[a] == 2:
            result = "{0} sweep".format(a)
        elif wins[b] == 2:
            result = "{0} sweep".format(b)
        elif wins[a] == 1 and wins[b] == 1:
            result = "split"
        elif points[a] > points[b]:
            result = "{0} edge".format(a)
        elif points[b] > points[a]:
            result = "{0} edge".format(b)
        else:
            result = "level"
        pairs.append(
            {
                "map": map_name,
                "seed": seed,
                "points": points,
                "games": outcomes,
                "result": result,
            }
        )
    return pairs


def deterministic_projection(value: Any) -> Any:
    """Copy of ``value`` without timing or stderr fields, at any depth."""
    if isinstance(value, dict):
        return {
            k: deterministic_projection(v)
            for k, v in value.items()
            if k not in NONDETERMINISTIC_KEYS
        }
    if isinstance(value, list):
        return [deterministic_projection(v) for v in value]
    return copy.deepcopy(value)


# ---------------------------------------------------------------------------
# Packet writing
# ---------------------------------------------------------------------------


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")


def reproduce_command(args: argparse.Namespace, maps: Sequence[Path]) -> str:
    parts = [
        "uv run python scripts/compare_policies.py",
        "--benchmark-id {0}".format(args.benchmark_id),
        "--maps {0}".format(" ".join(display_path(m) for m in maps)),
        "--seeds {0}".format(",".join(str(s) for s in args.seed_list)),
        "--turns {0}".format(args.turns),
    ]
    for flag, path, default in (
        ("--spec-out", args.spec_path, default_spec_path(args.benchmark_id)),
        ("--results-dir", args.results_path, default_results_path(args.benchmark_id)),
    ):
        if path.resolve() != default.resolve():
            shown = (
                display_path(path)
                if is_inside_repo(path)
                else "<{0}>".format(flag[2:].upper().replace("-", "_"))
            )
            parts.append("{0} {1}".format(flag, shown))
    return " ".join(parts)


def build_spec(
    args: argparse.Namespace, maps: Sequence[Path], code_sha: str
) -> Dict[str, Any]:
    first = seatings()[0]
    return {
        "schema_version": SCHEMA_VERSION,
        "benchmark_id": args.benchmark_id,
        "repository": REPOSITORY,
        "purpose": "Frozen head-to-head comparison required by docs/STRATEGY_LINEAGE.md "
        "before changing the default algorithmic policy.",
        "code_sha": code_sha,
        "worktree_clean": worktree_clean(),
        "command": reproduce_command(args, maps),
        "runner": "scripts/compare_policies.py",
        "runner_sha256": sha256_file(Path(__file__).resolve()),
        "maps": [
            dict(path=display_path(m), sha256=sha256_file(m), **read_map_header(m))
            for m in maps
        ],
        "bots": [
            {"name": p.name, "path": p.path, "sha256": sha256_file(p.abs_path)}
            for p in POLICIES
        ],
        "seeds": list(args.seed_list),
        "seed_derivation": "engine_seed and player_seed both equal the listed seed; "
        "both seatings of a (map, seed) pair share it",
        "turn_limit": args.turns,
        "seat_swap": True,
        "seatings": [[p.name for p in s] for s in seatings()],
        "games": len(maps) * len(args.seed_list) * 2,
        "game_rules": GAME_RULES,
        "outcome_rules": {
            "win": "the policy's final score is greater than its opponent's",
            "loss": "the policy's final score is less than its opponent's",
            "draw": "both final scores are equal",
            "error": "the engine raised before producing a result",
            "pair": "each (map, seed) is played from both seats; a sweep means one "
            "policy won both games, split means each won from one seat",
        },
        "metrics": {
            "1_reliability": "engine errors; per-bot status (crashed, timeout, invalid, "
            "eliminated); invalid and ignored order counts; stderr line counts",
            "2_outcomes": "wins, losses, draws, score differential per policy, per seat, "
            "per map, and per seat-swapped pair",
            "3_growth": "ants alive per turn (peak, final, ant-turns), food gathered "
            "from replay food ownership, hive_history, score history",
            "4_coverage": "squares seen at least once, reconstructed from replay ant "
            "orders and viewradius2; map size, game_length, cutoff",
            "5_survival": "final status, ants lost, ant survival rate, hills lost, "
            "opposing hills razed, hill outcome",
            "6_provenance": "this spec plus a manifest hashing every packet file",
        },
        "representative_replay": {
            "path": "{0}/{1}".format(REPLAY_DIR, REPRESENTATIVE_REPLAY),
            "map": display_path(maps[0]),
            "seed": args.seed_list[0],
            "seating": [p.name for p in first],
        },
        "limitations": [
            "Each (map, seed) pair is two games; the seed and map counts bound how far "
            "any win rate generalizes.",
            "Turn time is wall-clock (game_rules.turntime ms); a heavily loaded machine "
            "can turn a slow move into a timeout and change the result.",
            "Explored coverage is recomputed offline from ant moves with the engine's "
            "vision radius; it counts water squares seen and is not an engine field.",
            "Food gathered counts food the engine credited to one player; contested "
            "food that vanished is credited to nobody.",
            "Results describe this exact code revision, maps, seeds, and turn cap only.",
        ],
    }


def environment_info(benchmark_id: str, code_sha: str) -> Dict[str, Any]:
    uv_version = None
    uv = shutil.which("uv")
    if uv:
        try:
            out = subprocess.run(
                [uv, "--version"], capture_output=True, text=True, check=True
            ).stdout.split()
            uv_version = out[1] if len(out) > 1 else None
        except (OSError, subprocess.CalledProcessError):
            uv_version = None
    system = platform.system()
    release = platform.mac_ver()[0] if system == "Darwin" else platform.release()
    return {
        "schema_version": SCHEMA_VERSION,
        "benchmark_id": benchmark_id,
        "code_sha": code_sha,
        "platform": "{0} {1}".format("macOS" if system == "Darwin" else system, release).strip(),
        "architecture": platform.machine(),
        "python": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "uv": uv_version,
        "cpu_count": os.cpu_count(),
        "network_required": False,
        "external_service_required": False,
        "credentials_required": False,
    }


def _rate(value: float) -> str:
    return "{0:.0f}%".format(100.0 * value)


def render_summary(spec: Dict[str, Any], agg: Dict[str, Any], games: Sequence[Dict[str, Any]]) -> str:
    names = [p.name for p in POLICIES]
    pol = agg["policies"]
    lines = [
        "# Policy comparison: {0}".format(spec["benchmark_id"]),
        "",
        "AdvancedBot versus InfluenceBot, seat-swapped, at code revision `{0}`.".format(
            spec["code_sha"]
        ),
        "{0} maps x {1} seeds x 2 seatings = {2} games, {3}-turn cap.".format(
            len(spec["maps"]), len(spec["seeds"]), agg["games"], spec["turn_limit"]
        ),
        "",
        "## Outcomes (dimension 2)",
        "",
        "| Policy | Games | Wins | Losses | Draws | Errors | Win rate | Mean score diff |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name in names:
        o = pol[name]["overall"]
        lines.append(
            "| {0} | {games} | {wins} | {losses} | {draws} | {errors} | {1} | {score_diff_mean:+.2f} |".format(
                name, _rate(o["win_rate"]), **o
            )
        )
    lines += [
        "",
        "| Policy | Seat | Games | Wins | Losses | Draws | Mean score diff |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for name in names:
        for seat, o in pol[name]["by_seat"].items():
            lines.append(
                "| {0} | {1} | {games} | {wins} | {losses} | {draws} | {score_diff_mean:+.2f} |".format(
                    name, seat, **o
                )
            )
    lines += [
        "",
        "Seat-swapped pairs: {0}".format(
            ", ".join("{0}: {1}".format(k, v) for k, v in agg["pairs"]["results"].items())
            or "none"
        ),
        "",
        "## Reliability (dimension 1)",
        "",
        "| Policy | Engine errors | Crashed | Timeout | Invalid status | Invalid orders | Ignored orders | Stderr lines |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name in names:
        r = pol[name]["reliability"]
        lines.append(
            "| {0} | {engine_error_games} | {crashed_games} | {timeout_games} | {invalid_status_games} | {invalid_orders} | {ignored_orders} | {stderr_lines} |".format(
                name, **r
            )
        )
    lines += [
        "",
        "## Growth, coverage, and survival (dimensions 3 to 5)",
        "",
        "| Policy | Mean peak ants | Mean final ants | Mean ant-turns | Mean food | Mean explored | Mean ant survival | Hills lost | Hills razed |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name in names:
        g, c, s = pol[name]["growth"], pol[name]["coverage"], pol[name]["survival"]
        lines.append(
            "| {0} | {1} | {2} | {3} | {4} | {5} | {6} | {7} | {8} |".format(
                name,
                g["mean_peak_ants"],
                g["mean_final_ants"],
                g["mean_ant_turns"],
                g["mean_food_gathered"],
                _rate(c["mean_explored_fraction"]),
                _rate(s["mean_ant_survival_rate"]),
                s["hills_lost"],
                s["opponent_hills_razed"],
            )
        )
    lines += [
        "",
        "## Games (dimensions 4 and 6)",
        "",
        "| Map | Size | Seed | player_0 | player_1 | Turns | Cutoff | Scores | player_0 result |",
        "|---|---|---:|---|---|---:|---|---|---|",
    ]
    for game in games:
        p0, p1 = game["players"]
        scores = (
            "error"
            if game["engine_error"]
            else "{0}-{1}".format(p0["score"], p1["score"])
        )
        lines.append(
            "| {0} | {1}x{2} | {3} | {4} | {5} | {6} | {7} | {8} | {9} |".format(
                game["map"],
                game["map_rows"],
                game["map_cols"],
                game["seed"],
                p0["policy"],
                p1["policy"],
                game["game_length"] if game["game_length"] is not None else "-",
                game["cutoff"] or "-",
                scores,
                p0["outcome"],
            )
        )
    lines += [
        "",
        "Cutoff reasons: {0}".format(
            ", ".join("{0}: {1}".format(k, v) for k, v in agg["cutoff_reasons"].items())
            or "none"
        ),
        "",
        "## Limitations",
        "",
    ]
    lines += ["- {0}".format(item) for item in spec["limitations"]]
    return "\n".join(lines) + "\n"


def render_readme(spec: Dict[str, Any], agg: Dict[str, Any], spec_link: str) -> str:
    a, b = (p.name for p in POLICIES)
    oa = agg["policies"][a]["overall"]
    return "\n".join(
        [
            "# Policy comparison packet: {0}".format(spec["benchmark_id"]),
            "",
            "This packet records a frozen, seat-swapped comparison of {0} and {1} at "
            "commit `{2}`.".format(a, b, spec["code_sha"]),
            "",
            "## Result",
            "",
            "{0} games, {1} engine errors. From {2}'s side: {3} wins, {4} losses, "
            "{5} draws, mean score differential {6:+.2f}. This is the complete observed "
            "result for this workload, not a general strength claim.".format(
                agg["games"],
                agg["engine_errors"],
                a,
                oa["wins"],
                oa["losses"],
                oa["draws"],
                oa["score_diff_mean"],
            ),
            "",
            "## Artifacts",
            "",
            "- [`{0}`]({0}) freezes code, maps, bots, hashes, seeds, rules, and limitations.".format(
                spec_link
            ),
            "- [`{0}`]({0}) is the runner's full output, including wall-clock durations "
            "and captured bot stderr.".format(RAW_NAME),
            "- [`{0}`]({0}) removes only `duration_s` and `stderr_excerpt`; compare it "
            "byte for byte when reproducing.".format(DETERMINISTIC_NAME),
            "- [`{0}`]({0}) summarizes outcomes, reliability, growth, coverage, and "
            "survival.".format(SUMMARY_NAME),
            "- [`{0}`]({0}) is the replay of the first game: `{1}`, seed {2}, "
            "{3} as player_0.".format(
                spec["representative_replay"]["path"],
                spec["representative_replay"]["map"],
                spec["representative_replay"]["seed"],
                spec["representative_replay"]["seating"][0],
            ),
            "- [`{0}`]({0}) records the toolchain without hostname or local paths.".format(
                ENVIRONMENT_NAME
            ),
            "- [`{0}`]({0}) hashes every other file here and the spec.".format(
                MANIFEST_NAME
            ),
            "",
            "## Reproduce",
            "",
            "From commit `{0}`:".format(spec["code_sha"]),
            "",
            "```bash",
            "uv sync --all-extras",
            spec["command"],
            "```",
            "",
            "Check the packet hashes with the same command plus `--verify`.",
            "",
        ]
    )


def build_manifest(
    spec: Dict[str, Any], results_dir: Path, spec_path: Path, files: Sequence[Path]
) -> Dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "benchmark_id": spec["benchmark_id"],
        "code_sha": spec["code_sha"],
        "benchmark_spec": {
            "path": display_path(spec_path),
            "bytes": spec_path.stat().st_size,
            "sha256": sha256_file(spec_path),
        },
        "artifacts": [
            {
                "path": f.relative_to(results_dir).as_posix(),
                "bytes": f.stat().st_size,
                "sha256": sha256_file(f),
            }
            for f in files
        ],
    }


def verify_packet(results_dir: Path, spec_path: Path) -> List[str]:
    """Return every hash or size mismatch between the manifest and the files."""
    manifest_path = results_dir / MANIFEST_NAME
    if not manifest_path.is_file():
        return ["missing {0}".format(MANIFEST_NAME)]
    manifest = json.loads(manifest_path.read_text())
    problems = []
    entries = [(spec_path, manifest["benchmark_spec"], "benchmark spec")]
    entries += [(results_dir / e["path"], e, e["path"]) for e in manifest["artifacts"]]
    for path, entry, label in entries:
        if not path.is_file():
            problems.append("missing {0}".format(label))
            continue
        if path.stat().st_size != entry["bytes"] or sha256_file(path) != entry["sha256"]:
            problems.append("hash mismatch: {0}".format(label))
    return problems


def default_spec_path(benchmark_id: str) -> Path:
    return REPO_ROOT / "benchmarks" / "{0}.json".format(benchmark_id)


def default_results_path(benchmark_id: str) -> Path:
    return REPO_ROOT / "results" / benchmark_id


def prepare_outputs(spec_path: Path, results_dir: Path, spec: Dict[str, Any], force: bool) -> None:
    """Refuse to replace a different frozen spec or packet unless forced."""
    if not force:
        if spec_path.exists():
            # worktree_clean flips once a packet is written inside the
            # checkout, so it is provenance, not part of the frozen workload.
            existing = json.loads(spec_path.read_text())
            existing.pop("worktree_clean", None)
            frozen = {k: v for k, v in spec.items() if k != "worktree_clean"}
            if existing != frozen:
                raise ComparisonError(
                    "{0} already holds a different frozen spec; use a new "
                    "--benchmark-id or pass --force".format(display_path(spec_path))
                )
        if results_dir.exists() and any(results_dir.iterdir()):
            raise ComparisonError(
                "{0} is not empty; pass --force to replace the packet".format(
                    display_path(results_dir)
                )
            )
    replay_dir = results_dir / REPLAY_DIR
    if replay_dir.is_dir():
        for stale in replay_dir.glob("*.replay"):
            stale.unlink()


def run_comparison(args: argparse.Namespace) -> Tuple[Dict[str, Any], List[str]]:
    maps = resolve_maps(args.maps)
    code_sha = resolve_code_sha(args.code_sha)
    spec = build_spec(args, maps, code_sha)
    spec_path, results_dir = args.spec_path, args.results_path
    prepare_outputs(spec_path, results_dir, spec, args.force)
    write_json(spec_path, spec)

    games = []
    replay_file = results_dir / spec["representative_replay"]["path"]
    representative = (maps[0], args.seed_list[0], seatings()[0])
    total = spec["games"]
    for map_path in maps:
        for seed in args.seed_list:
            for seating in seatings():
                run = play_game(
                    map_path=map_path, seed=seed, seating=seating, turns=args.turns
                )
                result = run.result
                record = build_game_record(
                    result=result,
                    logs=run.logs,
                    duration_s=run.duration_s,
                    map_path=map_path,
                    seed=seed,
                    seating=seating,
                    turn_limit=args.turns,
                )
                games.append(record)
                if (map_path, seed, seating) == representative:
                    replay = {k: v for k, v in result.items() if k != "errors"}
                    replay["playernames"] = [p.name for p in seating]
                    write_json(replay_file, replay)
                print(
                    "[{0}/{1}] {2} seed={3} {4} vs {5}: turns={6} scores={7} {8}".format(
                        len(games),
                        total,
                        record["map"],
                        seed,
                        seating[0].name,
                        seating[1].name,
                        record["game_length"],
                        "-".join(str(p.get("score", "?")) for p in record["players"]),
                        record["engine_error"] or record["cutoff"],
                    ),
                    flush=True,
                )

    agg = aggregate(games)
    raw = {
        "schema_version": SCHEMA_VERSION,
        "benchmark_id": spec["benchmark_id"],
        "code_sha": code_sha,
        "spec_sha256": sha256_file(spec_path),
        "aggregate": agg,
        "pairs": pair_results(games),
        "games": games,
    }
    files = [
        results_dir / RAW_NAME,
        results_dir / DETERMINISTIC_NAME,
        results_dir / SUMMARY_NAME,
        results_dir / ENVIRONMENT_NAME,
        results_dir / README_NAME,
    ]
    write_json(files[0], raw)
    write_json(files[1], deterministic_projection(raw))
    files[2].write_text(render_summary(spec, agg, games))
    write_json(files[3], environment_info(spec["benchmark_id"], code_sha))
    spec_link = Path(os.path.relpath(spec_path.resolve(), results_dir.resolve())).as_posix()
    files[4].write_text(render_readme(spec, agg, spec_link))
    if replay_file.is_file():
        files.append(replay_file)
    write_json(results_dir / MANIFEST_NAME, build_manifest(spec, results_dir, spec_path, files))
    return raw, verify_packet(results_dir, spec_path)


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Frozen, seat-swapped AdvancedBot versus InfluenceBot comparison."
    )
    parser.add_argument("--benchmark-id", default=DEFAULT_BENCHMARK_ID)
    parser.add_argument(
        "--maps", nargs="+", default=list(DEFAULT_MAPS), help="2-player map paths"
    )
    parser.add_argument(
        "--seeds",
        default=",".join(str(s) for s in DEFAULT_SEEDS),
        help="comma-separated integer seeds (default: %(default)s)",
    )
    parser.add_argument("--turns", type=int, default=DEFAULT_TURNS)
    parser.add_argument(
        "--code-sha", default=None, help="40-character commit id (default: git HEAD)"
    )
    parser.add_argument(
        "--spec-out", default=None, help="frozen spec path (default: benchmarks/<id>.json)"
    )
    parser.add_argument(
        "--results-dir", default=None, help="packet directory (default: results/<id>)"
    )
    parser.add_argument(
        "--force", action="store_true", help="replace an existing spec and packet"
    )
    parser.add_argument(
        "--verify", action="store_true", help="only check an existing packet's hashes"
    )
    args = parser.parse_args(argv)
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*$", args.benchmark_id):
        parser.error("--benchmark-id may use letters, digits, '.', '_' and '-' only")
    if args.turns < 1:
        parser.error("--turns must be positive")
    try:
        args.seed_list = parse_seeds(args.seeds)
    except ComparisonError as exc:
        parser.error(str(exc))
    args.spec_path = (
        Path(args.spec_out).resolve() if args.spec_out else default_spec_path(args.benchmark_id)
    )
    args.results_path = (
        Path(args.results_dir).resolve()
        if args.results_dir
        else default_results_path(args.benchmark_id)
    )
    return args


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    if args.verify:
        problems = verify_packet(args.results_path, args.spec_path)
        for problem in problems:
            print(problem, file=sys.stderr)
        print("packet verified" if not problems else "packet verification failed")
        return 1 if problems else 0
    try:
        raw, problems = run_comparison(args)
    except ComparisonError as exc:
        print("error: {0}".format(exc), file=sys.stderr)
        return 2
    agg = raw["aggregate"]
    for name in (p.name for p in POLICIES):
        o = agg["policies"][name]["overall"]
        print(
            "{0}: {1}W {2}L {3}D {4}E, mean score diff {5:+.2f}".format(
                name, o["wins"], o["losses"], o["draws"], o["errors"], o["score_diff_mean"]
            )
        )
    print("packet written to {0}".format(display_path(args.results_path)))
    if problems:
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
