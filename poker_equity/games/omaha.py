"""Omaha 系列 equity 計算（PLO + LO8 + Limit O8）。

PLO（Pot-Limit Omaha）：
- 4 張手牌
- 必用恰好 2 張手 + 3 張 board
- 純 high

LO8 / LimitO8：
- 同 PLO 但分池
- High side：用 OmahaHoldemHand
- Low side：用 OmahaEightOrBetterLowHand（5 張 ≤ 8 unpaired qualifier）

PokerKit 的 OmahaHoldemHand 與 OmahaEightOrBetterLowHand
都自動處理 2+3 法則。
"""

from __future__ import annotations

import itertools
import random
import time
from dataclasses import dataclass
from typing import Any

from pokerkit import OmahaEightOrBetterLowHand, OmahaHoldemHand

from poker_equity.core.card import (
    ALL_CARDS,
    parse_hand,
    parse_hand_with_unknowns,
    validate_no_duplicates,
)
from poker_equity.core.five_card_omaha_range import (
    FiveCardOmahaSampler,
    looks_like_5card_omaha_range,
    parse_5card_omaha_range,
)
from poker_equity.core.plo_range import (
    PLOSampler,
    looks_like_plo_range,
    parse_plo_range,
)
from poker_equity.exceptions import (
    EquityCalcError,
    InvalidCardError,
    MissingPlayerError,
    WrongCardCountError,
)


# ----- Input dataclass -----


@dataclass
class OmahaInput:
    """Omaha equity 計算的 input。

    每位玩家三選一：
    1. specific cards：players[pid] = ["As","Ah","Ks","Kh"]
    2. unknown：unknown_per_player[pid] = 4（players[pid] = []）
    3. range：samplers[pid] = PLOSampler（players[pid] = [], unknown=0）
    """

    players: dict[str, list[str]]
    board: list[str]
    unknown_per_player: dict[str, int]
    samplers: dict[str, PLOSampler | None]
    trials: int = 10_000
    exact: bool = False
    seed: int | None = None
    range_input_strs: dict[str, str] | None = None


