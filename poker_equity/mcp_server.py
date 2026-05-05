"""MCP server for Mix Game Equity Calculator.

把 21 款撲克遊戲 + strategy-compare 包成 MCP tools，讓 Claude Code（或任何
MCP client）能直接呼叫。

啟動：
    python -m poker_equity.mcp_server

於 .mcp.json:
    {
      "mcpServers": {
        "poker-equity": {
          "command": "python",
          "args": ["-m", "poker_equity.mcp_server"]
        }
      }
    }
"""

from __future__ import annotations

import functools
import sys
from typing import Any, Callable, Literal

# Windows console UTF-8（避免繁中亂碼影響 stdout 給 MCP client）
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except AttributeError:
        pass

from mcp.server.fastmcp import FastMCP

from poker_equity.core.strategy_compare import (
    compare_strategies,
    custom_strategies,
    default_strategies_4card,
    default_strategies_5card,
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

mcp = FastMCP("poker-equity")


# ----- Helpers -----


def _collect_p_hands(*hands: str) -> dict[str, str]:
    """Collect non-empty player hands into {p1: ..., p2: ...} dict。"""
    return {f"p{i + 1}": h for i, h in enumerate(hands) if h}


def _wrap_calc(fn, *args, **kwargs) -> dict[str, Any]:
    """Wrap calc with EquityCalcError → structured error dict（保留 backward-compat）。"""
    try:
        return fn(*args, **kwargs)
    except EquityCalcError as e:
        return {
            "error": True,
            "code": e.code,
            "message": e.message_zh,
            "english": e.message_en,
            "details": e.details,
        }


def _safe_tool(fn: Callable) -> Callable:
    """Decorator：包整個 tool body，把 EquityCalcError / ValueError → error dict。

    用 functools.wraps 保留 signature → FastMCP 仍能 inspect type hints 產生 schema。
    """
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except EquityCalcError as e:
            return {
                "error": True,
                "code": e.code,
                "message": e.message_zh,
                "english": e.message_en,
                "details": e.details,
            }
        except ValueError as e:
            return {
                "error": True,
                "code": "INVALID_INPUT",
                "message": str(e),
                "english": str(e),
                "details": {},
            }
    return wrapper


# ============================================================================
# Hold'em (NLHE / LHE)
# ============================================================================


@mcp.tool()
@_safe_tool
def equity_holdem(
    game: Literal["nlhe", "lhe"],
    p1: str,
    p2: str,
    p3: str = "",
    p4: str = "",
    p5: str = "",
    p6: str = "",
    p7: str = "",
    p8: str = "",
    p9: str = "",
    board: str = "",
    trials: int = 10_000,
    exact: bool = False,
    seed: int | None = None,
) -> dict[str, Any]:
    """計算 Hold'em（NLHE / LHE）equity。

    Args:
        game: "nlhe" 或 "lhe"
        p1, p2, ...: 玩家手牌字串。支援：
          - 具體：'AsKs'
          - 未知：'??' / 'xx' / 'xxxx'
          - Range：'AA' / 'AKs' / 'JJ+' / 'JTs-87s' / 'random'
        board: 社群牌字串（0/3/4/5 張，如 'JsTd2c'）
        trials: Monte Carlo 次數
        exact: 強制窮舉
        seed: 隨機種子（可重現）

    Returns:
        dict with results array (per player win/tie/lose), trials, exact, etc.
    """
    p_hands = _collect_p_hands(p1, p2, p3, p4, p5, p6, p7, p8, p9)
    inp = holdem.parse_holdem_input(
        p_hands=p_hands, board_str=board, trials=trials, exact=exact, seed=seed
    )
    result = _wrap_calc(holdem.calc_equity, inp)
    if "error" not in result:
        result["game"] = game
    return result


# ============================================================================
# 4-card Omaha (PLO / LO8)
# ============================================================================


@mcp.tool()
@_safe_tool
def equity_omaha_4card(
    game: Literal["plo", "lo8"],
    p1: str,
    p2: str,
    p3: str = "",
    p4: str = "",
    p5: str = "",
    p6: str = "",
    p7: str = "",
    p8: str = "",
    p9: str = "",
    board: str = "",
    trials: int = 10_000,
    exact: bool = False,
    seed: int | None = None,
) -> dict[str, Any]:
    """4-card Omaha equity（PLO 或 LO8 split）。

    Args:
        game: "plo"（hi only）或 "lo8"（hi/lo split with 8-or-better）
        p1...: 4 張底（具體 'AsKsAhKh' / 未知 'xxxxxxxx' / range 'AAxx', 'A2xx', 'AAds', 'AAKKds'）
        board: 0/3/4/5 張
    """
    p_hands = _collect_p_hands(p1, p2, p3, p4, p5, p6, p7, p8, p9)
    inp = omaha.parse_omaha_input(
        p_hands=p_hands, board_str=board, trials=trials, exact=exact, seed=seed
    )
    if game == "plo":
        return _wrap_calc(omaha.calc_plo_equity, inp)
    return _wrap_calc(omaha.calc_lo8_equity, inp)


# ============================================================================
# 5-card Omaha (PLO5 / Big O / Courchevel / Courchevel8)
# ============================================================================


@mcp.tool()
@_safe_tool
def equity_omaha_5card(
    game: Literal["plo5", "bigo", "courchevel", "courchevel8"],
    p1: str,
    p2: str,
    p3: str = "",
    p4: str = "",
    p5: str = "",
    p6: str = "",
    p7: str = "",
    p8: str = "",
    p9: str = "",
    board: str = "",
    trials: int = 10_000,
    exact: bool = False,
    seed: int | None = None,
) -> dict[str, Any]:
    """5-card Omaha 變體 equity（PLO5 / Big O / Courchevel / Courchevel8）。

    Args:
        game:
          - "plo5" = 5-Card PLO (hi only)
          - "bigo" = Big O (5-Card PLO Hi-Lo 8/B split, 業界標準 Big O 定義)
          - "courchevel" = 5-Card PLO + 1 張預翻 (hi only)
          - "courchevel8" = Courchevel Hi-Lo 8/B split + 1 張預翻
        p1...: 5 張底（'AsKsQsJsTs' / 'xxxxxxxxxx' / 'AAxxx', 'A2xxx', 'AAAxx', 'AAKKx', 'random'）
        board: plo5/bigo 接 0/3/4/5；courchevel 系列另接 1
    """
    p_hands = _collect_p_hands(p1, p2, p3, p4, p5, p6, p7, p8, p9)
    inp = omaha.parse_5card_omaha_input(
        p_hands=p_hands, board_str=board, trials=trials, exact=exact, seed=seed
    )
    calc_map = {
        "plo5": omaha.calc_plo5_equity,
        "bigo": omaha.calc_bigo_equity,
        "courchevel": omaha.calc_courchevel_equity,
        "courchevel8": omaha.calc_courchevel8_equity,
    }
    return _wrap_calc(calc_map[game], inp)


# ============================================================================
# Stud (Stud / Stud8 / Razz)
# ============================================================================


@mcp.tool()
@_safe_tool
def equity_stud(
    game: Literal["stud", "stud8", "studhl", "razz"],
    p1: str,
    p2: str,
    p3: str = "",
    p4: str = "",
    p5: str = "",
    p6: str = "",
    p7: str = "",
    dead_cards: str = "",
    trials: int = 10_000,
    exact: bool = False,
    seed: int | None = None,
) -> dict[str, Any]:
    """Stud 系列 equity（4 款）。

    Args:
        game:
          - "stud" = Seven Card Stud (hi only)
          - "stud8" = Stud Hi-Lo 8-or-Better split
          - "studhl" = Stud Hi-Lo No Qualifier (lo 用 Razz 規則無 ≤8 限制，永遠 split)
          - "razz" = Razz (A-5 lowball, lo only)
        p1...: 玩家手牌字串。Stud 簡寫格式 '(AsKs)Qc'（暗牌+明牌），或 down/up 分開。
               範例：'(AsKs)Qc2d3h4s5h' = down=AsKs (3rd street), up=Qc2d3h4s5h
               未知 down 用 'xx'：'(xx)Qc'。
               Range：'(low)Qc' / '(big)Kc' / '(wheel)Ah' / '(pair)Qc'
        dead_cards: 已知燒掉/不在 deck 的牌（如 'Ks2c3d'）。包含其他 fold 玩家
                    的明牌、dealer burn cards 等。會從 deck 移除影響 equity。
        trials: Monte Carlo 次數
    """
    p_hands_shorthand = _collect_p_hands(p1, p2, p3, p4, p5, p6, p7)
    inp = stud.parse_stud_input(
        shorthand=p_hands_shorthand,
        explicit={},
        trials=trials,
        exact=exact,
        seed=seed,
        dead_cards_str=dead_cards,
    )
    calc_map = {
        "stud": stud.calc_stud_equity,
        "stud8": stud.calc_stud8_equity,
        "studhl": stud.calc_studhl_equity,
        "razz": stud.calc_razz_equity,
    }
    return calc_map[game](inp)


# ============================================================================
# 2-7 Lowball Draw (27td / 27sd)
# ============================================================================


@mcp.tool()
@_safe_tool
def equity_27_draw(
    game: Literal["27td", "27sd"],
    p1: str,
    p2: str,
    draws_left: int,
    p3: str = "",
    p4: str = "",
    p5: str = "",
    p6: str = "",
    p7: str = "",
    policy: Literal["basic", "pat-or-draw1", "heuristic"] = "heuristic",
    trials: int = 10_000,
    seed: int | None = None,
) -> dict[str, Any]:
    """2-7 Lowball Draw equity（Triple Draw 或 Single Draw）。

    Args:
        game: "27td"（max 3 draws）或 "27sd"（max 1 draw）
        p1...: 5 張底（'AsKsQsJsTs' / 'xxxxxxxxxx' / range 'pat-7' / '1card-to-7'）
        draws_left: 剩下幾次抽牌（0..max_draws）
        policy: 對手抽牌策略
    """
    p_hands = _collect_p_hands(p1, p2, p3, p4, p5, p6, p7)
    max_draws = 3 if game == "27td" else 1
    inp = draw_27.parse_draw_input(
        p_hands=p_hands,
        draws_left=draws_left,
        max_draws=max_draws,
        policy_name=policy,
        trials=trials,
        seed=seed,
    )
    return _wrap_calc(draw_27.calc_27_draw_equity, inp, game)


# ============================================================================
# A-5 Lowball Draw (a5td / a5sd)
# ============================================================================


@mcp.tool()
@_safe_tool
def equity_a5_draw(
    game: Literal["a5td", "a5sd"],
    p1: str,
    p2: str,
    draws_left: int,
    p3: str = "",
    p4: str = "",
    p5: str = "",
    p6: str = "",
    p7: str = "",
    policy: Literal["basic", "pat-or-draw1", "heuristic"] = "heuristic",
    trials: int = 10_000,
    seed: int | None = None,
) -> dict[str, Any]:
    """A-5 Lowball Draw equity（Triple Draw 或 Single Draw / California Lowball）。

    Args:
        game: "a5td"（max 3 draws）或 "a5sd"（max 1 draw）
        p1...: 5 張底（'As2h3d4c5s' / 'xxxxxxxxxx' / range 'pat-wheel' / 'pat-7' / '1card-to-7'）
        draws_left: 0..max_draws
    """
    p_hands = _collect_p_hands(p1, p2, p3, p4, p5, p6, p7)
    max_draws = 3 if game == "a5td" else 1
    inp = draw_a5.parse_a5_draw_input(
        p_hands=p_hands,
        draws_left=draws_left,
        max_draws=max_draws,
        policy_name=policy,
        trials=trials,
        seed=seed,
    )
    return _wrap_calc(draw_a5.calc_a5_draw_equity, inp, game)


# ============================================================================
# 5-card Draw High (draw5h)
# ============================================================================


@mcp.tool()
@_safe_tool
def equity_5card_draw_hi(
    p1: str,
    p2: str,
    draws_left: int,
    p3: str = "",
    p4: str = "",
    p5: str = "",
    p6: str = "",
    p7: str = "",
    policy: Literal["basic", "pair-or-better", "heuristic"] = "heuristic",
    trials: int = 10_000,
    seed: int | None = None,
) -> dict[str, Any]:
    """5-card Draw High equity（傳統 5-card draw poker）。

    Args:
        p1...: 5 張底（具體 / 'xxxxxxxxxx' / range 'pair+', 'trips+', 'flush+', 'AAxxx', 'AAAxx' 等）
        draws_left: 0 或 1（傳統 1 次抽）
    """
    p_hands = _collect_p_hands(p1, p2, p3, p4, p5, p6, p7)
    inp = draw_5h.parse_draw5h_input(
        p_hands=p_hands,
        draws_left=draws_left,
        max_draws=1,
        policy_name=policy,
        trials=trials,
        seed=seed,
    )
    return _wrap_calc(draw_5h.calc_draw5h_equity, inp, "draw5h")


# ============================================================================
# Badugi family (Badugi / Badacey / Badeucey)
# ============================================================================


@mcp.tool()
@_safe_tool
def equity_badugi(
    game: Literal["badugi", "badacey", "badeucey"],
    p1: str,
    p2: str,
    draws_left: int,
    p3: str = "",
    p4: str = "",
    p5: str = "",
    p6: str = "",
    p7: str = "",
    policy: Literal["basic", "heuristic"] = "heuristic",
    trials: int = 10_000,
    seed: int | None = None,
) -> dict[str, Any]:
    """Badugi 系列 equity（Badugi / Badacey / Badeucey）。

    Args:
        game: "badugi"（4 張）/ "badacey"（5 張，A-5 hi+Badugi split）/ "badeucey"（5 張，2-7 hi+Badugi split）
        p1...: 4 張（badugi）或 5 張（badacey/badeucey）。Range 'pat-N' / 'nuts' / 'pat-wheel' / 'random'
        draws_left: 0..3
    """
    p_hands = _collect_p_hands(p1, p2, p3, p4, p5, p6, p7)
    inp = badugi_family.parse_badugi_input(
        p_hands=p_hands,
        game=game,
        draws_left=draws_left,
        policy_name=policy,
        trials=trials,
        seed=seed,
    )
    calc_map = {
        "badugi": badugi_family.calc_badugi_equity,
        "badacey": badugi_family.calc_badacey_equity,
        "badeucey": badugi_family.calc_badeucey_equity,
    }
    return _wrap_calc(calc_map[game], inp)


# ============================================================================
# Archie
# ============================================================================


@mcp.tool()
@_safe_tool
def equity_archie(
    p1: str,
    p2: str,
    draws_left: int,
    p3: str = "",
    p4: str = "",
    p5: str = "",
    p6: str = "",
    p7: str = "",
    hi_qualifier: Literal["66", "99"] = "66",
    no_qualifier_rule: Literal["split", "best-high"] = "split",
    policy: Literal["basic", "heuristic"] = "heuristic",
    trials: int = 10_000,
    seed: int | None = None,
) -> dict[str, Any]:
    """Archie equity（5-card Draw Hi-Lo Split + 雙 qualifier）。

    Args:
        p1...: 5 張底（具體 / unknown / range 'pair+', 'AAxxx' 等）
        draws_left: 0 或 1
        hi_qualifier: "66"（亞洲規則常用，pair 6+）或 "99"（pair 9+）
        no_qualifier_rule: "split"（雙無 qualify 平分，預設）或 "best-high"（最高 hi 拿池）
    """
    p_hands = _collect_p_hands(p1, p2, p3, p4, p5, p6, p7)
    inp = archie.parse_archie_input(
        p_hands=p_hands,
        draws_left=draws_left,
        max_draws=1,
        policy_name=policy,
        hi_qualifier_rank=int(hi_qualifier[0]),
        no_qualifier_rule=no_qualifier_rule,
        trials=trials,
        seed=seed,
    )
    return _wrap_calc(archie.calc_archie_equity, inp)


# ============================================================================
# Drawmaha (3 hand_side variants)
# ============================================================================


@mcp.tool()
@_safe_tool
def equity_drawmaha(
    p1: str,
    p2: str,
    draws_left: int,
    hand_side: Literal["hi", "27", "badugi"] = "hi",
    p3: str = "",
    p4: str = "",
    p5: str = "",
    p6: str = "",
    p7: str = "",
    board: str = "",
    policy: Literal["basic", "heuristic"] = "heuristic",
    trials: int = 10_000,
    seed: int | None = None,
) -> dict[str, Any]:
    """Drawmaha equity（5 hole + 5 board + 1 draw + Board/Hand Split）。

    Args:
        p1...: 5 張底（具體 / unknown / range：依 hand_side 不同）
          - hand_side="hi": 'pair+', 'trips+', 'AAxxx', 'AAAxx', 'AAKKx', 'A2xxx', 'random'
          - hand_side="27": 'pat-7', 'pat-8', '1card-to-7', '2card-to-7', 'random'
          - hand_side="badugi": 'pat-4' (=nuts), 'pat-7', 'pat-9', 'nuts', 'random'
        board: 0/3/4/5 張（draw 在 flop 後 turn 前）
        draws_left: 0 或 1
        hand_side: "hi"=5-card draw / "27"=2-7 lowball / "badugi"=Badugi
    """
    p_hands = _collect_p_hands(p1, p2, p3, p4, p5, p6, p7)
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
    return _wrap_calc(drawmaha.calc_drawmaha_equity, inp)


# ============================================================================
# Strategy compare (universal)
# ============================================================================


@mcp.tool()
@_safe_tool
def strategy_compare(
    game: Literal[
        "drawmaha", "draw5h", "archie",
        "27td", "27sd", "a5td", "a5sd",
        "badugi", "badacey", "badeucey",
    ],
    p1: str,
    p2: str,
    draws_left: int,
    target_player: str = "p2",
    p3: str = "",
    p4: str = "",
    p5: str = "",
    p6: str = "",
    p7: str = "",
    board: str = "",
    hand_side: Literal["hi", "27", "badugi"] = "hi",
    hi_qualifier: Literal["66", "99"] = "66",
    no_qualifier_rule: Literal["split", "best-high"] = "split",
    policy: str = "heuristic",
    trials: int = 5_000,
    seed: int = 42,
) -> dict[str, Any]:
    """通用換牌策略比較工具。

    對 target_player 嘗試所有 discard 組合（5-card: 32 種、4-card Badugi: 16 種），
    回傳依 equity 排序的策略 ranking。

    Args:
        game: 哪款 draw-style 遊戲
        p1, p2, ...: 玩家手牌（target_player 的策略會被 override）
        draws_left: 0..max
        target_player: 比較哪個 player（預設 "p2"）
        board: drawmaha 用
        hand_side: drawmaha 用
        hi_qualifier / no_qualifier_rule: archie 用
        policy: 其他玩家用的 policy（heuristic / basic）
        trials: 每策略 trials 數（建議 5000+）

    Returns:
        dict with `results`：list of {label, discard, equity, scoop, ...} 依 equity 降序
    """
    p_hands = _collect_p_hands(p1, p2, p3, p4, p5, p6, p7)
    common = {"trials": trials, "seed": seed}

    # Dispatch to game-specific setup
    if game == "drawmaha":
        def setup_fn():
            return drawmaha.parse_drawmaha_input(
                p_hands=p_hands, board_str=board, draws_left=draws_left,
                max_draws=1, hand_side=hand_side, policy_name=policy, **common,
            )
        calc_fn = drawmaha.calc_drawmaha_equity
        hand_size = 5
    elif game == "draw5h":
        def setup_fn():
            return draw_5h.parse_draw5h_input(
                p_hands=p_hands, draws_left=draws_left, max_draws=1,
                policy_name=policy, **common,
            )
        calc_fn = lambda inp: draw_5h.calc_draw5h_equity(inp, "draw5h")
        hand_size = 5
    elif game == "archie":
        def setup_fn():
            return archie.parse_archie_input(
                p_hands=p_hands, draws_left=draws_left, max_draws=1,
                policy_name=policy,
                hi_qualifier_rank=int(hi_qualifier[0]),
                no_qualifier_rule=no_qualifier_rule, **common,
            )
        calc_fn = archie.calc_archie_equity
        hand_size = 5
    elif game in ("27td", "27sd"):
        max_draws = 3 if game == "27td" else 1
        def setup_fn():
            return draw_27.parse_draw_input(
                p_hands=p_hands, draws_left=draws_left, max_draws=max_draws,
                policy_name=policy, **common,
            )
        calc_fn = lambda inp: draw_27.calc_27_draw_equity(inp, game)
        hand_size = 5
    elif game in ("a5td", "a5sd"):
        max_draws = 3 if game == "a5td" else 1
        def setup_fn():
            return draw_a5.parse_a5_draw_input(
                p_hands=p_hands, draws_left=draws_left, max_draws=max_draws,
                policy_name=policy, **common,
            )
        calc_fn = lambda inp: draw_a5.calc_a5_draw_equity(inp, game)
        hand_size = 5
    elif game in ("badugi", "badacey", "badeucey"):
        calc_map = {
            "badugi": badugi_family.calc_badugi_equity,
            "badacey": badugi_family.calc_badacey_equity,
            "badeucey": badugi_family.calc_badeucey_equity,
        }
        hand_size = 4 if game == "badugi" else 5
        def setup_fn():
            return badugi_family.parse_badugi_input(
                p_hands=p_hands, game=game, draws_left=draws_left,
                policy_name=policy, **common,
            )
        calc_fn = calc_map[game]
    else:
        return {"error": True, "message": f"未知 game：{game}"}

    strategies = (
        default_strategies_4card() if hand_size == 4
        else default_strategies_5card()
    )

    try:
        results = compare_strategies(
            setup_fn=setup_fn,
            calc_fn=calc_fn,
            strategies=strategies,
            target_player=target_player,
        )
    except (ValueError, EquityCalcError) as e:
        return {"error": True, "message": str(e)}

    # Serialize StrategyResult list
    return {
        "game": game,
        "target_player": target_player,
        "n_strategies": len(strategies),
        "trials_per_strategy": trials,
        "results": [
            {
                "rank": i + 1,
                "label": r.label,
                "discard": r.discard,
                "equity": round(r.target_equity, 6),
                "raw_player_result": r.raw_player_result,
            }
            for i, r in enumerate(results)
        ],
        "best": {
            "label": results[0].label,
            "discard": results[0].discard,
            "equity": round(results[0].target_equity, 6),
        } if results else None,
    }


# ============================================================================
# Entry point
# ============================================================================


if __name__ == "__main__":
    mcp.run()
