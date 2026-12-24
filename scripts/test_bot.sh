#!/usr/bin/env sh
# Play a bot against submission_test/TestBot.py on the submission test map with
# strict error checking. Bot paths are read from the repository root, e.g.
#   sh scripts/test_bot.sh "python3 src/bots/bot.py"
set -eu

if [ $# -lt 1 ]; then
    echo "usage: sh scripts/test_bot.sh \"<bot command>\"" >&2
    exit 2
fi

ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"

if [ -x .venv/bin/python ]; then
    PY="$ROOT/.venv/bin/python"
else
    PY=$(command -v python3)
fi

# playgame splits each bot command with shell rules, so the interpreter path
# is single-quoted to stay one word under a folder whose name has spaces.
shquote() {
    printf "'%s'" "$(printf '%s' "$1" | sed "s/'/'\\\\''/g")"
}

"$PY" src/tools/playgame.py --engine_seed 42 --player_seed 42 --food none \
    --end_wait=0.25 --verbose --log_dir game_logs --turns 30 \
    --map_file submission_test/test.map \
    "$1" "$(shquote "$PY") submission_test/TestBot.py" \
    --nolaunch -e --strict --capture_errors
