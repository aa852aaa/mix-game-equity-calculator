"""CLI 主入口（用 click 框架）。

人類用法：
    poker-equity nlhe --p1 AsKs --p2 QcQd --board JsTd2c
    poker-equity lhe --p1 AsKs --p2 QcQd

AI 用法（加 --json）：
    poker-equity nlhe --p1 AsKs --p2 QcQd --json
"""

from __future__ import annotations

import sys

# Windows console 預設 cp950，會讓繁中亂碼。強制 UTF-8 輸出。
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except AttributeError:
        pass  # Python < 3.7 沒有 reconfigure

import click

from poker_equity import __version__
from poker_equity.core.output import (
    format_error_human,
    format_error_json,
    format_human,
    format_json,
)
from poker_equity.exceptions import EquityCalcError
from poker_equity.games import (
    archie,
    badugi_family,
    draw_27,
    draw_5h,
    draw_a5,
    drawmaha,
    holdem,
    omaha,
    stud,
)


# ----- 共用 options（多個子命令用）-----


def _common_options(f):
    """加上 --trials / --exact / --json / --seed 四個共用 options。"""
    f = click.option(
        "--trials",
        type=int,
        default=10_000,
        show_default=True,
        help="Monte Carlo 模擬次數（窮舉時忽略）",
    )(f)
    f = click.option(
        "--exact",
        is_flag=True,
        default=False,
        help="強制窮舉（可能很慢）",
    )(f)
    f = click.option(
        "--json",
        "json_output",
        is_flag=True,
        default=False,
        help="JSON 輸出（給 AI 用）",
    )(f)
    f = click.option(
        "--seed",
        type=int,
        default=None,
        help="隨機種子（可重現結果）",
    )(f)
    return f


def _player_options(max_players: int = 9):
    """產生 --p1 ~ --pN 旗標的 decorator。"""

    def decorator(f):
        for i in range(max_players, 0, -1):
            f = click.option(
                f"--p{i}",
                f"p{i}",
                type=str,
                default=None,
                help=f"玩家 {i} 的手牌（如 AsKs）",
            )(f)
        return f

    return decorator


# ----- main entry -----


@click.group(invoke_without_command=False)
@click.version_option(version=__version__, prog_name="poker-equity")
def main():
    """Mix Game Equity Calculator - WSOP PPC 9 款撲克遊戲 equity 計算。

    用法範例：

      \b
      poker-equity nlhe --p1 AsKs --p2 QcQd --board JsTd2c
      poker-equity nlhe --p1 AsKs --p2 QcQd --json
      poker-equity --help

    完整文件：見專案 README.md
    """


# ----- nlhe / lhe 子命令 -----


def _holdem_command(game_name: str):
    """產生 nlhe / lhe 子命令的工廠（兩者共用實作）。"""

    @_player_options(9)
    @click.option("--board", type=str, default="", help="社群牌（0/3/4/5 張，如 'JsTd2c'）")
    @_common_options
    def cmd(json_output, seed, exact, trials, board, **players):
        """計算 Hold'em equity。"""
        # 收集非空玩家
        p_hands = {pid: hand for pid, hand in players.items() if hand}
        try:
            inp = holdem.parse_holdem_input(
                p_hands=p_hands,
                board_str=board,
                trials=trials,
                exact=exact,
                seed=seed,
            )
            result = holdem.calc_equity(inp)
            result["game"] = game_name
            if json_output:
                format_json(result)
            else:
                format_human(result)
        except EquityCalcError as e:
            err = {
                "code": e.code,
                "message": e.message_zh,
                "english": e.message_en,
                "details": e.details,
            }
            if json_output:
                format_error_json(err)
            else:
                format_error_human(err)
            sys.exit(2)

    cmd.__doc__ = f"計算 {game_name.upper()} equity。"
    return cmd


main.command("nlhe")(_holdem_command("nlhe"))
main.command("lhe")(_holdem_command("lhe"))


# ----- plo / lo8 子命令 -----


