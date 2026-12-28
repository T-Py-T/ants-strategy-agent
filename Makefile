# ants-strategy-agent testing Makefile
# Provides easy commands for testing your bot against various opponents

SEED ?= 42

# Interpreter for the engine, benchmarks, visualizer and pytest: the uv venv
# when `uv sync` has created it, otherwise python3 from PATH. Recipes quote it.
# Bot commands keep plain python3 because the engine starts each bot from the
# bot's own directory, where the relative venv path would not resolve.
PYTHON_BIN := $(shell test -x .venv/bin/python && echo .venv/bin/python || echo python3)

.PHONY: help install install-uv pytest pytest-quick pytest-coverage \
	docker-build docker-test docker-run \
	test test-quick test-full test-self test-vs-lefty test-vs-advanced \
	test-vs-java test-ultimate test-against-samples test-against-random \
	test-against-hunter test-against-greedy test-against-lefty test-vs-xathis \
	test-influence test-influence-vs-current test-influence-vs-xathis \
	test-probabilistic test-prob-random test-prob-hunter test-prob-greedy \
	test-prob-lefty test-visualize visualize-evidence visualize-latest \
	stats stats-json stats-quick stats-full stats-parallel stats-fast \
	stats-massive install-analysis analyze benchmark benchmark-quick \
	benchmark-xathis benchmark-influence validate clean

# Default target
help:
	@echo "ants-strategy-agent testing commands:"
	@echo ""
	@echo "Setup:"
	@echo "  install          Install all Python dependencies (prefers uv, falls back to pip)"
	@echo "  install-uv       Install uv itself if not already on PATH"
	@echo "  docker-build     Build Docker image for testing"
	@echo ""
	@echo "Unit tests:"
	@echo "  pytest           Run the full unit-test suite (recommended pre-commit gate)"
	@echo "  pytest-quick     Run only fast unit tests (skip subprocess-bot tests)"
	@echo "  pytest-coverage  Run pytest with coverage report"
	@echo ""
	@echo "Integration testing:"
	@echo "  test             Run quick game (30 turns, 2 players)"
	@echo "  test-quick       Run quick game with your bot vs random"
	@echo "  test-full        Run full game (1000 turns, 4 players)"
	@echo "  test-self        Test your bot against itself (4 players)"
	@echo "  test-against-samples  Test against all sample bots"
	@echo "  test-probabilistic   Run PROB_GAMES (default 10) games per opponent"
	@echo "  test-against-random   Test against RandomBot"
	@echo "  test-against-hunter   Test against HunterBot"
	@echo "  test-against-greedy   Test against GreedyBot"
	@echo "  test-against-lefty    Test against LeftyBot"
	@echo "  test-vs-xathis        Test against the partial Xathis reimplementation"
	@echo "  test-influence        Test the recovered InfluenceBot against RandomBot"
	@echo "  test-influence-vs-current  Compare InfluenceBot with the current default"
	@echo "  test-influence-vs-xathis   Compare InfluenceBot with partial Xathis"
	@echo ""
	@echo "Statistical Analysis:"
	@echo "  stats            Run statistical analysis (default: 10 games, 1000 turns)"
	@echo "  stats-json       Run JSON-based statistical analysis (default: 10 games, 1000 turns)"
	@echo "  stats-parallel   Run parallel statistical analysis (default: 100 games, 10 parallel)"
	@echo "  stats GAMES=5 TURNS=500    Run with custom parameters"
	@echo "  stats-json GAMES=20 TURNS=2000  Run JSON analysis with custom parameters"
	@echo "  stats-parallel GAMES=500 PARALLEL=20  Run parallel analysis with custom parameters"
	@echo ""
	@echo "Analysis:"
	@echo "  analyze            Fast analysis (20 games + stats)"
	@echo "  validate           Validate raw outputs against fast analysis"
	@echo ""
	@echo "Visualization:"
	@echo "  test-visualize   Run test with live visualization"
	@echo "  visualize-evidence Open the retained sample replay"
	@echo "  visualize-latest Visualize the most recent game replay"
	@echo ""
	@echo "Docker:"
	@echo "  docker-test      Run tests in Docker container"
	@echo "  docker-run       Run interactive Docker container"
	@echo ""
	@echo "Cleanup:"
	@echo "  clean            Clean game logs and temporary files"

