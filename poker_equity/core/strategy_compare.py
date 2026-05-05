"""通用換牌策略比較工具。

對 draw-style poker games（draw_27 / draw_a5 / draw_5h / badugi_family /
archie / drawmaha 等）讓使用者比較不同 P_x 換牌策略的 equity。

核心：
- `FixedDiscardPolicy`：duck-typed policy，固定丟某 indices（適用所有 draw games）
- `compare_strategies()`：對策略列表跑 calc，回傳 sorted-by-equity 的結果
- `default_strategies_5card()` / `default_strategies_4card()`：常見策略 preset

用法：
    from poker_equity.core.strategy_compare import (
        FixedDiscardPolicy, compare_strategies, default_strategies_5card,
    )

    strategies = default_strategies_5card()
    results = compare_strategies(
        setup_fn=lambda: drawmaha.parse_drawmaha_input(...),
        calc_fn=drawmaha.calc_drawmaha_equity,
        strategies=strategies,
        target_player="p2",
        per_player_field="per_player_policies",
    )
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from itertools import combinations
from typing import Any, Callable

logger = logging.getLogger(__name__)


# ----- Policy -----


@dataclass
class FixedDiscardPolicy:
    """固定丟某些 indices（duck-typed across all draw games）。

    Args:
        discard_indices: 要丟的 hand index list（0..N-1）。
        name: 策略顯示名。

    `decide()` 接受任意 args/kwargs（適配各 game 不同 policy 介面）。
    """

    discard_indices: list[int]
    name: str = "fixed"

    def decide(self, hand: list[str], *args, **kwargs) -> list[int]:
        """回傳 fixed indices（過濾無效 index）。

        Duck-typed：忽略其他 args（draws_left / board / hand_side 等）。
        """
        return [i for i in self.discard_indices if 0 <= i < len(hand)]


# ----- Strategy 描述 -----


@dataclass
class StrategyEntry:
    """單一比較策略。"""

    label: str
    discard: list[int]
    desc: str = ""


@dataclass
class StrategyResult:
    """單策略執行結果。"""

    label: str
    discard: list[int]
    target_equity: float  # target player 的 equity 或 win 率
    raw_player_result: dict  # 完整 player result dict（含 scoop / hand_only 等）
    desc: str = ""


# ----- Default 策略集 -----


def default_strategies_5card() -> list[StrategyEntry]:
    """5-card hand 常見策略（pat / drop 1-5）。

    枚舉所有 C(5,k) discard 組合（去重後共 32 種）。
    """
    strategies: list[StrategyEntry] = []
    for k in range(0, 6):
        for combo in combinations(range(5), k):
            indices = list(combo)
            if k == 0:
                label = "Pat"
            elif k == 5:
                label = "Drop all"
            else:
                label = f"Drop {indices}"
            strategies.append(StrategyEntry(
                label=label,
                discard=indices,
                desc=f"Discard {k} card{'s' if k != 1 else ''}: {indices}",
            ))
    return strategies


def default_strategies_4card() -> list[StrategyEntry]:
    """4-card hand 常見策略（pat / drop 1-4）。

    用於 Badugi（純 4-card）。
    """
    strategies: list[StrategyEntry] = []
    for k in range(0, 5):
        for combo in combinations(range(4), k):
            indices = list(combo)
            if k == 0:
                label = "Pat"
            elif k == 4:
                label = "Drop all"
            else:
                label = f"Drop {indices}"
            strategies.append(StrategyEntry(
                label=label,
                discard=indices,
                desc=f"Discard {k} card{'s' if k != 1 else ''}: {indices}",
            ))
    return strategies


def custom_strategies(specs: list[tuple[str, list[int]]]) -> list[StrategyEntry]:
    """自訂策略列表：[(label, discard_indices), ...]。"""
    return [
        StrategyEntry(label=lbl, discard=idx, desc=f"Discard {idx}")
        for lbl, idx in specs
    ]


# ----- 核心比較函數 -----


def _extract_target_equity(player_result: dict) -> float:
    """抽取 player result 的「整體 equity 指標」。

    優先 `equity`（split pot games）、否則 `win`（winner-takes-all）。
    """
    if "equity" in player_result:
        return float(player_result["equity"])
    if "win" in player_result:
        return float(player_result["win"])
    return 0.0


def compare_strategies(
    *,
    setup_fn: Callable[[], Any],
    calc_fn: Callable[[Any], dict],
    strategies: list[StrategyEntry],
    target_player: str,
    per_player_field: str = "per_player_policies",
) -> list[StrategyResult]:
    """跑各策略，回傳 sorted-by-equity 結果（降序）。

    Args:
        setup_fn: 0-arg callable 回傳 fresh input dataclass（每策略 deep copy 用）。
        calc_fn: 接 input → dict result（含 results list）。
        strategies: StrategyEntry 列表。
        target_player: 比較哪個 player 的 equity（如 "p2"）。
        per_player_field: input dataclass 上 per-player policy 的 attribute 名（預設 "per_player_policies"）。

    Returns:
        list[StrategyResult]，依 target_equity 降序排序。
    """
    results: list[StrategyResult] = []
    for strat in strategies:
        # Fresh input（避免狀態污染）
        inp = setup_fn()
        # 注入 per-player policy
        per_player = {
            target_player: FixedDiscardPolicy(
                discard_indices=list(strat.discard),
                name=f"fixed-{strat.discard}",
            ),
        }
        setattr(inp, per_player_field, per_player)
        # 跑 calc
        r = calc_fn(inp)
        # 抽 target player 結果
        try:
            target = next(p for p in r["results"] if p["player"] == target_player)
        except StopIteration:
            raise ValueError(
                f"target_player='{target_player}' 不在 result 中。可用：{[p['player'] for p in r['results']]}"
            )
        equity = _extract_target_equity(target)
        results.append(StrategyResult(
            label=strat.label,
            discard=list(strat.discard),
            target_equity=equity,
            raw_player_result=target,
            desc=strat.desc,
        ))
    # 降序排序
    return sorted(results, key=lambda r: r.target_equity, reverse=True)


# ----- 表格輸出 -----


def format_results_table(
    results: list[StrategyResult],
    target_player: str,
    schema: str = "auto",
) -> str:
    """格式化結果為文字表格（含完整 outcome 欄位）。

    Args:
        schema: "split" / "winner" / "auto"（依結果鍵自動偵測）。
    """
    if not results:
        return "(無結果)"

    # 偵測 schema
    sample = results[0].raw_player_result
    if schema == "auto":
        if "scoop" in sample and "board_only" in sample:
            schema = "drawmaha"  # board/hand 命名
        elif "scoop" in sample:
            schema = "split"  # hi/lo 命名
        else:
            schema = "winner"

    lines = []

    if schema == "drawmaha":
        header = (
            f"{'#':<3} {'Strategy':<28} {'Discard':<14} "
            f"{'Equity':>7} {'Scoop':>7} {'Hand':>7} {'Board':>7} "
            f"{'Split':>7} {'Quart':>7} {'Zero':>7}"
        )
        lines.append("-" * len(header))
        lines.append(header)
        lines.append("  Split = Hand + Board (pot 被 split 兩半，從 pot 視角)")
        lines.append("-" * len(header))
        for i, r in enumerate(results, 1):
            p = r.raw_player_result
            scoop = p["scoop"] * 100
            hand_only = p["hand_only"] * 100
            board_only = p["board_only"] * 100
            split = hand_only + board_only
            quart = (p.get("quartered_board", 0) + p.get("quartered_hand", 0)) * 100
            zero = p["zero"] * 100
            idx_str = str(r.discard) if r.discard else "[]"
            lines.append(
                f"{i:<3} {r.label:<28} {idx_str:<14} "
                f"{r.target_equity * 100:>6.2f}% {scoop:>6.2f}% {hand_only:>6.2f}% {board_only:>6.2f}% "
                f"{split:>6.2f}% {quart:>6.2f}% {zero:>6.2f}%"
            )
    elif schema == "split":
        # Hi/Lo split (lo8/bigo8/archie/badacey/badeucey)
        header = (
            f"{'#':<3} {'Strategy':<28} {'Discard':<14} "
            f"{'Equity':>7} {'Scoop':>7} {'Hi':>7} {'Lo':>7} "
            f"{'Split':>7} {'Quart':>7} {'Zero':>7}"
        )
        lines.append("-" * len(header))
        lines.append(header)
        lines.append("-" * len(header))
        for i, r in enumerate(results, 1):
            p = r.raw_player_result
            scoop = p["scoop"] * 100
            hi_only = p["hi_only"] * 100
            lo_only = p["lo_only"] * 100
            split = hi_only + lo_only
            quart = (p.get("quartered_hi", 0) + p.get("quartered_lo", 0)) * 100
            zero = p["zero"] * 100
            idx_str = str(r.discard) if r.discard else "[]"
            lines.append(
                f"{i:<3} {r.label:<28} {idx_str:<14} "
                f"{r.target_equity * 100:>6.2f}% {scoop:>6.2f}% {hi_only:>6.2f}% {lo_only:>6.2f}% "
                f"{split:>6.2f}% {quart:>6.2f}% {zero:>6.2f}%"
            )
    else:  # winner-takes-all
        header = (
            f"{'#':<3} {'Strategy':<28} {'Discard':<14} "
            f"{'Win':>7} {'Tie':>7} {'Lose':>7}"
        )
        lines.append("-" * len(header))
        lines.append(header)
        lines.append("-" * len(header))
        for i, r in enumerate(results, 1):
            p = r.raw_player_result
            win = p.get("win", 0) * 100
            tie = p.get("tie", 0) * 100
            lose = p.get("lose", 0) * 100
            idx_str = str(r.discard) if r.discard else "[]"
            lines.append(
                f"{i:<3} {r.label:<28} {idx_str:<14} "
                f"{win:>6.2f}% {tie:>6.2f}% {lose:>6.2f}%"
            )

    lines.append("-" * len(header))
    if results:
        best = results[0]
        lines.append(
            f"\n🏆 最佳策略：{best.label} (Discard {best.discard}) "
            f"→ {best.target_equity * 100:.2f}%"
        )
    return "\n".join(lines)