def _omaha_command(game_name: str, calc_fn):
    """產生 plo / lo8 子命令的工廠（兩者共用 input parser，calc 不同）。"""

    @_player_options(9)
    @click.option("--board", type=str, default="", help="社群牌（0/3/4/5 張）")
    @_common_options
    def cmd(json_output, seed, exact, trials, board, **players):
        """計算 Omaha equity。"""
        p_hands = {pid: hand for pid, hand in players.items() if hand}
        try:
            inp = omaha.parse_omaha_input(
                p_hands=p_hands,
                board_str=board,
                trials=trials,
                exact=exact,
                seed=seed,
            )
            result = calc_fn(inp)
            result["game"] = game_name
            if json_output:
                format_json(result)
            else:
                format_human(result)
        except EquityCalcError as e:
            err = {
                "code": e.code,
                "message": e.message_zh,
                "english": e.message_en,
                "details": e.details,
            }
            if json_output:
                format_error_json(err)
            else:
                format_error_human(err)
            sys.exit(2)

    cmd.__doc__ = f"計算 {game_name.upper()} equity。"
    return cmd


main.command("plo")(_omaha_command("plo", omaha.calc_plo_equity))
main.command("lo8")(_omaha_command("lo8", omaha.calc_lo8_equity))


# ----- plo5 / bigo / courchevel / courchevel8 子命令（5-card Omaha 變體）-----


def _5card_omaha_command(game_name: str, calc_fn):
    """產生 plo5 / bigo / courchevel / courchevel8 子命令的工廠。

    與 PLO/LO8 共用 calc，僅 input parser 改 5 張底（board 接 0/1/3/4/5）。
    """

    @_player_options(9)
    @click.option("--board", type=str, default="", help="社群牌（0/1/3/4/5 張，1 為 Courchevel 預翻）")
    @_common_options
    def cmd(json_output, seed, exact, trials, board, **players):
        """計算 5-card Omaha 變體 equity。"""
        p_hands = {pid: hand for pid, hand in players.items() if hand}
        try:
            inp = omaha.parse_5card_omaha_input(
                p_hands=p_hands,
                board_str=board,
                trials=trials,
                exact=exact,
                seed=seed,
            )
            result = calc_fn(inp)
            if json_output:
                format_json(result)
            else:
                format_human(result)
        except EquityCalcError as e:
            err = {
                "code": e.code,
                "message": e.message_zh,
                "english": e.message_en,
                "details": e.details,
            }
            if json_output:
                format_error_json(err)
            else:
                format_error_human(err)
            sys.exit(2)

    cmd.__doc__ = f"計算 {game_name.upper()} equity（5-card Omaha 變體）。"
    return cmd


main.command("plo5")(_5card_omaha_command("plo5", omaha.calc_plo5_equity))
main.command("bigo")(_5card_omaha_command("bigo", omaha.calc_bigo_equity))
main.command("courchevel")(_5card_omaha_command("courchevel", omaha.calc_courchevel_equity))
main.command("courchevel8")(_5card_omaha_command("courchevel8", omaha.calc_courchevel8_equity))


# ----- stud / stud8 / razz 子命令（雙 input 格式）-----


def _stud_player_options(max_players: int = 7):
    """產生 --p1 / --p1-down / --p1-up 三組旗標的 decorator。"""

    def decorator(f):
        for i in range(max_players, 0, -1):
            f = click.option(
                f"--p{i}-up",
                f"p{i}_up",
                type=str,
                default=None,
                help=f"玩家 {i} 的明牌（如 'Qc'）",
            )(f)
            f = click.option(
                f"--p{i}-down",
                f"p{i}_down",
                type=str,
                default=None,
                help=f"玩家 {i} 的暗牌（如 'AsKs'）",
            )(f)
            f = click.option(
                f"--p{i}",
                f"p{i}",
                type=str,
                default=None,
                help=f"玩家 {i} 的簡寫格式（如 '(AsKs)Qc'）",
            )(f)
        return f

    return decorator