def parse_omaha_input(
    p_hands: dict[str, str],
    board_str: str = "",
    trials: int = 10_000,
    exact: bool = False,
    seed: int | None = None,
) -> OmahaInput:
    """解析 Omaha CLI input。

    每位玩家自動辨識三種輸入：
    1. specific：'AsKsQsJs'（4 張具體）
    2. unknown：'xxxxxxxx'（含 x/?）
    3. range：'random' / 'AAxx' / 'AKxx' / 'A2xx' / 'AAKK' / 'AAds' / 'AAKKds'
    """
    if len(p_hands) < 2:
        raise MissingPlayerError(
            f"至少需要 2 位玩家，目前只有 {len(p_hands)} 位",
            f"Need at least 2 players, got {len(p_hands)}",
            count=len(p_hands),
        )
    players: dict[str, list[str]] = {}
    unknown_per_player: dict[str, int] = {}
    samplers: dict[str, PLOSampler | None] = {}
    range_input_strs: dict[str, str] = {}
    all_known: list[str] = []

    for pid, hand_str in p_hands.items():
        # 1. 先判 range（PLO range 如 A2xx 含 'x' 但屬 range）
        if looks_like_plo_range(hand_str):
            try:
                sampler = parse_plo_range(hand_str)
            except (ValueError, InvalidCardError) as e:
                raise WrongCardCountError(
                    f"{pid} range「{hand_str}」解析失敗：{e}",
                    f"{pid} range '{hand_str}' parse failed",
                    context=pid,
                ) from e
            players[pid] = []
            unknown_per_player[pid] = 0
            samplers[pid] = sampler
            range_input_strs[pid] = hand_str
            continue

        # 2. unknown（含 ? 或 x、且不是 PLO range 短語）
        if "?" in hand_str or "x" in hand_str.lower():
            try:
                known, unk = parse_hand_with_unknowns(hand_str)
            except InvalidCardError as e:
                raise WrongCardCountError(
                    f"{pid} 手牌「{hand_str}」格式錯：{e.message_zh}",
                    f"{pid} hand '{hand_str}' format error",
                    context=pid,
                ) from e
            if len(known) + unk != 4:
                raise WrongCardCountError(
                    f"{pid} 手牌（Omaha 必為 4 張，含未知）：實際 {len(known) + unk} 張",
                    f"{pid} hand must be 4 cards, got {len(known) + unk}",
                    expected=4,
                    got=len(known) + unk,
                    context=pid,
                )
            players[pid] = known
            unknown_per_player[pid] = unk
            samplers[pid] = None
            all_known.extend(known)
            continue

        # 3. specific 4-card combo
        try:
            cards = parse_hand(hand_str)
        except InvalidCardError as e:
            raise WrongCardCountError(
                f"{pid} 手牌「{hand_str}」格式錯：{e.message_zh}",
                f"{pid} hand format error",
                context=pid,
            ) from e
        if len(cards) != 4:
            raise WrongCardCountError(
                f"{pid} 手牌（Omaha 必為 4 張）：實際 {len(cards)} 張",
                f"{pid} hand must be 4 cards, got {len(cards)}",
                expected=4,
                got=len(cards),
                context=pid,
            )
        players[pid] = cards
        unknown_per_player[pid] = 0
        samplers[pid] = None
        all_known.extend(cards)

    board = parse_hand(board_str)
    if len(board) not in (0, 3, 4, 5):
        raise ValueError(f"Board 張數錯：預期 0/3/4/5 張，實際 {len(board)} 張")
    all_known.extend(board)
    validate_no_duplicates(all_known, context="所有玩家已知手牌與 board 合計")
    return OmahaInput(
        players=players,
        board=board,
        unknown_per_player=unknown_per_player,
        samplers=samplers,
        trials=trials,
        exact=exact,
        seed=seed,
        range_input_strs=range_input_strs,
    )


# ----- High-only PLO equity -----


def _evaluate_plo_winners(
    players: dict[str, list[str]], board: list[str]
) -> list[str]:
    """評估 PLO 玩家在 5 張完整 board 下的贏家（high only）。"""
    hands = {
        pid: OmahaHoldemHand.from_game("".join(cards), "".join(board))
        for pid, cards in players.items()
    }
    best = max(hands.values())
    return [pid for pid, h in hands.items() if h == best]


def calc_plo_equity(inp: OmahaInput) -> dict[str, Any]:
    """PLO（high-only）equity 計算。支援 unknown / range player。"""
    start = time.perf_counter()

    pids = list(inp.players.keys())
    cards_to_deal_board = 5 - len(inp.board)
    has_unknown = sum(inp.unknown_per_player.values()) > 0
    has_range = any(inp.samplers.get(pid) for pid in pids)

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
                winners = _evaluate_plo_winners(inp.players, full_board)
                if len(winners) == 1:
                    wins[winners[0]] += 1
                else:
                    for w in winners:
                        ties[w] += 1
        else:
            for _ in range(trials):
                missing = rng.sample(remaining, cards_to_deal_board)
                full_board = list(inp.board) + missing
                winners = _evaluate_plo_winners(inp.players, full_board)
                if len(winners) == 1:
                    wins[winners[0]] += 1
                else:
                    for w in winners:
                        ties[w] += 1
    else:
        use_exact = False
        trials = inp.trials
        completed = 0
        attempts = 0
        max_attempts = trials * 10
        while completed < trials and attempts < max_attempts:
            attempts += 1
            outcome = _simulate_plo_trial(inp, rng, cards_to_deal_board, hi_only=True)
            if outcome is None:
                continue
            winners = outcome
            if len(winners) == 1:
                wins[winners[0]] += 1
            else:
                for w in winners:
                    ties[w] += 1
            completed += 1
        trials = completed
        if trials == 0:
            raise EquityCalcError(
                "無法完成任何模擬：range 與已知 cards 衝突",
                "Could not complete any simulation",
            )

    elapsed = time.perf_counter() - start
    results = []
    for pid in pids:
        win = wins[pid] / trials
        tie = ties[pid] / trials
        lose = max(0.0, 1.0 - win - tie)
        unk = inp.unknown_per_player[pid]
        sampler = inp.samplers.get(pid)
        if sampler is not None:
            display = (
                inp.range_input_strs.get(pid, "") if inp.range_input_strs else ""
            )
            hand_str = display or sampler.name
            range_used = sampler.name
        else:
            hand_str = "".join(inp.players[pid]) + "??" * unk
            range_used = ""
        results.append(
            {
                "player": pid,
                "hand": hand_str,
                "unknown_cards": unk,
                "range": range_used,
                "win": round(win, 6),
                "tie": round(tie, 6),
                "lose": round(lose, 6),
            }
        )
    return {
        "game": "plo",
        "trials": trials,
        "exact": use_exact,
        "elapsed_seconds": round(elapsed, 4),
        "seed": inp.seed,
        "board": "".join(inp.board),
        "board_street": _street_name(len(inp.board)),
        "results": results,
    }


