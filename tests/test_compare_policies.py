"""Tests for the frozen AdvancedBot versus InfluenceBot comparison runner.

Intent source: issue #120 and the six measurements listed under "What must be
measured before changing the default" in ``docs/STRATEGY_LINEAGE.md``:
reliability, seat-controlled outcomes, growth, coverage, survival and hill
outcomes, and provenance with replays. The hand-written replay below uses the
engine's exact replay layout so every expected number can be worked out from
the fixture by hand; the real-game tests check the reconstruction against the
engine's own state.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import platform
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
RUNNER = REPO_ROOT / "scripts" / "compare_policies.py"
MAZE_2P = "maps/maze/maze_02p_01.map"


@pytest.fixture(scope="module")
def cp():
    spec = importlib.util.spec_from_file_location("compare_policies_under_test", RUNNER)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["compare_policies_under_test"] = mod
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


# A 10x10 open map, viewradius2=1 (each ant sees a 5-square plus), 4 turns.
# Player 0: ants A0 (hill at 0,0) and A1 start; A1 moves east and dies on
# turn 3; A2 spawns on turn 2 from food gathered on turn 1. Player 1: one ant;
# its hill at 9,9 is razed on turn 3, its hill at 5,0 survives; it gathers
# food on turn 4.
def hand_result(scores=(3, 0), statuses=("survived", "survived")):
    return {
        "status": list(statuses),
        "playerturns": [4, 4],
        "score": list(scores),
        "rank": [sorted(scores, reverse=True).index(s) for s in scores],
        "game_length": 4,
        "replaydata": {
            "map": {"rows": 10, "cols": 10, "data": ["%" + "." * 9] + ["." * 10] * 9},
            "viewradius2": 1,
            "ants": [
                [0, 0, 0, 5, 0, "ee--"],
                [5, 5, 0, 3, 0, "s-e"],
                [0, 0, 2, 5, 0, "w-"],
                [9, 9, 0, 5, 1, "nn--"],
            ],
            "hills": [[0, 0, 0, 5], [9, 9, 1, 3], [5, 0, 1, 5]],
            "food": [[0, 2, 0, 1, 0], [4, 4, 0, 3], [6, 9, 1, 4, 1]],
            "scores": [[1, 1, 1, 3, 3], [1, 1, 1, 0, 0]],
            "hive_history": [[0, 1, 0, 0, 0], [0, 0, 0, 0, 1]],
            "cutoff": "turn limit reached",
            "winning_turn": 3,
            "ranking_turn": 3,
        },
    }


@pytest.fixture()
def hand_map(tmp_path):
    path = tmp_path / "hand_02p.map"
    path.write_text("rows 10\ncols 10\nplayers 2\n" + "m ..........\n" * 10)
    return path


QUIET_LOGS = [
    {
        "invalid_turns": 0,
        "invalid_orders": 0,
        "ignored_turns": 0,
        "ignored_orders": 0,
        "timeout_events": 0,
        "crash_events": 0,
        "stderr_lines": 0,
    }
] * 2


# ---------------------------------------------------------------------------
# Dimension 1: reliability
# ---------------------------------------------------------------------------


def test_action_log_counts_the_engine_error_stream(cp):
    log = cp.ActionLog()
    # The exact writes src/ants/engine.py makes, in order.
    log.write("turn %4d bot %s invalid actions:\n" % (7, 1))
    log.write("o 3 4 x\no 9 9 n\n")
    log.write("turn %4d bot %s ignored actions:\n" % (8, 1))
    log.write("o 1 1 n\n")
    log.write("turn %4d bot %s timed out\nTraceback (most recent call last):\n" % (9, 1))
    log.write("turn %4d bot %s crashed\n" % (10, 1))
    assert log.summary() == {
        "invalid_turns": 1,
        "invalid_orders": 2,
        "ignored_turns": 1,
        "ignored_orders": 1,
        "timeout_events": 1,
        "crash_events": 1,
        "stderr_lines": 1,
    }


def test_game_record_flags_timeout_and_crash_statuses(cp, hand_map):
    record = cp.build_game_record(
        result=hand_result(statuses=("timeout", "crashed 12")),
        logs=QUIET_LOGS,
        duration_s=1.0,
        map_path=hand_map,
        seed=1,
        seating=cp.seatings()[0],
        turn_limit=4,
    )
    first, second = (p["reliability"] for p in record["players"])
    assert (first["timed_out"], first["crashed"]) == (True, False)
    assert (second["timed_out"], second["crashed"]) == (False, True)


def test_engine_error_is_its_own_outcome_and_leaves_the_pair_incomplete(cp, hand_map):
    ok = cp.build_game_record(
        result=hand_result(scores=(3, 0)),
        logs=QUIET_LOGS,
        duration_s=1.0,
        map_path=hand_map,
        seed=4,
        seating=cp.seatings()[0],
        turn_limit=4,
    )
    broken = cp.build_game_record(
        result={"error": "RuntimeError: engine stopped"},
        logs=QUIET_LOGS,
        duration_s=1.0,
        map_path=hand_map,
        seed=4,
        seating=cp.seatings()[1],
        turn_limit=4,
    )
    agg = cp.aggregate([ok, broken])
    advanced = agg["policies"]["AdvancedBot"]
    assert agg["engine_errors"] == 1
    assert advanced["overall"]["errors"] == 1
    assert advanced["overall"]["wins"] == 1
    assert advanced["overall"]["win_rate"] == 1.0  # errors are not decided games
    assert advanced["reliability"]["engine_error_games"] == 1
    assert agg["pairs"]["results"] == {"incomplete": 1}


# ---------------------------------------------------------------------------
# Dimension 2: seat-swapped outcomes
# ---------------------------------------------------------------------------


def test_seat_swapped_outcomes_aggregate_by_policy_not_by_seat(cp, hand_map):
    advanced_first, influence_first = cp.seatings()

    def game(seed, seating, scores):
        return cp.build_game_record(
            result=hand_result(scores=scores),
            logs=QUIET_LOGS,
            duration_s=1.0,
            map_path=hand_map,
            seed=seed,
            seating=seating,
            turn_limit=4,
        )

    games = [
        game(1, advanced_first, (3, 0)),  # AdvancedBot wins from player_0
        game(1, influence_first, (0, 3)),  # AdvancedBot wins from player_1
        game(2, advanced_first, (3, 0)),  # AdvancedBot wins from player_0
        game(2, influence_first, (3, 0)),  # InfluenceBot wins from player_0
        game(3, advanced_first, (1, 1)),
        game(3, influence_first, (1, 1)),
    ]
    agg = cp.aggregate(games)
    advanced = agg["policies"]["AdvancedBot"]
    influence = agg["policies"]["InfluenceBot"]

    assert {k: advanced["overall"][k] for k in ("games", "wins", "losses", "draws")} == {
        "games": 6,
        "wins": 3,
        "losses": 1,
        "draws": 2,
    }
    assert advanced["overall"]["score_diff_total"] == 6
    assert advanced["overall"]["score_diff_mean"] == 1.0
    assert advanced["overall"]["win_rate"] == 0.5
    assert (advanced["by_seat"]["player_0"]["wins"], advanced["by_seat"]["player_0"]["draws"]) == (2, 1)
    assert (
        advanced["by_seat"]["player_1"]["wins"],
        advanced["by_seat"]["player_1"]["losses"],
        advanced["by_seat"]["player_1"]["draws"],
    ) == (1, 1, 1)
    assert (influence["overall"]["wins"], influence["overall"]["losses"]) == (1, 3)
    assert influence["overall"]["score_diff_total"] == -6
    assert agg["pairs"]["results"] == {"AdvancedBot sweep": 1, "level": 1, "split": 1}


# ---------------------------------------------------------------------------
# Dimensions 3 to 5: growth, coverage, survival, hills
# ---------------------------------------------------------------------------


def test_replay_metrics_for_the_hand_replay(cp):
    p0 = cp.extract_player_metrics(hand_result(), 0, turn_limit=4)
    assert p0["growth"] == {
        "initial_ants": 2,
        "ants_spawned": 3,
        "peak_ants": 3,
        "peak_ants_turn": 2,
        "final_ants": 2,
        "ant_turns": 11,
        "food_gathered": 1,
        "hive_peak": 1,
        "hive_final": 0,
        "score_peak": 3,
    }
    # Plus-shaped vision from (0,0) and (5,5) is 10 squares; moves to (0,1)
    # and (6,5) add 3 each, (0,2) adds 3, and A2 at (0,9) adds 3. A1's turn-3
    # move to (6,6) is excluded because it died that turn.
    assert p0["coverage"] == {
        "explored_squares": 22,
        "explored_fraction": 0.22,
        "squares_occupied": 6,
    }
    assert [t["explored_fraction"] for t in p0["timeline"]] == [0.1, 0.16, 0.19, 0.22, 0.22]
    assert [t["ants"] for t in p0["timeline"]] == [2, 2, 3, 2, 2]
    assert [t["food_gathered"] for t in p0["timeline"]] == [0, 1, 1, 1, 1]
    assert [t["score"] for t in p0["timeline"]] == [1, 1, 1, 3, 3]
    assert p0["survival"] == {
        "ants_lost": 1,
        "ant_survival_rate": 0.6667,
        "hills_owned": 1,
        "hills_lost": 0,
        "opponent_hills_razed": 1,
        "hill_outcome": "intact",
    }

    p1 = cp.extract_player_metrics(hand_result(), 1, turn_limit=4)
    assert (p1["growth"]["food_gathered"], p1["growth"]["hive_final"]) == (1, 1)
    assert p1["survival"]["hills_lost"] == 1
    assert p1["survival"]["hill_outcome"] == "partially_razed"


def test_game_record_reports_map_size_length_and_cutoff(cp, hand_map):
    record = cp.build_game_record(
        result=hand_result(),
        logs=QUIET_LOGS,
        duration_s=1.0,
        map_path=hand_map,
        seed=1,
        seating=cp.seatings()[1],
        turn_limit=4,
    )
    assert (record["map_rows"], record["map_cols"], record["land_squares"]) == (10, 10, 99)
    assert (record["game_length"], record["cutoff"], record["reached_turn_limit"]) == (
        4,
        "turn limit reached",
        True,
    )
    assert [(p["seat"], p["policy"]) for p in record["players"]] == [
        ("player_0", "InfluenceBot"),
        ("player_1", "AdvancedBot"),
    ]


def test_replay_reconstruction_matches_the_engine_state(cp):
    # A real game on the multi-hill map long enough for combat and growth.
    run = cp.play_game(
        map_path=REPO_ROOT / "maps" / "multi_hill_maze" / "maze_02p_01.map",
        seed=5,
        seating=cp.seatings()[0],
        turns=40,
    )
    assert "error" not in run.result
    for player in (0, 1):
        metrics = cp.extract_player_metrics(run.result, player, turn_limit=40)
        revealed = sum(sum(1 for seen in row if seen) for row in run.game.revealed[player])
        living = sum(1 for ant in run.game.current_ants.values() if ant.owner == player)
        assert metrics["coverage"]["explored_squares"] == revealed
        assert metrics["growth"]["final_ants"] == living
        growth = metrics["growth"]
        # Every spawned ant after the first per hill costs one gathered food.
        assert growth["food_gathered"] == (
            growth["ants_spawned"] - growth["initial_ants"] + growth["hive_final"]
        )


# ---------------------------------------------------------------------------
# Dimension 6: provenance, determinism, and the packet
# ---------------------------------------------------------------------------


def test_deterministic_projection_strips_only_timing_and_stderr(cp):
    raw = {
        "games": [
            {
                "duration_s": 2.5,
                "seed": 42,
                "players": [{"stderr_excerpt": "warn", "score": 3}],
            }
        ],
        "aggregate": {"mean_game_length": 300.0},
    }
    assert cp.deterministic_projection(raw) == {
        "games": [{"seed": 42, "players": [{"score": 3}]}],
        "aggregate": {"mean_game_length": 300.0},
    }
    assert raw["games"][0]["duration_s"] == 2.5


def test_bot_command_survives_an_interpreter_path_with_spaces(cp, monkeypatch):
    monkeypatch.setattr(cp.sys, "executable", "/opt/tool chain/bin/python 3")
    cwd, cmd = cp.bot_command(cp.POLICIES[1])
    assert shlex.split(cmd) == ["/opt/tool chain/bin/python 3", "influence_bot.py"]
    assert Path(cwd) == REPO_ROOT / "src" / "bots"


def test_cli_inputs_are_validated(cp):
    assert cp.parse_seeds("42, 101,202") == [42, 101, 202]
    for bad in ("", "4,x", "7,7"):
        with pytest.raises(cp.ComparisonError):
            cp.parse_seeds(bad)
    with pytest.raises(cp.ComparisonError):
        cp.resolve_code_sha("abc123")
    assert cp.resolve_code_sha("A" * 40) == "a" * 40
    with pytest.raises(cp.ComparisonError, match="2-player"):
        cp.resolve_maps(["maps/maze/maze_04p_01.map"])


def test_default_code_sha_is_git_head(cp):
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True
    )
    if head.returncode != 0:
        pytest.skip("not a git checkout")
    assert cp.resolve_code_sha(None) == head.stdout.strip()


def _run(cp, tmp_path, name, *extra):
    spec = tmp_path / name / "spec.json"
    packet = tmp_path / name / "packet"
    argv = [
        "--benchmark-id",
        "mini-test",
        "--maps",
        MAZE_2P,
        "--seeds",
        "42",
        "--turns",
        "10",
        "--code-sha",
        "0123456789abcdef0123456789abcdef01234567",
        "--spec-out",
        str(spec),
        "--results-dir",
        str(packet),
        *extra,
    ]
    return cp.main(argv), spec, packet, argv


def test_end_to_end_mini_comparison_writes_a_verifiable_packet(cp, tmp_path):
    code, spec_path, packet, argv = _run(cp, tmp_path, "first")
    assert code == 0

    spec = json.loads(spec_path.read_text())
    assert spec["code_sha"] == "0123456789abcdef0123456789abcdef01234567"
    assert spec["runner_sha256"] == hashlib.sha256(RUNNER.read_bytes()).hexdigest()
    assert spec["maps"][0]["path"] == MAZE_2P
    assert spec["maps"][0]["sha256"] == hashlib.sha256((REPO_ROOT / MAZE_2P).read_bytes()).hexdigest()
    assert {b["path"]: b["sha256"] for b in spec["bots"]} == {
        p: hashlib.sha256((REPO_ROOT / p).read_bytes()).hexdigest()
        for p in ("src/bots/bot.py", "src/bots/influence_bot.py")
    }
    assert (spec["seeds"], spec["turn_limit"], spec["seat_swap"]) == ([42], 10, True)

    raw = json.loads((packet / "comparison-raw.json").read_text())
    assert [g["seating"] for g in raw["games"]] == [
        ["AdvancedBot", "InfluenceBot"],
        ["InfluenceBot", "AdvancedBot"],
    ]
    for game in raw["games"]:
        assert game["engine_error"] is None
        assert game["game_length"] <= 10
        assert len(game["players"]) == 2
    deterministic = json.loads((packet / "deterministic-result.json").read_text())
    assert deterministic == cp.deterministic_projection(raw)

    # Issue #120 names the packet's replay file replay/representative.replay.
    assert spec["representative_replay"]["path"] == "replay/representative.replay"
    replay = json.loads((packet / spec["representative_replay"]["path"]).read_text())
    assert replay["replaydata"]["engine_seed"] == 42
    assert replay["playernames"] == ["AdvancedBot", "InfluenceBot"]

    leaks = [str(tmp_path), str(REPO_ROOT), str(Path.home()), platform.node()]
    for path in [spec_path, *packet.rglob("*")]:
        if path.is_file():
            text = path.read_text()
            assert not [leak for leak in leaks if leak and leak in text], path.name

    assert cp.verify_packet(packet, spec_path) == []
    assert cp.main([*argv, "--verify"]) == 0

    # A second run must not overwrite the frozen packet unless forced.
    assert cp.main(argv) == 2

    summary = packet / "comparison-summary.md"
    summary.write_text(summary.read_text() + "edited\n")
    assert cp.verify_packet(packet, spec_path) == ["hash mismatch: comparison-summary.md"]
    spec_path.unlink()
    assert "missing benchmark spec" in cp.verify_packet(packet, spec_path)
    assert cp.main([*argv, "--verify"]) == 1


def test_rerun_reproduces_the_deterministic_result(cp, tmp_path):
    assert _run(cp, tmp_path, "a")[0] == 0
    assert _run(cp, tmp_path, "b")[0] == 0
    first = (tmp_path / "a" / "packet" / "deterministic-result.json").read_bytes()
    second = (tmp_path / "b" / "packet" / "deterministic-result.json").read_bytes()
    assert first == second