def _stud_command(game_name: str, calc_fn):
    """產生 stud / stud8 / razz 子命令。"""

    @_stud_player_options(7)
    @click.option(
        "--dead-cards",
        type=str,
        default="",
        help="已知燒掉/不在 deck 的牌（如 'Ks2c3d'，影響 equity 計算）",
    )
    @_common_options
    def cmd(json_output, seed, exact, trials, dead_cards, **kwargs):
        """計算 Stud 系列 equity。"""
        # 收集兩種格式
        shorthand = {}
        explicit = {}
        for i in range(1, 8):
            sh = kwargs.get(f"p{i}")
            down = kwargs.get(f"p{i}_down")
            up = kwargs.get(f"p{i}_up")
            if sh:
                shorthand[f"p{i}"] = sh
            elif down or up:
                explicit[f"p{i}"] = (down or "", up or "")
        try:
            inp = stud.parse_stud_input(
                shorthand=shorthand,
                explicit=explicit,
                trials=trials,
                exact=exact,
                seed=seed,
                dead_cards_str=dead_cards,
            )
            result = calc_fn(inp)
            result["game"] = game_name
            if json_output:
                format_json(result)
            else:
                format_human(result)
        except EquityCalcError as e:
            err = {
                "code": e.code,
                "message": e.message_zh,
                "english": e.message_en,
                "details": e.details,
            }
            if json_output:
                format_error_json(err)
            else:
                format_error_human(err)
            sys.exit(2)

    cmd.__doc__ = f"計算 {game_name.upper()} equity（Stud 系列）。"
    return cmd


main.command("stud")(_stud_command("stud", stud.calc_stud_equity))
main.command("stud8")(_stud_command("stud8", stud.calc_stud8_equity))
main.command("studhl")(_stud_command("studhl", stud.calc_studhl_equity))
main.command("razz")(_stud_command("razz", stud.calc_razz_equity))


# ----- 27td / 27sd 子命令 -----


def _draw_command(game_name: str, max_draws: int):
    """產生 27td / 27sd 子命令。"""

    @_player_options(7)
    @click.option(
        "--draws-left",
        type=int,
        required=True,
        help=f"剩下幾次抽牌（0..{max_draws}）",
    )
    @click.option(
        "--policy",
        type=click.Choice(list(draw_27.POLICIES.keys())),
        default="heuristic",
        show_default=True,
        help="對手抽牌策略",
    )
    @_common_options
    def cmd(json_output, seed, exact, trials, policy, draws_left, **players):
        """計算 2-7 Lowball draw equity。"""
        p_hands = {pid: hand for pid, hand in players.items() if hand}
        try:
            inp = draw_27.parse_draw_input(
                p_hands=p_hands,
                draws_left=draws_left,
                max_draws=max_draws,
                policy_name=policy,
                trials=trials,
                seed=seed,
            )
            result = draw_27.calc_27_draw_equity(inp, game_name)
            if json_output:
                format_json(result)
            else:
                format_human(result)
        except EquityCalcError as e:
            err = {
                "code": e.code,
                "message": e.message_zh,
                "english": e.message_en,
                "details": e.details,
            }
            if json_output:
                format_error_json(err)
            else:
                format_error_human(err)
            sys.exit(2)

    cmd.__doc__ = f"計算 {game_name.upper()} equity（2-7 Lowball Draw）。"
    return cmd


main.command("27td")(_draw_command("27td", 3))
main.command("27sd")(_draw_command("27sd", 1))


# ----- a5td / a5sd 子命令（A-5 Lowball Draw / California Lowball）-----