# ----- LO8 / Limit O8 equity（split pot） -----


def _try_low(hole: list[str], board: list[str]):
    """嘗試做出 8-or-Better low；無法做時回傳 None。"""
    try:
        return OmahaEightOrBetterLowHand.from_game(
            "".join(hole), "".join(board)
        )
    except Exception:
        return None


def _evaluate_lo8_split(
    players: dict[str, list[str]], board: list[str]
) -> dict[str, dict[str, float]]:
    """評估 LO8 一手的池子分配。

    Returns:
        {pid: {"hi_share": 0.5, "lo_share": 0.5, "share": 1.0}, ...}
        share = hi_share + lo_share，總和為 1.0（若無 low qualify，則 hi 拿 1.0）
    """
    pids = list(players.keys())

    # High side（永遠有人贏）
    hi_hands = {
        pid: OmahaHoldemHand.from_game("".join(cards), "".join(board))
        for pid, cards in players.items()
    }
    hi_best = max(hi_hands.values())
    hi_winners = [pid for pid, h in hi_hands.items() if h == hi_best]
    hi_share_each = 1.0 / len(hi_winners)

    # Low side（可能無人 qualify）
    lo_hands = {pid: _try_low(cards, board) for pid, cards in players.items()}
    qualified = {pid: h for pid, h in lo_hands.items() if h is not None}

    pot_hi = 0.5
    pot_lo = 0.5
    if not qualified:
        # 沒人 qualify low → high 獨吞全池
        pot_hi = 1.0
        pot_lo = 0.0
        lo_winners = []
        lo_share_each = 0.0
    else:
        # ⚠ PokerKit 的 lowball hand value 與 high 同方向：值越大 = 越強。
        # 所以 wheel A2345 hand_value > 8-low hand_value，找贏家用 max()。
        lo_best = max(qualified.values())
        lo_winners = [pid for pid, h in qualified.items() if h == lo_best]
        lo_share_each = pot_lo / len(lo_winners) if lo_winners else 0.0

    out = {}
    for pid in pids:
        hi_share = pot_hi * hi_share_each if pid in hi_winners else 0.0
        lo_share = lo_share_each if pid in lo_winners else 0.0
        out[pid] = {
            "hi_share": hi_share,
            "lo_share": lo_share,
            "share": hi_share + lo_share,
            "won_hi": pid in hi_winners,
            "won_lo": pid in lo_winners,
            "hi_split_count": len(hi_winners),
            "lo_split_count": len(lo_winners),
            "low_qualified": bool(qualified),
        }
    return out


