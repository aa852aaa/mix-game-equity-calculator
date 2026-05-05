"""Hold'em 系列 equity 計算（NLHE + LHE）。

NLHE 與 LHE 的 hand evaluation 完全一致；下注結構不影響 equity。

實作方式：
1. 移除已知牌（玩家手牌 + board）
2. 若 board 已 5 張：直接評估、不需模擬
3. 若 board < 5 張：
   - exact=True 且未發牌 ≤ ~2,000 種 → 窮舉
   - 否則 Monte Carlo

Hand evaluation 用 PokerKit 的 `StandardHighHand`。
"""

from __future__ import annotations

import itertools
import random
import time
from dataclasses import dataclass
from typing import Any

from pokerkit import StandardHighHand

from poker_equity.core.card import (
    ALL_CARDS,
    parse_hand,
    parse_hand_with_unknowns,
    validate_no_duplicates,
)
from poker_equity.core.range import looks_like_range, parse_range
from poker_equity.exceptions import (
    EquityCalcError,
    InvalidCardError,
    MissingPlayerError,
    WrongCardCountError,
)


# ----- Constants -----

GAMES = {"nlhe", "lhe"}  # 共用實作


# ----- Input dataclass -----


@dataclass
class HoldemInput:
    """Hold'em equity 計算的 input。

    每位玩家三選一：
    1. specific hand：players[pid] = ["As", "Ks"]
    2. unknown：unknown_per_player[pid] = 2（players[pid] = []）
    3. range：ranges[pid] = [(c1, c2), ...]（players[pid] = [], unknown=0）
    """

    players: dict[str, list[str]]   # 已知 hole cards（specific 用）
    board: list[str]
    unknown_per_player: dict[str, int]  # unknown 用
    ranges: dict[str, list[tuple[str, str]]]  # range 用（empty = 不用 range）
    trials: int = 10_000
    exact: bool = False
    seed: int | None = None
    range_input_strs: dict[str, str] | None = None  # 給 output 顯示原 range 字串


def parse_holdem_input(
    p_hands: dict[str, str],
    board_str: str = "",
    trials: int = 10_000,
    exact: bool = False,
    seed: int | None = None,
) -> HoldemInput:
    """從 CLI 字串建 HoldemInput。

    每位玩家自動辨識三種輸入：
    1. specific hand：'AsKs'（含具體 suit 字符）
    2. unknown：'xxxx' 或 '????'（含 x/?）
    3. range：'AKs+'、'QQ+'、'AKs,QQ' 等
    """
    if len(p_hands) < 2:
        raise MissingPlayerError(
            f"至少需要 2 位玩家，目前只有 {len(p_hands)} 位",
            f"Need at least 2 players, got {len(p_hands)}",
            count=len(p_hands),
        )

    players: dict[str, list[str]] = {}
    unknown_per_player: dict[str, int] = {}
    ranges: dict[str, list[tuple[str, str]]] = {}
    range_input_strs: dict[str, str] = {}
    all_known: list[str] = []

    for pid, hand_str in p_hands.items():
        # 1. 含 ? 或 x → 視為 unknown
        if "?" in hand_str or "x" in hand_str.lower():
            try:
                known, unk = parse_hand_with_unknowns(hand_str)
            except InvalidCardError as e:
                raise WrongCardCountError(
                    f"{pid} 手牌「{hand_str}」格式錯：{e.message_zh}",
                    f"{pid} hand '{hand_str}' format error",
                    context=pid,
                ) from e
            if len(known) + unk != 2:
                raise WrongCardCountError(
                    f"{pid} 手牌（Hold'em 必為 2 張，含未知）：實際 {len(known) + unk} 張",
                    f"{pid} hand must be 2 cards, got {len(known) + unk}",
                    expected=2,
                    got=len(known) + unk,
                    context=pid,
                )
            players[pid] = known
            unknown_per_player[pid] = unk
            ranges[pid] = []
            all_known.extend(known)
            continue

        # 2. 看起來像 range（含 +、-、,、結尾 o、pair 等）
        if looks_like_range(hand_str):
            try:
                rng_combos = parse_range(hand_str)
            except (ValueError, InvalidCardError) as e:
                raise WrongCardCountError(
                    f"{pid} range「{hand_str}」解析失敗：{e}",
                    f"{pid} range '{hand_str}' parse failed",
                    context=pid,
                ) from e
            if not rng_combos:
                raise WrongCardCountError(
                    f"{pid} range「{hand_str}」展開為空",
                    f"{pid} range '{hand_str}' empty",
                    context=pid,
                )
            players[pid] = []
            unknown_per_player[pid] = 0
            ranges[pid] = rng_combos
            range_input_strs[pid] = hand_str
            continue

        # 3. specific hand（4 字符 'AsKs'）
        try:
            cards = parse_hand(hand_str)
        except InvalidCardError as e:
            raise WrongCardCountError(
                f"{pid} 手牌「{hand_str}」格式錯：{e.message_zh}",
                f"{pid} hand '{hand_str}' format error",
                context=pid,
            ) from e
        if len(cards) != 2:
            raise WrongCardCountError(
                f"{pid} 手牌（Hold'em 必為 2 張）：實際 {len(cards)} 張",
                f"{pid} hand must be 2 cards, got {len(cards)}",
                expected=2,
                got=len(cards),
                context=pid,
            )
        players[pid] = cards
        unknown_per_player[pid] = 0
        ranges[pid] = []
        all_known.extend(cards)

    board = parse_hand(board_str)
    if len(board) not in (0, 3, 4, 5):
        raise ValueError(
            f"Board 張數錯：預期 0/3/4/5 張，實際 {len(board)} 張"
        )
    all_known.extend(board)
    validate_no_duplicates(all_known, context="所有玩家已知手牌與 board 合計")

    return HoldemInput(
        players=players,
        board=board,
        unknown_per_player=unknown_per_player,
        ranges=ranges,
        range_input_strs=range_input_strs,
        trials=trials,
        exact=exact,
        seed=seed,
    )