def _a5_draw_command(game_name: str, max_draws: int):
    """產生 a5td / a5sd 子命令。"""

    @_player_options(7)
    @click.option(
        "--draws-left",
        type=int,
        required=True,
        help=f"剩下幾次抽牌（0..{max_draws}）",
    )
    @click.option(
        "--policy",
        type=click.Choice(list(draw_a5.POLICIES.keys())),
        default="heuristic",
        show_default=True,
        help="對手抽牌策略",
    )
    @_common_options
    def cmd(json_output, seed, exact, trials, policy, draws_left, **players):
        """計算 A-5 Lowball Draw equity。"""
        p_hands = {pid: hand for pid, hand in players.items() if hand}
        try:
            inp = draw_a5.parse_a5_draw_input(
                p_hands=p_hands,
                draws_left=draws_left,
                max_draws=max_draws,
                policy_name=policy,
                trials=trials,
                seed=seed,
            )
            result = draw_a5.calc_a5_draw_equity(inp, game_name)
            if json_output:
                format_json(result)
            else:
                format_human(result)
        except EquityCalcError as e:
            err = {
                "code": e.code,
                "message": e.message_zh,
                "english": e.message_en,
                "details": e.details,
            }
            if json_output:
                format_error_json(err)
            else:
                format_error_human(err)
            sys.exit(2)

    cmd.__doc__ = f"計算 {game_name.upper()} equity（A-5 Lowball / California Lowball）。"
    return cmd


main.command("a5td")(_a5_draw_command("a5td", 3))
main.command("a5sd")(_a5_draw_command("a5sd", 1))


# ----- draw5h 子命令（5-card Draw High，傳統 5 張換牌 high）-----


def _draw5h_command(game_name: str, max_draws: int):
    """產生 draw5h 子命令（傳統 5-card draw high，max_draws=1）。"""

    @_player_options(7)
    @click.option(
        "--draws-left",
        type=int,
        required=True,
        help=f"剩下幾次抽牌（0..{max_draws}）",
    )
    @click.option(
        "--policy",
        type=click.Choice(list(draw_5h.POLICIES.keys())),
        default="heuristic",
        show_default=True,
        help="對手抽牌策略",
    )
    @_common_options
    def cmd(json_output, seed, exact, trials, policy, draws_left, **players):
        """計算 5-card Draw High equity。"""
        p_hands = {pid: hand for pid, hand in players.items() if hand}
        try:
            inp = draw_5h.parse_draw5h_input(
                p_hands=p_hands,
                draws_left=draws_left,
                max_draws=max_draws,
                policy_name=policy,
                trials=trials,
                seed=seed,
            )
            result = draw_5h.calc_draw5h_equity(inp, game_name)
            if json_output:
                format_json(result)
            else:
                format_human(result)
        except EquityCalcError as e:
            err = {
                "code": e.code,
                "message": e.message_zh,
                "english": e.message_en,
                "details": e.details,
            }
            if json_output:
                format_error_json(err)
            else:
                format_error_human(err)
            sys.exit(2)

    cmd.__doc__ = f"計算 {game_name.upper()} equity（5-card Draw High）。"
    return cmd


main.command("draw5h")(_draw5h_command("draw5h", 1))


# ----- archie 子命令（5-card Draw Hi-Lo Split + 雙 qualifier）-----