def calc_lo8_equity(inp: OmahaInput) -> dict[str, Any]:
    """LO8 / Limit O8 equity（split pot）。"""
    start = time.perf_counter()

    used_cards: set[str] = set()
    for cards in inp.players.values():
        used_cards.update(cards)
    used_cards.update(inp.board)
    remaining = [c for c in ALL_CARDS if c not in used_cards]
    cards_to_deal_board = 5 - len(inp.board)
    total_unknown = sum(inp.unknown_per_player.values())
    total_to_deal = cards_to_deal_board + total_unknown
    pids = list(inp.players.keys())

    # 累計各種 outcome 的次數
    counters = {
        pid: {
            "scoop": 0,           # 唯一贏雙邊（拿全池）
            "shared_both": 0,     # 贏雙邊但其中一邊有平分（拿 0.5–0.75）
            "hi_only": 0,         # 唯一贏 hi、不贏 lo（拿 hi 半 = 0.5）
            "lo_only": 0,         # 唯一贏 lo、不贏 hi（拿 lo 半 = 0.5）
            "quartered_hi": 0,    # 平分 hi、不贏 lo（拿 0.25）
            "quartered_lo": 0,    # 平分 lo、不贏 hi（拿 0.25）
            "zero": 0,            # 什麼都沒拿到
            "equity_sum": 0.0,
        }
        for pid in pids
    }

    has_unknown = total_unknown > 0
    has_range = any(inp.samplers.get(pid) for pid in pids)

    from math import comb

    if has_unknown or has_range:
        use_exact = False
        trials = inp.trials
    else:
        enum_count = comb(len(remaining), cards_to_deal_board) if cards_to_deal_board > 0 else 1
        use_exact = inp.exact or (cards_to_deal_board == 0) or (enum_count <= max(inp.trials, 5_000))
        trials = enum_count if use_exact else inp.trials

    rng_lo8 = random.Random(inp.seed) if inp.seed is not None else random.Random()

    def _accumulate_splits(splits: dict):
        """收 splits dict 進 counters。"""
        for pid in pids:
            s = splits[pid]
            counters[pid]["equity_sum"] += s["share"]
            won_hi = s["won_hi"]
            won_lo = s["won_lo"]
            hi_split = s["hi_split_count"]
            lo_split = s["lo_split_count"]
            qualified = s["low_qualified"]
            if won_hi and won_lo:
                if hi_split == 1 and lo_split == 1:
                    counters[pid]["scoop"] += 1
                else:
                    counters[pid]["shared_both"] += 1
            elif won_hi:
                if hi_split == 1:
                    counters[pid]["hi_only"] += 1
                else:
                    counters[pid]["quartered_hi"] += 1
            elif won_lo:
                if lo_split == 1:
                    counters[pid]["lo_only"] += 1
                else:
                    counters[pid]["quartered_lo"] += 1
            else:
                counters[pid]["zero"] += 1

    def _process_board(full_board: list[str], full_players: dict[str, list[str]] | None = None):
        players_to_use = full_players if full_players is not None else inp.players
        splits = _evaluate_lo8_split(players_to_use, full_board)
        for pid in pids:
            s = splits[pid]
            counters[pid]["equity_sum"] += s["share"]
            won_hi = s["won_hi"]
            won_lo = s["won_lo"]
            hi_split = s["hi_split_count"]
            lo_split = s["lo_split_count"]
            qualified = s["low_qualified"]

            if won_hi and won_lo:
                if hi_split == 1 and lo_split == 1:
                    # Pure scoop：拿走全池 1.0
                    counters[pid]["scoop"] += 1
                else:
                    # 至少分到雙邊但有 split：拿 0.5 ~ 0.75 不等
                    counters[pid]["shared_both"] += 1
            elif won_hi:
                if hi_split == 1:
                    counters[pid]["hi_only"] += 1
                else:
                    counters[pid]["quartered_hi"] += 1
            elif won_lo:
                if lo_split == 1:
                    counters[pid]["lo_only"] += 1
                else:
                    counters[pid]["quartered_lo"] += 1
            else:
                if not qualified and not won_hi:
                    counters[pid]["zero"] += 1
                elif qualified and not won_hi and not won_lo:
                    counters[pid]["zero"] += 1
                else:
                    counters[pid]["zero"] += 1

    if use_exact:
        for missing in itertools.combinations(remaining, cards_to_deal_board):
            _process_board(list(inp.board) + list(missing))
    elif has_range:
        # 有 range player，用 _simulate_plo_trial 處理 (hi_only=False 回傳 split dict)
        completed = 0
        attempts = 0
        max_attempts = trials * 10
        while completed < trials and attempts < max_attempts:
            attempts += 1
            outcome = _simulate_plo_trial(inp, rng_lo8, cards_to_deal_board, hi_only=False)
            if outcome is None:
                continue
            _accumulate_splits(outcome)
            completed += 1
        trials = completed
        if trials == 0:
            raise EquityCalcError(
                "無法完成任何 LO8 模擬：range 與已知 cards 衝突",
                "Could not complete any LO8 simulation",
            )
    else:
        # 純 unknown 路徑（無 range）
        for _ in range(trials):
            drawn = rng_lo8.sample(remaining, total_to_deal)
            idx = 0
            full_players = {}
            for pid in pids:
                unk = inp.unknown_per_player[pid]
                full_players[pid] = inp.players[pid] + drawn[idx : idx + unk]
                idx += unk
            full_board = list(inp.board) + drawn[idx : idx + cards_to_deal_board]
            _process_board(full_board, full_players)

    elapsed = time.perf_counter() - start

    results = []
    for pid in pids:
        c = counters[pid]
        unk = inp.unknown_per_player[pid]
        sampler = inp.samplers.get(pid)
        if sampler is not None:
            display = (
                inp.range_input_strs.get(pid, "") if inp.range_input_strs else ""
            )
            hand_str = display or sampler.name
            range_used = sampler.name
        else:
            hand_str = "".join(inp.players[pid]) + "??" * unk
            range_used = ""
        results.append(
            {
                "player": pid,
                "hand": hand_str,
                "unknown_cards": unk,
                "range": range_used,
                "scoop": round(c["scoop"] / trials, 6),
                "shared_both": round(c["shared_both"] / trials, 6),
                "hi_only": round(c["hi_only"] / trials, 6),
                "lo_only": round(c["lo_only"] / trials, 6),
                "quartered_hi": round(c["quartered_hi"] / trials, 6),
                "quartered_lo": round(c["quartered_lo"] / trials, 6),
                "zero": round(c["zero"] / trials, 6),
                "equity": round(c["equity_sum"] / trials, 6),
            }
        )

    return {
        "game": "lo8",
        "trials": trials,
        "exact": use_exact,
        "elapsed_seconds": round(elapsed, 4),
        "seed": inp.seed,
        "board": "".join(inp.board),
        "board_street": _street_name(len(inp.board)),
        "results": results,
    }


