#!/usr/bin/env sh
# Play one four-player game (HunterBot, LeftyBot, HunterBot and src/bots/bot.py)
# and open its replay when it ends. Extra playgame options go first, e.g.
#   sh scripts/play_one_game.sh --turns 200 --nolaunch
set -eu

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
PYQ=$(shquote "$PY")
BOTS=src/sample_bots/python

"$PY" src/tools/playgame.py --player_seed 42 --end_wait=0.25 --verbose \
    --log_dir game_logs --turns 1000 --map_file maps/maze/maze_04p_01.map "$@" \
    "$PYQ $BOTS/HunterBot.py" \
    "$PYQ $BOTS/LeftyBot.py" \
    "$PYQ $BOTS/HunterBot.py" \
    "$PYQ src/bots/bot.py"