# Install dependencies. Prefers `uv sync --all-extras` (the canonical
# workflow — installs the project + all extras into ./.venv from
# pyproject.toml + uv.lock). Falls back to `pip install -e .[dev]` if uv
# isn't on PATH. Avoids `--break-system-packages` so we don't trample on
# system Python (PEP 668).
install:
	@if command -v uv >/dev/null 2>&1; then \
		echo "Installing via uv (./.venv)..."; \
		uv sync --all-extras; \
	else \
		echo "uv not found; falling back to pip install -e .[dev]"; \
		echo "Tip: 'make install-uv' will install uv for you."; \
		python3 -m pip install --upgrade pip; \
		python3 -m pip install -e ".[dev]"; \
	fi

# Install uv itself (works on macOS/Linux). On Windows use the documented
# PowerShell installer instead.
install-uv:
	@if command -v uv >/dev/null 2>&1; then \
		echo "uv already installed: $$(uv --version)"; \
	else \
		echo "Installing uv..."; \
		curl -LsSf https://astral.sh/uv/install.sh | sh; \
	fi

PYTEST_BIN := "$(PYTHON_BIN)" -m pytest

# Run the full pytest suite (unit tests under tests/).
pytest:
	@echo "Running pytest suite..."
	@$(PYTEST_BIN)

# Run only the fast tests; skip subprocess-spawning sample-bot tests.
pytest-quick:
	@echo "Running fast unit tests..."
	@$(PYTEST_BIN) --ignore=tests/test_sample_bots.py

# Run pytest with coverage reporting. Requires the [test] extra (pytest-cov).
pytest-coverage:
	@echo "Running pytest with coverage..."
	@$(PYTEST_BIN) --cov=src --cov=scripts --cov-report=term-missing

# Resolve which container engine to use. Prefer podman when present,
# otherwise docker. Override with `make docker-test CONTAINER_ENGINE=docker`.
CONTAINER_ENGINE ?= $(shell command -v podman >/dev/null 2>&1 && echo podman || echo docker)

# Build container image
docker-build:
	$(CONTAINER_ENGINE) build -t ants-strategy-agent .

# Run tests in a container
docker-test:
	$(CONTAINER_ENGINE) run --rm -v "$(PWD)/game_logs:/app/game_logs" ants-strategy-agent make test

# Run interactive container
docker-run:
	$(CONTAINER_ENGINE) run -it --rm -v "$(PWD):/app" -w /app ants-strategy-agent /bin/bash

# Quick test (30 turns, 2 players)
test:
	@echo "Running quick test (30 turns, 2 players)..."
	PYTHONPATH=. "$(PYTHON_BIN)" src/tools/playgame.py \
		--engine_seed $(SEED) \
		--player_seed $(SEED) \
		--end_wait=0.25 \
		--verbose \
		--log_dir game_logs \
		--turns 30 \
		--map_file maps/maze/maze_02p_01.map \
		"python3 src/bots/bot.py" \
		"python3 src/sample_bots/python/RandomBot.py"

# Quick test with your bot vs random
test-quick: test

# Full test (1000 turns, 4 players)
test-full:
	@echo "Running full test (1000 turns, 4 players)..."
	PYTHONPATH=. "$(PYTHON_BIN)" src/tools/playgame.py \
		--player_seed 42 \
		--end_wait=0.25 \
		--verbose \
		--log_dir game_logs \
		--turns 1000 \
		--map_file maps/maze/maze_04p_01.map \
		"python3 src/bots/bot.py" \
		"python3 src/sample_bots/python/RandomBot.py" \
		"python3 src/sample_bots/python/HunterBot.py" \
		"python3 src/sample_bots/python/GreedyBot.py"

# Test your bot against itself (4 players)
test-self:
	@echo "Testing bot against itself (4 players)..."
	PYTHONPATH=. "$(PYTHON_BIN)" src/tools/playgame.py \
		--player_seed 42 \
		--end_wait=0.25 \
		--verbose \
		--log_dir game_logs \
		--turns 1000 \
		--map_file maps/maze/maze_04p_01.map \
		"python3 src/bots/bot.py" \
		"python3 src/bots/bot.py" \
		"python3 src/bots/bot.py" \
		"python3 src/bots/bot.py"