def _street_name(n_board_cards: int) -> str:
    """根據 board 張數回傳街名。"""
    return {0: "preflop", 3: "flop", 4: "turn", 5: "river"}.get(
        n_board_cards, f"{n_board_cards}_cards"
    )


def _simulate_plo_trial(
    inp: OmahaInput,
    rng: random.Random,
    cards_to_deal_board: int,
    hi_only: bool = True,
) -> list[str] | dict | None:
    """跑一次 PLO Monte Carlo trial（處理 range + unknown player）。

    Returns:
        - hi_only=True：winners list（PLO high）；None = 跳 trial
        - hi_only=False：split dict（{pid: {hi_share, lo_share, ...}}）；None = 跳
    """
    pids = list(inp.players.keys())
    fixed_cards: set[str] = set()
    for cards in inp.players.values():
        fixed_cards.update(cards)
    fixed_cards.update(inp.board)

    # 1. range player 各抽一個 4-card combo（順序隨機避免偏差）
    full_players: dict[str, list[str]] = {pid: list(inp.players[pid]) for pid in pids}
    range_pids = [pid for pid in pids if inp.samplers.get(pid)]
    rng.shuffle(range_pids)
    for pid in range_pids:
        sampler = inp.samplers[pid]
        available = [c for c in ALL_CARDS if c not in fixed_cards]
        combo = sampler.sample(available, rng)
        if combo is None:
            return None
        full_players[pid] = list(combo)
        fixed_cards.update(combo)

    # 2. unknown 補 + board 補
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

    if hi_only:
        return _evaluate_plo_winners(full_players, full_board)
    else:
        return _evaluate_lo8_split(full_players, full_board)