def _archie_command():
    """產生 archie 子命令。"""

    @_player_options(7)
    @click.option(
        "--draws-left",
        type=int,
        required=True,
        help="剩下幾次抽牌（0..1）",
    )
    @click.option(
        "--policy",
        type=click.Choice(list(archie.POLICIES.keys())),
        default="heuristic",
        show_default=True,
        help="對手抽牌策略",
    )
    @click.option(
        "--hi-qualifier",
        type=click.Choice(["66", "99"]),
        default="66",
        show_default=True,
        help="Hi side qualifier：66 表 ≥ pair of 6s（預設、亞洲規則常用），99 表 ≥ pair of 9s",
    )
    @click.option(
        "--no-qualifier-rule",
        type=click.Choice(["split", "best-high"]),
        default="split",
        show_default=True,
        help="雙無 qualify 時：split=所有玩家平分（預設、亞洲規則）；best-high=最高 high hand 拿池",
    )
    @_common_options
    def cmd(json_output, seed, exact, trials, policy, draws_left, hi_qualifier, no_qualifier_rule, **players):
        """計算 Archie equity（5-card Draw Hi-Lo Split + 雙 qualifier）。"""
        p_hands = {pid: hand for pid, hand in players.items() if hand}
        try:
            inp = archie.parse_archie_input(
                p_hands=p_hands,
                draws_left=draws_left,
                max_draws=1,
                policy_name=policy,
                trials=trials,
                seed=seed,
                hi_qualifier_rank=int(hi_qualifier[0]),  # "66" → 6, "99" → 9
                no_qualifier_rule=no_qualifier_rule,
            )
            result = archie.calc_archie_equity(inp)
            if json_output:
                format_json(result)
            else:
                format_human(result)
        except EquityCalcError as e:
            err = {
                "code": e.code,
                "message": e.message_zh,
                "english": e.message_en,
                "details": e.details,
            }
            if json_output:
                format_error_json(err)
            else:
                format_error_human(err)
            sys.exit(2)

    cmd.__doc__ = "計算 Archie equity（5-card Draw Hi-Lo Split + 雙 qualifier）。"
    return cmd


main.command("archie")(_archie_command())


# ----- drawmaha 子命令（5-card Draw + Community + Hi-Lo Split + Draw rounds）-----


def _drawmaha_command():
    """產生 drawmaha 子命令（3 變體：hi / 27 / badugi 用 --hand-side 切換）。"""

    @_player_options(7)
    @click.option("--board", type=str, default="", help="社群牌（0/3/4/5 張）")
    @click.option(
        "--draws-left",
        type=int,
        required=True,
        help="剩下幾次抽牌（0..1，draw 在 flop 後 turn 前）",
    )
    @click.option(
        "--hand-side",
        type=click.Choice(["hi", "27", "badugi"]),
        default="hi",
        show_default=True,
        help="Hand side 變體：hi=5-card draw hi、27=2-7 lowball、badugi=Badugi",
    )
    @click.option(
        "--policy",
        type=click.Choice(list(drawmaha.POLICIES.keys())),
        default="heuristic",
        show_default=True,
        help="對手抽牌策略",
    )
    @_common_options
    def cmd(json_output, seed, exact, trials, policy, draws_left, hand_side, board, **players):
        """計算 Drawmaha equity（board=Omaha 5-card hi、hand=hi/27/badugi 三選一、無 qualifier）。"""
        p_hands = {pid: hand for pid, hand in players.items() if hand}
        try:
            inp = drawmaha.parse_drawmaha_input(
                p_hands=p_hands,
                board_str=board,
                draws_left=draws_left,
                max_draws=1,
                hand_side=hand_side,
                policy_name=policy,
                trials=trials,
                seed=seed,
            )
            result = drawmaha.calc_drawmaha_equity(inp)
            if json_output:
                format_json(result)
            else:
                format_human(result)
        except EquityCalcError as e:
            err = {
                "code": e.code,
                "message": e.message_zh,
                "english": e.message_en,
                "details": e.details,
            }
            if json_output:
                format_error_json(err)
            else:
                format_error_human(err)
            sys.exit(2)

    cmd.__doc__ = "計算 Drawmaha equity（5 hole + 5 board + draw + Board/Hand Split，3 hand-side 變體）。"
    return cmd


main.command("drawmaha")(_drawmaha_command())


# ----- badugi / badacey / badeucey 子命令 -----