# Advanced test - vs LeftyBot (wall-following strategy)
test-vs-lefty:
	@echo "Testing vs LeftyBot (wall-following strategy)..."
	PYTHONPATH=. "$(PYTHON_BIN)" src/tools/playgame.py \
		--player_seed 42 \
		--end_wait=0.25 \
		--verbose \
		--log_dir game_logs \
		--turns 500 \
		--map_file maps/maze/maze_02p_01.map \
		"python3 src/bots/bot.py" \
		"python3 src/sample_bots/python/LeftyBot.py"

# Advanced test - vs multiple advanced bots
test-vs-advanced:
	@echo "Testing vs multiple advanced bots..."
	PYTHONPATH=. "$(PYTHON_BIN)" src/tools/playgame.py \
		--player_seed 42 \
		--end_wait=0.25 \
		--verbose \
		--log_dir game_logs \
		--turns 1000 \
		--map_file maps/maze/maze_04p_01.map \
		"python3 src/bots/bot.py" \
		"python3 src/sample_bots/python/LeftyBot.py" \
		"python3 src/sample_bots/python/HunterBot.py" \
		"python3 src/sample_bots/python/GreedyBot.py"

# Challenge test - vs Java HunterBot (compiled)
test-vs-java:
	@echo "Testing vs Java HunterBot..."
	cd src/sample_bots/java && make
	PYTHONPATH=. "$(PYTHON_BIN)" src/tools/playgame.py \
		--player_seed 42 \
		--end_wait=0.25 \
		--verbose \
		--log_dir game_logs \
		--turns 500 \
		--map_file maps/maze/maze_02p_01.map \
		"python3 src/bots/bot.py" \
		"java -cp src/sample_bots/java HunterBot"

# Ultimate challenge - all advanced bots
test-ultimate:
	@echo "Ultimate challenge - vs all advanced bots..."
	cd src/sample_bots/java && make
	PYTHONPATH=. "$(PYTHON_BIN)" src/tools/playgame.py \
		--player_seed 42 \
		--end_wait=0.25 \
		--verbose \
		--log_dir game_logs \
		--turns 1000 \
		--map_file maps/maze/maze_04p_01.map \
		"python3 src/bots/bot.py" \
		"python3 src/sample_bots/python/LeftyBot.py" \
		"python3 src/sample_bots/python/HunterBot.py" \
		"java -cp src/sample_bots/java HunterBot"

# Test against RandomBot
test-against-random:
	@echo "Testing against RandomBot..."
	PYTHONPATH=. "$(PYTHON_BIN)" src/tools/playgame.py \
		--player_seed 42 \
		--end_wait=0.25 \
		--verbose \
		--log_dir game_logs \
		--turns 1000 \
		--map_file maps/maze/maze_02p_01.map \
		"python3 src/bots/bot.py" \
		"python3 src/sample_bots/python/RandomBot.py"

# Test against HunterBot
test-against-hunter:
	@echo "Testing against HunterBot..."
	PYTHONPATH=. "$(PYTHON_BIN)" src/tools/playgame.py \
		--player_seed 42 \
		--end_wait=0.25 \
		--verbose \
		--log_dir game_logs \
		--turns 1000 \
		--map_file maps/maze/maze_02p_01.map \
		"python3 src/bots/bot.py" \
		"python3 src/sample_bots/python/HunterBot.py"

# Test against GreedyBot
test-against-greedy:
	@echo "Testing against GreedyBot..."
	PYTHONPATH=. "$(PYTHON_BIN)" src/tools/playgame.py \
		--player_seed 42 \
		--end_wait=0.25 \
		--verbose \
		--log_dir game_logs \
		--turns 1000 \
		--map_file maps/maze/maze_02p_01.map \
		"python3 src/bots/bot.py" \
		"python3 src/sample_bots/python/GreedyBot.py"

