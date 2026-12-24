#!/usr/bin/env sh
# Play one four-player game of sample bots and watch it. The game streams into
# visualizer/visualizer.jar when that jar and java are present. The jar is not
# bundled, so otherwise playgame writes the replay to game_logs/ and opens it
# with visualizer/visualize_locally.py when the game ends. Extra playgame
# options go first; "--nolaunch --html replay.html" writes the replay page
# without opening a browser.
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

play() {
    "$PY" src/tools/playgame.py "$@" \
        "$PYQ $BOTS/HunterBot.py" \
        "$PYQ $BOTS/LeftyBot.py" \
        "$PYQ $BOTS/HunterBot.py" \
        "$PYQ $BOTS/LeftyBot.py"
}

if command -v java >/dev/null 2>&1 && [ -f visualizer/visualizer.jar ]; then
    play -So --player_seed 42 --end_wait=0.25 --verbose --log_dir game_logs \
        --turns 1000 --map_file maps/maze/maze_04p_01.map "$@" |
        java -jar visualizer/visualizer.jar
else
    echo "visualizer/visualizer.jar or java not found;" \
        "the replay opens with visualizer/visualize_locally.py instead" >&2
    play --player_seed 42 --end_wait=0.25 --verbose --log_dir game_logs \
        --turns 1000 --map_file maps/maze/maze_04p_01.map "$@"
fi