def _badugi_command(game_name: str, calc_fn):
    """產生 Badugi 系列子命令。"""

    @_player_options(7)
    @click.option(
        "--draws-left",
        type=int,
        required=True,
        help=f"剩下幾次抽牌（0..3）",
    )
    @click.option(
        "--policy",
        type=click.Choice(list(badugi_family.POLICIES.keys())),
        default="heuristic",
        show_default=True,
        help="對手抽牌策略",
    )
    @_common_options
    def cmd(json_output, seed, exact, trials, policy, draws_left, **players):
        """計算 Badugi 系列 equity。"""
        p_hands = {pid: hand for pid, hand in players.items() if hand}
        try:
            inp = badugi_family.parse_badugi_input(
                p_hands=p_hands,
                game=game_name,
                draws_left=draws_left,
                policy_name=policy,
                trials=trials,
                seed=seed,
            )
            result = calc_fn(inp)
            if json_output:
                format_json(result)
            else:
                format_human(result)
        except EquityCalcError as e:
            err = {
                "code": e.code,
                "message": e.message_zh,
                "english": e.message_en,
                "details": e.details,
            }
            if json_output:
                format_error_json(err)
            else:
                format_error_human(err)
            sys.exit(2)

    cmd.__doc__ = f"計算 {game_name.upper()} equity。"
    return cmd


main.command("badugi")(_badugi_command("badugi", badugi_family.calc_badugi_equity))
main.command("badacey")(_badugi_command("badacey", badugi_family.calc_badacey_equity))
main.command("badeucey")(_badugi_command("badeucey", badugi_family.calc_badeucey_equity))


# ----- strategy-compare 子命令（通用換牌策略比較工具）-----


from poker_equity.core.strategy_compare import (  # noqa: E402
    compare_strategies,
    default_strategies_4card,
    default_strategies_5card,
    format_results_table,
)


def _build_strategy_compare_setup(game: str, kwargs: dict):
    """依 game 名稱 dispatch 到對應 parse_input + calc_equity 函數。

    Returns: (setup_fn, calc_fn, hand_size)
    """
    p_hands = {pid: kwargs[pid] for pid in [f"p{i}" for i in range(1, 8)] if kwargs.get(pid)}
    common = {
        "trials": kwargs["trials"],
        "seed": kwargs["seed"],
    }

    if game == "drawmaha":
        def setup_fn():
            return drawmaha.parse_drawmaha_input(
                p_hands=p_hands,
                board_str=kwargs["board"],
                draws_left=kwargs["draws_left"],
                max_draws=1,
                hand_side=kwargs["hand_side"],
                policy_name=kwargs["policy"],
                **common,
            )
        return setup_fn, drawmaha.calc_drawmaha_equity, 5

    if game == "draw5h":
        def setup_fn():
            return draw_5h.parse_draw5h_input(
                p_hands=p_hands,
                draws_left=kwargs["draws_left"],
                max_draws=1,
                policy_name=kwargs["policy"],
                **common,
            )
        return setup_fn, lambda inp: draw_5h.calc_draw5h_equity(inp, "draw5h"), 5

    if game == "archie":
        def setup_fn():
            return archie.parse_archie_input(
                p_hands=p_hands,
                draws_left=kwargs["draws_left"],
                max_draws=1,
                policy_name=kwargs["policy"],
                hi_qualifier_rank=int(kwargs["hi_qualifier"][0]),
                no_qualifier_rule=kwargs["no_qualifier_rule"],
                **common,
            )
        return setup_fn, archie.calc_archie_equity, 5

    if game in ("27td", "27sd"):
        max_draws = 3 if game == "27td" else 1

        def setup_fn():
            return draw_27.parse_draw_input(
                p_hands=p_hands,
                draws_left=kwargs["draws_left"],
                max_draws=max_draws,
                policy_name=kwargs["policy"],
                **common,
            )
        return setup_fn, lambda inp: draw_27.calc_27_draw_equity(inp, game), 5

    if game in ("a5td", "a5sd"):
        max_draws = 3 if game == "a5td" else 1

        def setup_fn():
            return draw_a5.parse_a5_draw_input(
                p_hands=p_hands,
                draws_left=kwargs["draws_left"],
                max_draws=max_draws,
                policy_name=kwargs["policy"],
                **common,
            )
        return setup_fn, lambda inp: draw_a5.calc_a5_draw_equity(inp, game), 5

    if game in ("badugi", "badacey", "badeucey"):
        calc_map = {
            "badugi": badugi_family.calc_badugi_equity,
            "badacey": badugi_family.calc_badacey_equity,
            "badeucey": badugi_family.calc_badeucey_equity,
        }
        hand_size = 4 if game == "badugi" else 5

        def setup_fn():
            return badugi_family.parse_badugi_input(
                p_hands=p_hands,
                game=game,
                draws_left=kwargs["draws_left"],
                policy_name=kwargs["policy"],
                **common,
            )
        return setup_fn, calc_map[game], hand_size

    raise ValueError(f"未知 game：{game}")