# Test against the partial Python reimplementation of Xathis. The preserved
# winning Java source is under docs/reference/xathis/; this opponent is not
# validated as strategically equivalent to it.
test-vs-xathis:
	@echo "Testing vs the partial Xathis reimplementation..."
	PYTHONPATH=. "$(PYTHON_BIN)" src/tools/playgame.py \
		--engine_seed $(SEED) \
		--player_seed $(SEED) \
		--end_wait=0.25 \
		--verbose \
		--log_dir game_logs \
		--turns 1000 \
		--map_file maps/maze/maze_02p_01.map \
		"python3 src/bots/bot.py" \
		"python3 src/bots/xathis_bot.py"

# Recovered influence-map baseline. The original strategy is credited in the
# module and docs/STRATEGY_LINEAGE.md; these targets exercise its current
# protocol adapter without changing the default bot.
test-influence:
	@echo "Testing recovered InfluenceBot against RandomBot..."
	PYTHONPATH=. "$(PYTHON_BIN)" src/tools/playgame.py \
		--engine_seed $(SEED) \
		--player_seed $(SEED) \
		--end_wait=0.25 \
		--verbose \
		--log_dir game_logs \
		--turns 1000 \
		--map_file maps/maze/maze_02p_01.map \
		"python3 src/bots/influence_bot.py" \
		"python3 src/sample_bots/python/RandomBot.py"

test-influence-vs-current:
	@echo "Testing recovered InfluenceBot against the current AdvancedBot..."
	PYTHONPATH=. "$(PYTHON_BIN)" src/tools/playgame.py \
		--engine_seed $(SEED) \
		--player_seed $(SEED) \
		--end_wait=0.25 \
		--verbose \
		--log_dir game_logs \
		--turns 1000 \
		--map_file maps/maze/maze_02p_01.map \
		"python3 src/bots/influence_bot.py" \
		"python3 src/bots/bot.py"

test-influence-vs-xathis:
	@echo "Testing recovered InfluenceBot against partial Xathis..."
	PYTHONPATH=. "$(PYTHON_BIN)" src/tools/playgame.py \
		--engine_seed $(SEED) \
		--player_seed $(SEED) \
		--end_wait=0.25 \
		--verbose \
		--log_dir game_logs \
		--turns 1000 \
		--map_file maps/maze/maze_02p_01.map \
		"python3 src/bots/influence_bot.py" \
		"python3 src/bots/xathis_bot.py"

# Test against LeftyBot
test-against-lefty:
	@echo "Testing against LeftyBot..."
	PYTHONPATH=. "$(PYTHON_BIN)" src/tools/playgame.py \
		--player_seed 42 \
		--end_wait=0.25 \
		--verbose \
		--log_dir game_logs \
		--turns 1000 \
		--map_file maps/maze/maze_02p_01.map \
		"python3 src/bots/bot.py" \
		"python3 src/sample_bots/python/LeftyBot.py"

# Test against all sample bots
test-against-samples:
	@echo "Testing against all sample bots..."
	@$(MAKE) test-against-random
	@$(MAKE) test-against-hunter
	@$(MAKE) test-against-greedy
	@$(MAKE) test-against-lefty

# Probabilistic testing - run multiple games and calculate success rates
test-probabilistic:
	@echo "Running probabilistic testing ($(PROB_GAMES) games per opponent)..."
	@echo "=================================================="
	@$(MAKE) test-prob-random 2>/dev/null
	@$(MAKE) test-prob-hunter 2>/dev/null
	@$(MAKE) test-prob-greedy 2>/dev/null
	@$(MAKE) test-prob-lefty 2>/dev/null
	@echo "=================================================="
	@echo "Probabilistic testing complete!"

# Probabilistic testing settings. Game i of a run uses seed PROB_SEED + i for
# both the engine and the players, so any run can be repeated exactly (POSIX
# sh, which make uses, has no $RANDOM). PLAYGAME is the engine command.
PROB_GAMES ?= 10
PROB_TURNS ?= 1000
PROB_SEED ?= $(SEED)
PROB_MAP ?= maps/maze/maze_02p_01.map
PLAYGAME ?= "$(PYTHON_BIN)" src/tools/playgame.py

