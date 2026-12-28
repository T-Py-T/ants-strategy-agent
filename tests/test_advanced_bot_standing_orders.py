"""AdvancedBot against the real engine when an ant dies on a standing order.

Intent source: in the seat-swapped AdvancedBot versus InfluenceBot comparison
(``results/policy-comparison-v1/``), the engine rejected 132 AdvancedBot
orders as "not player ant". Each run of rejections started on the square where
an AdvancedBot ant had died the turn before and stepped along its route,
because the bot kept reissuing the dead ant's standing order. The bot must
send no order the engine rejects in that case.

The test plays turns in-process the way ``src/ants/engine.py::run_game`` does:
the engine renders player 0's state, the bot's own ``Ants`` helper parses it,
and the engine validates the orders the bot writes.
"""

from __future__ import annotations

import contextlib
import io

from ants.ants import Ants as Engine
from bots.ants import Ants as BotHelper
from tests.test_advanced_bot import AdvancedBot

# Player 0 (AdvancedBot) has ant "A" on its hill at (8, 5) and ant "a" at
# (8, 2); food "*" sits at (3, 5). Player 1 holds two ants "b" at (5, 4) and
# (5, 6) and a hill "1" at (8, 21), out of player 0's view. The ant on the
# hill steps north to (7, 5) toward the food, where both "b" ants are within
# attackradius2 5, so the engine kills it in the same turn. The food stays in
# view of the ant at (8, 2), so the dead ant's standing order still looks valid.
SCENARIO_MAP = """\
rows 12
cols 32
players 2
m ................................
m ................................
m ................................
m .....*..........................
m ................................
m ....b.b.........................
m ................................
m ................................
m ..a..A...............1..........
m ................................
m ................................
m ................................
"""

# The comparison's frozen rules (benchmarks/policy-comparison-v1.json), with
# random food turned off so only the scenario's food exists.
GAME_OPTIONS = {
    "map": SCENARIO_MAP,
    "turns": 10,
    "loadtime": 3000,
    "turntime": 1000,
    "viewradius2": 77,
    "attackradius2": 5,
    "spawnradius2": 1,
    "attack": "focus",
    "food": "none",
    "engine_seed": 42,
    "player_seed": 42,
    "scenario": True,
}


def _bot_orders(bot: AdvancedBot, helper: BotHelper) -> list[str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        bot.do_turn(helper)
    return [line for line in out.getvalue().splitlines() if line.startswith("o ")]


def test_no_order_is_sent_for_an_ant_killed_on_a_standing_order() -> None:
    game = Engine(dict(GAME_OPTIONS))
    helper = BotHelper()
    helper.setup(game.get_player_start(0))
    game.start_game()
    bot = AdvancedBot()

    rejected = []
    for turn in range(1, 4):
        helper.update(game.get_player_state(0))
        orders = _bot_orders(bot, helper)
        game.start_turn()
        _, _, invalid = game.do_moves(0, orders)
        rejected += [(turn, line) for line in invalid]
        game.finish_turn()
        if turn == 1:
            # The scenario only tests the fix if the hill ant died here.
            assert [(ant.loc, ant.owner) for ant in game.killed_ants] == [((7, 5), 0)]

    assert rejected == []