# ----- Hand evaluation -----


def evaluate_hand(hole_cards: list[str], board: list[str]) -> StandardHighHand:
    """用 PokerKit 評估 Hold'em 5-from-7 高牌。

    Args:
        hole_cards: 2 張 hole cards 字串 list。
        board: 5 張 board cards 字串 list。

    Returns:
        StandardHighHand instance（可比較）。
    """
    hole_str = "".join(hole_cards)
    board_str = "".join(board)
    return StandardHighHand.from_game(hole_str, board_str)


def _evaluate_winners(
    players: dict[str, list[str]], board: list[str]
) -> list[str]:
    """評估所有玩家在固定 board 下，誰贏。

    Args:
        players: {"p1": ["As","Ks"], ...}
        board: 5 張完整 board。

    Returns:
        贏家 player id list（多個 = 平手）。
    """
    hands = {pid: evaluate_hand(cards, board) for pid, cards in players.items()}
    best = max(hands.values())
    return [pid for pid, h in hands.items() if h == best]


# ----- Equity calculation -----


def calc_equity(inp: HoldemInput) -> dict[str, Any]:
    """主函式：算 equity。

    自動決定窮舉 vs Monte Carlo：
    - 全 specific hand + board 5 張：trials=1（直接評估）
    - 全 specific hand + board < 5：合理時窮舉
    - 含 unknown 或 range：強制 Monte Carlo

    Args:
        inp: HoldemInput。

    Returns:
        result dict。
    """
    start = time.perf_counter()

    pids = list(inp.players.keys())
    cards_to_deal_board = 5 - len(inp.board)

    has_unknown = sum(inp.unknown_per_player.values()) > 0
    has_range = any(inp.ranges.get(pid) for pid in pids)

    wins = {pid: 0 for pid in pids}
    ties = {pid: 0 for pid in pids}

    rng = random.Random(inp.seed) if inp.seed is not None else random.Random()

    # 全 specific 才考慮窮舉
    if not has_unknown and not has_range:
        used_cards: set[str] = set()
        for cards in inp.players.values():
            used_cards.update(cards)
        used_cards.update(inp.board)
        remaining = [c for c in ALL_CARDS if c not in used_cards]

        from math import comb

        enum_count = comb(len(remaining), cards_to_deal_board) if cards_to_deal_board > 0 else 1
        use_exact = inp.exact or (cards_to_deal_board == 0) or (enum_count <= max(inp.trials, 5_000))
        trials = enum_count if use_exact else inp.trials

        if use_exact:
            for missing in itertools.combinations(remaining, cards_to_deal_board):
                full_board = list(inp.board) + list(missing)
                winners = _evaluate_winners(inp.players, full_board)
                if len(winners) == 1:
                    wins[winners[0]] += 1
                else:
                    for w in winners:
                        ties[w] += 1
        else:
            for _ in range(trials):
                missing = rng.sample(remaining, cards_to_deal_board)
                full_board = list(inp.board) + missing
                winners = _evaluate_winners(inp.players, full_board)
                if len(winners) == 1:
                    wins[winners[0]] += 1
                else:
                    for w in winners:
                        ties[w] += 1
    else:
        # Monte Carlo 含 range/unknown
        use_exact = False
        trials = inp.trials
        skipped = 0
        completed = 0
        max_attempts = trials * 5  # 防 range 衝突無限重試
        attempts = 0

        while completed < trials and attempts < max_attempts:
            attempts += 1
            outcome = _simulate_one_trial(inp, rng, cards_to_deal_board)
            if outcome is None:
                skipped += 1
                continue
            winners = outcome
            if len(winners) == 1:
                wins[winners[0]] += 1
            else:
                for w in winners:
                    ties[w] += 1
            completed += 1
        trials = completed
        if completed == 0:
            raise EquityCalcError(
                "無法完成任何模擬：range 與已知 cards 衝突太多",
                "Could not complete any simulation: range conflicts",
            )

    elapsed = time.perf_counter() - start

    results = []
    for pid in pids:
        win = wins[pid] / trials
        tie = ties[pid] / trials
        lose = max(0.0, 1.0 - win - tie)
        unk = inp.unknown_per_player[pid]
        rng_combos = inp.ranges.get(pid, [])
        if rng_combos:
            display_input = (
                inp.range_input_strs.get(pid, "") if inp.range_input_strs else ""
            )
            hand_str = display_input or f"<range:{len(rng_combos)} combos>"
        else:
            hand_str = "".join(inp.players[pid]) + "??" * unk
        results.append(
            {
                "player": pid,
                "hand": hand_str,
                "unknown_cards": unk,
                "range_combos": len(rng_combos),
                "win": round(win, 6),
                "tie": round(tie, 6),
                "lose": round(lose, 6),
            }
        )

    return {
        "game": "nlhe",  # cli.py 會 override 為 nlhe / lhe
        "trials": trials,
        "exact": use_exact,
        "elapsed_seconds": round(elapsed, 4),
        "seed": inp.seed,
        "board": "".join(inp.board),  # 板牌字串（空字串 = preflop）
        "board_street": _street_name(len(inp.board)),
        "results": results,
    }