# Play PROB_GAMES games of bot.py (player_0) against sample bot $(1)
# (player_1). The outcome comes from the winner field of the engine's RESULT
# line; a game with no RESULT line or winner=error counts as an error, never
# as a draw.
define prob_games
@echo "Testing vs $(1) ($(PROB_GAMES) games, $(PROB_TURNS) turns)..."
@wins=0; losses=0; draws=0; errors=0; \
for i in $$(seq 1 $(PROB_GAMES)); do \
	seed=$$(($(PROB_SEED) + $$i)); \
	line=$$(PYTHONPATH=. $(PLAYGAME) \
		--engine_seed $$seed \
		--player_seed $$seed \
		--end_wait=0.0 \
		--log_dir game_logs \
		--turns $(PROB_TURNS) \
		--map_file "$(PROB_MAP)" \
		"python3 src/bots/bot.py" \
		"python3 src/sample_bots/python/$(1).py" 2>/dev/null | \
		grep '^RESULT ' | tail -n 1); \
	winner=$$(printf '%s\n' "$$line" | sed -n 's/.* winner=\([^ ]*\) .*/\1/p'); \
	ours=$$(printf '%s\n' "$$line" | sed -n 's/.* player_0=[^ ]*:rank=[^,]*,score=\([^,]*\),.*/\1/p'); \
	theirs=$$(printf '%s\n' "$$line" | sed -n 's/.* player_1=[^ ]*:rank=[^,]*,score=\([^,]*\),.*/\1/p'); \
	case "$$winner" in \
		player_0) outcome=win; wins=$$((wins + 1)) ;; \
		player_1) outcome=loss; losses=$$((losses + 1)) ;; \
		tie\(*) outcome=draw; draws=$$((draws + 1)) ;; \
		*) outcome=error; errors=$$((errors + 1)) ;; \
	esac; \
	echo "  Game $$i/$(PROB_GAMES) seed=$$seed: $$outcome (score $${ours:-?}-$${theirs:-?}, winner=$${winner:-none})"; \
done; \
rate=$$(awk -v w=$$wins -v n=$(PROB_GAMES) 'BEGIN { printf "%.1f", (n > 0 ? w * 100 / n : 0) }'); \
echo "$(1): $$wins wins, $$losses losses, $$draws draws, $$errors errors ($$rate% win rate)"
endef

test-prob-random:
	$(call prob_games,RandomBot)

test-prob-hunter:
	$(call prob_games,HunterBot)

test-prob-greedy:
	$(call prob_games,GreedyBot)

test-prob-lefty:
	$(call prob_games,LeftyBot)

# Test with live visualization
test-visualize:
	@echo "Running test with live visualization..."
	PYTHONPATH=. "$(PYTHON_BIN)" src/tools/playgame.py \
		-So \
		--player_seed 42 \
		--end_wait=0.25 \
		--verbose \
		--log_dir game_logs \
		--turns 1000 \
		--map_file maps/maze/maze_04p_01.map \
		"python3 src/bots/bot.py" \
		"python3 src/sample_bots/python/RandomBot.py" \
		"python3 src/sample_bots/python/HunterBot.py" \
		"python3 src/sample_bots/python/GreedyBot.py" | \
	java -jar visualizer/visualizer.jar

# Open the retained current-SHA replay used by the public evidence packet.
visualize-evidence:
	@echo "Opening retained evidence replay..."
	@"$(PYTHON_BIN)" visualizer/visualize_locally.py \
		results/current-evidence-v1/replay/four-player-final.replay

