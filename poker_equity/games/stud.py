"""Stud 系列 equity 計算（7-Card Stud + Stud Hi-Lo 8/B + Razz）。

Stud 系列特性：
- 每人最終 7 張（3 暗 + 4 明）
- 沒有 community board
- 各家明牌互相可見（影響 dead card 計算）
- 評估時選最強 5 張 from 7

⚠ PokerKit hand value 方向（重要）：
- 所有 hand class（高/低）都是「值越大 = 越強」
- 找 winner 一律用 max()
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from pokerkit import (
    EightOrBetterLowHand,
    RegularLowHand,
    StandardHighHand,
)

from poker_equity.core.card import (
    ALL_CARDS,
    StudHand,
    parse_hand,
    parse_stud_hand,
    make_stud_hand,
    validate_no_duplicates,
)
from poker_equity.exceptions import (
    InvalidCardError,
    MissingPlayerError,
    WrongCardCountError,
)


@dataclass
class StudInput:
    """Stud 系列玩家輸入。

    Attributes:
        dead_cards: 已知燒掉/不在 deck 的牌（如其他 fold 玩家明牌、dealer burn cards）。
                    這些卡會從 deck 移除，不會出現在 unknown 補牌或 sampler 抽牌中。
    """

    players: dict[str, StudHand]  # {"p1": StudHand(down=[...], up=[...])}
    trials: int = 10_000
    exact: bool = False
    seed: int | None = None
    dead_cards: list[str] = field(default_factory=list)


def parse_stud_input(
    shorthand: dict[str, str] | None = None,
    explicit: dict[str, tuple[str, str]] | None = None,
    trials: int = 10_000,
    exact: bool = False,
    seed: int | None = None,
    dead_cards_str: str = "",
) -> StudInput:
    """從 CLI 拿到的兩種格式擇一/混用。

    Args:
        shorthand: {"p1": "(AsKs)Qc", "p2": "(2c3c)4d"}
        explicit: {"p1": ("AsKs", "Qc"), "p2": ("2c3c", "4d")}（down, up）
        trials/exact/seed: 同其他遊戲
        dead_cards_str: 已知燒掉/不在 deck 的牌字串（如 "Ks2c3d"）。
                        這些卡會從 deck 移除，影響 equity 計算（特別是 Razz 與 Stud 中
                        對手翻面的牌、其他 fold 玩家的明牌）。

    Returns:
        StudInput
    """
    players: dict[str, StudHand] = {}
    if shorthand:
        for pid, s in shorthand.items():
            players[pid] = parse_stud_hand(s)
    if explicit:
        for pid, (down, up) in explicit.items():
            if pid in players:
                raise ValueError(f"玩家 {pid} 同時用了簡寫和明確旗標")
            players[pid] = make_stud_hand(down, up)

    if len(players) < 2:
        raise MissingPlayerError(
            f"至少需要 2 位玩家，目前只有 {len(players)} 位",
            f"Need at least 2 players, got {len(players)}",
            count=len(players),
        )

    # 驗證每人 ≤ 7 張（含未知）、所有已知牌不重複
    all_known_cards = []
    for pid, sh in players.items():
        if sh.total > 7:
            raise ValueError(f"{pid} 超過 7 張（{sh.total} 張）")
        if sh.total == 0:
            raise ValueError(f"{pid} 沒有任何牌")
        all_known_cards.extend(sh.all_known_cards)
    validate_no_duplicates(all_known_cards, context="所有玩家已知明暗牌合計")

    # 解析 dead cards
    dead_cards: list[str] = []
    if dead_cards_str:
        try:
            dead_cards = parse_hand(dead_cards_str)
        except InvalidCardError as e:
            raise WrongCardCountError(
                f"dead-cards「{dead_cards_str}」格式錯：{e.message_zh}",
                f"dead-cards format error",
                context="dead_cards",
            ) from e
        # 驗證 dead cards 自身無重複
        validate_no_duplicates(dead_cards, context="dead_cards 自身")
        # 驗證 dead cards 不與任何玩家已知牌重複
        validate_no_duplicates(
            all_known_cards + dead_cards,
            context="dead_cards 與玩家已知牌合計",
        )

    return StudInput(
        players=players,
        trials=trials,
        exact=exact,
        seed=seed,
        dead_cards=dead_cards,
    )


# ----- 三個 evaluator factory -----

def _make_high_evaluator():
    """Stud (high only)：用 StandardHighHand。"""

    def evaluate(seven_cards: list[str]):
        return StandardHighHand.from_game("".join(seven_cards), "")

    return evaluate


def _make_razz_evaluator():
    """Razz：用 RegularLowHand（A-5 lowball，順子同花無害）。"""

    def evaluate(seven_cards: list[str]):
        return RegularLowHand.from_game("".join(seven_cards), "")

    return evaluate


def _make_stud8_low_evaluator():
    """Stud Hi-Lo 的 low side：用 EightOrBetterLowHand。回傳 None 若無 qualify。"""

    def evaluate(seven_cards: list[str]):
        try:
            return EightOrBetterLowHand.from_game("".join(seven_cards), "")
        except Exception:
            return None

    return evaluate


def _make_no_qual_low_evaluator():
    """Stud Hi-Lo No Qualifier 的 lo side：用 RegularLowHand（同 Razz）。

    與 Stud8 不同：lo side 無 ≤8 qualifier，永遠有 lo winner（同 Razz）。
    """

    def evaluate(seven_cards: list[str]):
        return RegularLowHand.from_game("".join(seven_cards), "")

    return evaluate


# ----- Equity 計算（共用骨架）-----


def _calc_stud_equity_generic(
    inp: StudInput,
    game_name: str,
    is_split: bool,
    high_eval: Callable | None,
    low_eval: Callable | None,
) -> dict[str, Any]:
    """通用 Stud 計算函式。

    is_split=False：純 high (Stud) 或純 low (Razz)，high_eval 提供
    is_split=True：Stud Hi-Lo 8/B，high_eval + low_eval 都提供
    """
    start = time.perf_counter()

    used_cards: set[str] = set()
    for sh in inp.players.values():
        used_cards.update(sh.all_known_cards)
    # Dead cards 也排除（已知燒掉/不在 deck）
    used_cards.update(inp.dead_cards)
    remaining = [c for c in ALL_CARDS if c not in used_cards]

    pids = list(inp.players.keys())
    # 每個玩家需要補齊到 7 張 = 7 - 已知牌數（unknown 計入「需補」）
    cards_needed_per_player = {
        pid: 7 - len(inp.players[pid].all_known_cards) for pid in pids
    }
    total_to_deal = sum(cards_needed_per_player.values())

    if total_to_deal > len(remaining):
        raise ValueError(
            f"剩餘 {len(remaining)} 張不夠補完 {total_to_deal} 張"
        )

    # Stud 系列幾乎不可能窮舉（7 張完整 = 0；third street = 太多組合）
    # 一律用 Monte Carlo
    trials = inp.trials
    rng = random.Random(inp.seed) if inp.seed is not None else random.Random()

    if is_split:
        counters = {
            pid: {
                "scoop": 0,
                "shared_both": 0,
                "hi_only": 0,
                "lo_only": 0,
                "quartered_hi": 0,
                "quartered_lo": 0,
                "zero": 0,
                "equity_sum": 0.0,
            }
            for pid in pids
        }
    else:
        wins = {pid: 0 for pid in pids}
        ties = {pid: 0 for pid in pids}

    has_range = any(inp.players[pid].down_range is not None for pid in pids)

    completed = 0
    attempts = 0
    max_attempts = trials * 10

    while completed < trials and attempts < max_attempts:
        attempts += 1
        full_hands: dict[str, list[str]] = {}
        used_this_trial = set(used_cards)

        # 1. 為有 down_range 的 player 用 sampler 抽暗牌
        skip = False
        range_pids = [pid for pid in pids if inp.players[pid].down_range is not None]
        rng.shuffle(range_pids)
        for pid in range_pids:
            sh = inp.players[pid]
            sampler = sh.down_range
            available_for_sampler = [c for c in ALL_CARDS if c not in used_this_trial]
            sampled = sampler.sample(
                available_for_sampler,
                sh.up,  # up cards as context（pair sampler 用）
                [],
                sh.unknown_down,  # 預期抽幾張
                rng,
            )
            if sampled is None:
                skip = True
                break
            full_hands[pid] = sampled + list(sh.up)
            used_this_trial.update(sampled)
        if skip:
            continue

        # 2. 為其他 player 隨機補（unknown + 未來街）
        # 先算還需要的張數
        non_range_pids = [pid for pid in pids if inp.players[pid].down_range is None]
        remaining_for_others = [c for c in ALL_CARDS if c not in used_this_trial]
        # 對 range player：他們已有 sampler-given down + up，還缺未來 4 張（4-7 street）
        # 對 non-range player：缺 (7 - 已知)
        cards_each: dict[str, int] = {}
        for pid in pids:
            sh = inp.players[pid]
            if sh.down_range is not None:
                # 已給 sampler-down (unknown_down 張) + up，還缺 7 - sampler_down - len(up)
                cards_each[pid] = 7 - sh.unknown_down - len(sh.up)
            else:
                cards_each[pid] = 7 - len(sh.all_known_cards)

        total_to_extra = sum(cards_each.values())
        if total_to_extra > len(remaining_for_others):
            continue
        drawn = rng.sample(remaining_for_others, total_to_extra) if total_to_extra > 0 else []
        idx = 0
        for pid in pids:
            need = cards_each[pid]
            sh = inp.players[pid]
            extras = drawn[idx : idx + need]
            idx += need
            if sh.down_range is not None:
                # 已有 sampler-down + up，補 extras 為未來街
                full_hands[pid] = full_hands[pid] + extras
            else:
                full_hands[pid] = sh.all_known_cards + extras

        if is_split:
            _process_stud8_split(
                full_hands, high_eval, low_eval, counters, pids
            )
        else:
            _process_single_winner(
                full_hands, high_eval, wins, ties, pids
            )
        completed += 1

    trials = completed
    if trials == 0:
        from poker_equity.exceptions import EquityCalcError

        raise EquityCalcError(
            "無法完成任何 Stud 模擬：range 與已知 cards 衝突",
            "Could not complete any Stud simulation",
        )

    elapsed = time.perf_counter() - start

    results = []
    for pid in pids:
        sh = inp.players[pid]
        base = {
            "player": pid,
            "hole_cards": list(sh.down),
            "up_cards": list(sh.up),
            "unknown_down": sh.unknown_down,
            "unknown_up": sh.unknown_up,
            "hand": str(sh),  # 簡寫格式（含 ??）
        }
        if is_split:
            c = counters[pid]
            base.update(
                {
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
        else:
            win = wins[pid] / trials
            tie = ties[pid] / trials
            lose = max(0.0, 1.0 - win - tie)
            base.update(
                {
                    "win": round(win, 6),
                    "tie": round(tie, 6),
                    "lose": round(lose, 6),
                }
            )
        results.append(base)

    return {
        "game": game_name,
        "trials": trials,
        "exact": False,
        "elapsed_seconds": round(elapsed, 4),
        "seed": inp.seed,
        "results": results,
    }


def _process_single_winner(
    full_hands: dict[str, list[str]],
    evaluator: Callable,
    wins: dict[str, int],
    ties: dict[str, int],
    pids: list[str],
):
    """純 high 或純 low：一個贏家邏輯。max() 找最強。"""
    evaluated = {pid: evaluator(cards) for pid, cards in full_hands.items()}
    best = max(evaluated.values())
    winners = [pid for pid, h in evaluated.items() if h == best]
    if len(winners) == 1:
        wins[winners[0]] += 1
    else:
        for w in winners:
            ties[w] += 1


def _process_stud8_split(
    full_hands: dict[str, list[str]],
    high_eval: Callable,
    low_eval: Callable,
    counters: dict[str, dict],
    pids: list[str],
):
    """Stud Hi-Lo 8/B 分池邏輯。"""
    hi_hands = {pid: high_eval(cards) for pid, cards in full_hands.items()}
    hi_best = max(hi_hands.values())
    hi_winners = [pid for pid, h in hi_hands.items() if h == hi_best]
    hi_share_each = 1.0 / len(hi_winners)

    lo_hands = {pid: low_eval(cards) for pid, cards in full_hands.items()}
    qualified = {pid: h for pid, h in lo_hands.items() if h is not None}

    pot_hi, pot_lo = 0.5, 0.5
    if not qualified:
        pot_hi = 1.0
        pot_lo = 0.0
        lo_winners = []
        lo_share_each = 0.0
    else:
        lo_best = max(qualified.values())  # ⚠ max not min
        lo_winners = [pid for pid, h in qualified.items() if h == lo_best]
        lo_share_each = pot_lo / len(lo_winners) if lo_winners else 0.0

    for pid in pids:
        won_hi = pid in hi_winners
        won_lo = pid in lo_winners
        hi_split = len(hi_winners)
        lo_split = len(lo_winners)
        share = (pot_hi * hi_share_each if won_hi else 0.0) + (
            lo_share_each if won_lo else 0.0
        )
        counters[pid]["equity_sum"] += share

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


# ----- 對外 API -----


def calc_stud_equity(inp: StudInput) -> dict[str, Any]:
    """7-Card Stud (high only) equity。"""
    return _calc_stud_equity_generic(
        inp, "stud", is_split=False, high_eval=_make_high_evaluator(), low_eval=None
    )


def calc_razz_equity(inp: StudInput) -> dict[str, Any]:
    """Razz (A-5 lowball) equity。"""
    return _calc_stud_equity_generic(
        inp, "razz", is_split=False, high_eval=_make_razz_evaluator(), low_eval=None
    )


def calc_stud8_equity(inp: StudInput) -> dict[str, Any]:
    """Stud Hi-Lo 8/B equity。"""
    return _calc_stud_equity_generic(
        inp,
        "stud8",
        is_split=True,
        high_eval=_make_high_evaluator(),
        low_eval=_make_stud8_low_evaluator(),
    )


def calc_studhl_equity(inp: StudInput) -> dict[str, Any]:
    """Seven Card Stud Hi-Lo No Qualifier equity。

    規則：
    - 同 Stud Hi-Lo 結構（hi side + lo side split）
    - **Lo side 無 ≤8 qualifier**，永遠有 lo winner
    - Lo 用 Razz 規則（A-5 lowball，順子同花無害）
    - 永遠 50/50 split between hi winner 與 lo winner

    與 Stud8 差別：Stud8 lo 沒人 qualify → hi 通吃；本款永遠 split。
    """
    return _calc_stud_equity_generic(
        inp,
        "studhl",
        is_split=True,
        high_eval=_make_high_evaluator(),
        low_eval=_make_no_qual_low_evaluator(),
    )