# ============================================================================
# 5-card Omaha 變體：PLO5 / Big O / Courchevel / Courchevel Hi-Lo
# ============================================================================
#
# PLO5           = 5-Card Pot-Limit Omaha（同 PLO 結構，但 5 張底）— High only
# Big O          = 5-Card PLO Hi-Lo 8-or-Better split（業界標準 Big O 定義）
# Courchevel     = 5-Card PLO 但 pre-flop 已翻 1 張 board card — High only
# Courchevel 8   = Courchevel Hi-Lo 8-or-Better + 1 張 pre-flop board
#
# ⚠️ 命名澄清：
# - 「Big O」業界專指 Hi-Lo split 版本（含 ≤8 qualifier），不是 hi-only
# - 5-Card PLO hi-only 稱 PLO5
#
# 對 equity calculator 而言：
# - PokerKit OmahaHoldemHand / OmahaEightOrBetterLowHand 接受 5 張 hole（自動枚舉 C(5,2)）
# - calc_plo_equity / calc_lo8_equity / _simulate_plo_trial / _evaluate_* 全部可複用


def parse_5card_omaha_input(
    p_hands: dict[str, str],
    board_str: str = "",
    trials: int = 10_000,
    exact: bool = False,
    seed: int | None = None,
) -> OmahaInput:
    """解析 5-card Omaha 系列（PLO5 / Big O / Courchevel / Courchevel8）CLI input。

    每位玩家三種輸入：
    1. specific：'AsKsQsJsTs'（5 張具體，10 chars）
    2. unknown：'xxxxxxxxxx'（含 x/?，10 字元 = 5 張未知）
    3. range：'AAxxx' / 'A2xxx' / 'AAAxx' / 'AAKKx' / 'random' / 'any'（5 chars 或 keyword）

    Board 接 0/1/3/4/5 張（1 為 Courchevel 預翻）。
    """
    if len(p_hands) < 2:
        raise MissingPlayerError(
            f"至少需要 2 位玩家，目前只有 {len(p_hands)} 位",
            f"Need at least 2 players, got {len(p_hands)}",
            count=len(p_hands),
        )
    players: dict[str, list[str]] = {}
    unknown_per_player: dict[str, int] = {}
    samplers: dict[str, PLOSampler | None] = {}
    range_input_strs: dict[str, str] = {}
    all_known: list[str] = []

    for pid, hand_str in p_hands.items():
        # 1. 先試 5-card omaha range（如 AAxxx / A2xxx / AAAxx / AAKKx / random）
        if looks_like_5card_omaha_range(hand_str):
            try:
                sampler = parse_5card_omaha_range(hand_str)
            except ValueError as e:
                raise WrongCardCountError(
                    f"{pid} range「{hand_str}」解析失敗：{e}",
                    f"{pid} range '{hand_str}' parse failed",
                    context=pid,
                ) from e
            players[pid] = []
            unknown_per_player[pid] = 0
            samplers[pid] = sampler
            range_input_strs[pid] = hand_str
            continue

        # 2. unknown（含 ? 或 x；range 已先排除）
        if "?" in hand_str or "x" in hand_str.lower():
            try:
                known, unk = parse_hand_with_unknowns(hand_str)
            except InvalidCardError as e:
                raise WrongCardCountError(
                    f"{pid} 手牌「{hand_str}」格式錯：{e.message_zh}",
                    f"{pid} hand '{hand_str}' format error",
                    context=pid,
                ) from e
            if len(known) + unk != 5:
                raise WrongCardCountError(
                    f"{pid} 手牌（5-card Omaha 必為 5 張，含未知）：實際 {len(known) + unk} 張",
                    f"{pid} hand must be 5 cards, got {len(known) + unk}",
                    expected=5,
                    got=len(known) + unk,
                    context=pid,
                )
            players[pid] = known
            unknown_per_player[pid] = unk
            samplers[pid] = None
            all_known.extend(known)
            continue

        # 3. specific 5-card combo
        try:
            cards = parse_hand(hand_str)
        except InvalidCardError as e:
            raise WrongCardCountError(
                f"{pid} 手牌「{hand_str}」格式錯：{e.message_zh}",
                f"{pid} hand format error",
                context=pid,
            ) from e
        if len(cards) != 5:
            raise WrongCardCountError(
                f"{pid} 手牌（5-card Omaha 必為 5 張）：實際 {len(cards)} 張",
                f"{pid} hand must be 5 cards, got {len(cards)}",
                expected=5,
                got=len(cards),
                context=pid,
            )
        players[pid] = cards
        unknown_per_player[pid] = 0
        samplers[pid] = None
        all_known.extend(cards)

    board = parse_hand(board_str)
    if len(board) not in (0, 1, 3, 4, 5):
        raise ValueError(
            f"Board 張數錯：5-card Omaha 預期 0/1/3/4/5 張（1 為 Courchevel），實際 {len(board)} 張"
        )
    all_known.extend(board)
    validate_no_duplicates(all_known, context="所有玩家已知手牌與 board 合計")
    return OmahaInput(
        players=players,
        board=board,
        unknown_per_player=unknown_per_player,
        samplers=samplers,
        trials=trials,
        exact=exact,
        seed=seed,
        range_input_strs=range_input_strs,
    )