# Visualize the most recent game replay
visualize-latest:
	@echo "Visualizing latest game replay..."
	@LATEST_REPLAY=$$(ls -t game_logs/*.replay 2>/dev/null | head -1); \
	if [ -n "$$LATEST_REPLAY" ]; then \
		"$(PYTHON_BIN)" visualizer/visualize_locally.py "$$LATEST_REPLAY"; \
	else \
		echo "No replay files found in game_logs/"; \
	fi

# Statistical Analysis Commands
# Default values
GAMES ?= 10
TURNS ?= 1000

# Run statistical analysis with customizable parameters
stats:
	@echo "Running statistical analysis..."
	@echo "Games per opponent: $(GAMES)"
	@echo "Turns per game: $(TURNS)"
	@echo ""
	@GAMES_PER_TEST=$(GAMES) ./scripts/run_statistics.sh

# Run JSON-based statistical analysis with customizable parameters
stats-json:
	@echo "Running JSON-based statistical analysis..."
	@echo "Games per opponent: $(GAMES)"
	@echo "Turns per game: $(TURNS)"
	@echo ""
	@GAMES_PER_TEST=$(GAMES) TURNS_PER_GAME=$(TURNS) ./scripts/run_statistics_json.sh

# Quick statistical analysis (5 games, 500 turns)
stats-quick:
	@echo "Running quick statistical analysis..."
	@$(MAKE) stats GAMES=5 TURNS=500

# full statistical analysis (20 games, 2000 turns)
stats-full:
	@echo "Running full statistical analysis..."
	@$(MAKE) stats-json GAMES=20 TURNS=2000

# Run parallel statistical analysis with customizable parameters
stats-parallel:
	@echo "Running parallel statistical analysis..."
	@echo "Games per opponent: $(GAMES)"
	@echo "Turns per game: $(TURNS)"
	@echo "Max parallel: $(PARALLEL)"
	@echo ""
	@GAMES_PER_TEST=$(GAMES) TURNS_PER_GAME=$(TURNS) MAX_PARALLEL=$(PARALLEL) ./scripts/run_parallel_stats.sh

# High-speed parallel analysis (500 games, 20 parallel)
stats-fast:
	@echo "Running high-speed parallel analysis..."
	@$(MAKE) stats-parallel GAMES=500 PARALLEL=20

# Massive parallel analysis (1000 games, 50 parallel)
stats-massive:
	@echo "Running massive parallel analysis..."
	@$(MAKE) stats-parallel GAMES=1000 PARALLEL=50

# Analysis Commands
# Install analysis dependencies
install-analysis:
	@echo "Installing analysis dependencies with uv..."
	uv add pandas numpy matplotlib seaborn scipy

# Fast analysis (20 games + stats)
analyze:
	@echo "Running fast analysis (20 games + stats)..."
	@$(MAKE) stats-json GAMES=20
	@echo "Analyzing results..."
	uv run python scripts/analyze_results.py --file parallel_statistics.json

# Run the full benchmark suite (delegates to scripts/benchmark.py).
# The legacy bash version (scripts/benchmark.sh) had a broken score-parsing
# path that reported every game as a draw; the Python rewrite parses the
# stable RESULT line emitted by playgame.py.
benchmark:
	@echo "Running benchmark suite (5 games / matchup, 1000-turn cap)..."
	@"$(PYTHON_BIN)" scripts/benchmark.py --seed $(SEED)

# Fast smoke-benchmark — 2 games per matchup, 200-turn cap (~30s total).
# Useful in CI / sanity checks.
benchmark-quick:
	@echo "Running quick benchmark (2 games / matchup, 200-turn cap)..."
	@"$(PYTHON_BIN)" scripts/benchmark.py --quick --seed $(SEED)

# Run the benchmark suite using the partial Xathis reimplementation as the bot
# under test, providing a regression baseline for its implemented phases.
benchmark-xathis:
	@echo "Running benchmark with XathisBot as the bot under test..."
	@"$(PYTHON_BIN)" scripts/benchmark.py --bot src/bots/xathis_bot.py --seed $(SEED)

# Repeated local comparison for the recovered influence-map baseline.
benchmark-influence:
	@echo "Running benchmark with InfluenceBot as the bot under test..."
	@"$(PYTHON_BIN)" scripts/benchmark.py --bot src/bots/influence_bot.py --seed $(SEED)

# Validate raw against fast output
validate:
	@echo "Validating raw outputs against fast analysis..."
	@$(MAKE) stats-json GAMES=20
	uv run python scripts/analyze_results.py --file parallel_statistics.json --validate --sample-size 5

# Clean up game logs and temporary files
clean:
	@echo "Cleaning up game logs and temporary files..."
	rm -rf game_logs/*.replay
	rm -rf game_logs/*.html
	rm -rf __pycache__
	rm -rf src/__pycache__
	rm -rf src/ants/__pycache__
	rm -rf src/bots/__pycache__
	rm -rf src/tools/__pycache__
	rm -rf src/sample_bots/__pycache__
	rm -rf visualizer/__pycache__