@main.command("strategy-compare")
@click.option(
    "--game",
    type=click.Choice([
        "drawmaha", "draw5h", "archie",
        "27td", "27sd", "a5td", "a5sd",
        "badugi", "badacey", "badeucey",
    ]),
    required=True,
    help="哪款 draw-style 遊戲",
)
@click.option("--target-player", default="p2", show_default=True, help="比較哪個 player 的策略")
@_player_options(7)
@click.option("--board", type=str, default="", help="社群牌（drawmaha 用，其他遊戲忽略）")
@click.option("--draws-left", type=int, required=True, help="剩下幾次抽牌")
@click.option(
    "--hand-side",
    type=click.Choice(["hi", "27", "badugi"]),
    default="hi",
    help="Drawmaha hand-side（其他遊戲忽略）",
)
@click.option(
    "--hi-qualifier",
    type=click.Choice(["66", "99"]),
    default="66",
    help="Archie hi qualifier（其他遊戲忽略）",
)
@click.option(
    "--no-qualifier-rule",
    type=click.Choice(["split", "best-high"]),
    default="split",
    help="Archie 雙無 qualifier 規則",
)
@click.option("--policy", default="heuristic", help="P1 用的 policy 名（target player 用 fixed discard）")
@click.option("--trials", type=int, default=5_000, show_default=True, help="每策略 Monte Carlo 次數")
@click.option("--seed", type=int, default=42, show_default=True, help="隨機種子")
@click.option(
    "--strategies",
    type=click.Choice(["all", "common"]),
    default="all",
    help="all=枚舉所有 32 種(5-card)/16 種(4-card)；common=只跑常見幾種",
)
def strategy_compare(game, target_player, **kwargs):
    """比較某 player 不同換牌策略的 equity（適用 draw-style 遊戲）。

    範例：
      \b
      poker-equity strategy-compare --game drawmaha \\
        --p1 1card-to-10 --p2 5s5cQdQhxx \\
        --board 9d6h4s --draws-left 1 --hand-side 27 \\
        --target-player p2 --trials 5000

      poker-equity strategy-compare --game 27td \\
        --p1 As2h3d4cKs --p2 random --draws-left 1 \\
        --target-player p2

    Target player 用 FixedDiscardPolicy 嘗試各 discard 組合，其餘玩家用 --policy。
    輸出依 equity 排序的策略表。
    """
    try:
        setup_fn, calc_fn, hand_size = _build_strategy_compare_setup(game, kwargs)
    except ValueError as e:
        click.echo(f"錯誤：{e}", err=True)
        sys.exit(2)
    except EquityCalcError as e:
        click.echo(f"錯誤：{e.message_zh}", err=True)
        sys.exit(2)

    # 選擇策略集
    if hand_size == 4:
        strategies = default_strategies_4card()
    else:
        strategies = default_strategies_5card()

    click.echo(f"=== {game.upper()} strategy compare for {target_player} ===")
    click.echo(
        f"  Trials/strategy: {kwargs['trials']:,} · Seed: {kwargs['seed']} · "
        f"Strategies: {len(strategies)} · Hand size: {hand_size}"
    )

    try:
        results = compare_strategies(
            setup_fn=setup_fn,
            calc_fn=calc_fn,
            strategies=strategies,
            target_player=target_player,
        )
    except (ValueError, EquityCalcError) as e:
        click.echo(f"執行錯誤：{e}", err=True)
        sys.exit(2)

    click.echo(format_results_table(results, target_player))


if __name__ == "__main__":
    main()