def calc_plo5_equity(inp: OmahaInput) -> dict[str, Any]:
    """PLO5（5-Card Pot-Limit Omaha，high only）equity。

    PokerKit OmahaHoldemHand 自動處理 5 hole cards 的 C(5,2) × C(board,3) 枚舉。
    完全複用 calc_plo_equity 主迴圈。
    """
    result = calc_plo_equity(inp)
    result["game"] = "plo5"
    return result


def calc_bigo_equity(inp: OmahaInput) -> dict[str, Any]:
    """Big O（5-Card PLO Hi-Lo 8-or-Better split）equity。

    業界標準 Big O 定義 = 5-Card PLO + Hi-Lo split with ≤8 qualifier。
    """
    result = calc_lo8_equity(inp)
    result["game"] = "bigo"
    return result


def calc_courchevel_equity(inp: OmahaInput) -> dict[str, Any]:
    """Courchevel（5-Card PLO + 1 張 pre-flop board）equity，high only。

    對 calculator 而言與 PLO5 等價（PokerKit 評估時 board 完整 = 5 張）。
    差別僅在 dealing structure 容許 board=1 的初始狀態。
    """
    result = calc_plo_equity(inp)
    result["game"] = "courchevel"
    return result


def calc_courchevel8_equity(inp: OmahaInput) -> dict[str, Any]:
    """Courchevel Hi-Lo（5-card PLO8 + 1 張 pre-flop board）equity。"""
    result = calc_lo8_equity(inp)
    result["game"] = "courchevel8"
    return result