def _street_name(n_board_cards: int) -> str:
    """根據 board 張數回傳街名。"""
    return {0: "preflop", 3: "flop", 4: "turn", 5: "river"}.get(
        n_board_cards, f"{n_board_cards}_cards"
    )


def _simulate_one_trial(
    inp: HoldemInput, rng: random.Random, cards_to_deal_board: int
) -> list[str] | None:
    """跑一次 Monte Carlo trial（處理 range + unknown）。

    Returns:
        winners list，或 None 表示 trial 因 range 衝突跳過。
    """
    pids = list(inp.players.keys())
    fixed_cards: set[str] = set()
    for cards in inp.players.values():
        fixed_cards.update(cards)
    fixed_cards.update(inp.board)

    # 1. range player 各選一個 combo（順序隨機避免偏差）
    full_players: dict[str, list[str]] = {pid: list(inp.players[pid]) for pid in pids}
    range_pids = [pid for pid in pids if inp.ranges.get(pid)]
    rng.shuffle(range_pids)
    for pid in range_pids:
        valid = [
            (c1, c2)
            for c1, c2 in inp.ranges[pid]
            if c1 not in fixed_cards and c2 not in fixed_cards
        ]
        if not valid:
            return None  # 跳 trial
        chosen = valid[rng.randrange(len(valid))]
        full_players[pid] = list(chosen)
        fixed_cards.add(chosen[0])
        fixed_cards.add(chosen[1])

    # 2. unknown player 補牌
    remaining = [c for c in ALL_CARDS if c not in fixed_cards]
    total_unknown = sum(inp.unknown_per_player.values())
    total_to_draw = total_unknown + cards_to_deal_board
    if total_to_draw > len(remaining):
        return None
    drawn = rng.sample(remaining, total_to_draw)
    idx = 0
    for pid in pids:
        unk = inp.unknown_per_player[pid]
        if unk > 0:
            full_players[pid] = full_players[pid] + drawn[idx : idx + unk]
            idx += unk
    full_board = list(inp.board) + drawn[idx : idx + cards_to_deal_board]

    return _evaluate_winners(full_players, full_board)
