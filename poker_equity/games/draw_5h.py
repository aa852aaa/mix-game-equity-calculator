"""5-card Draw High（5-card Draw Poker，傳統高牌）。

規則：
- 5 張底牌（無 community）
- N 次抽牌（傳統 1 次，無上限版本可多次）
- 純比 high hand（standard high）
- 牌型大小：Royal flush > Straight flush > Quads > Full house > Flush > Straight
            > Trips > Two pair > Pair > High card
- A 為 high（也可作 low 在 wheel 順子 A-2-3-4-5 中）

PokerKit 用 StandardHighHand 評估（max() 找贏家）。

DrawPolicy（對手抽牌策略）：
- basic: 永遠 stand pat
- pair-or-better: 已成對子+ 視 hand category 換少張，否則換 3
- heuristic（推薦）：教科書策略（pat ≥flush，trips 換 2，two pair 換 1，pair 換 3，高牌看 4-flush draw）
"""

from __future__ import annotations

import logging
import random
import time
from collections import Counter
from dataclasses import dataclass
from typing import Any, Protocol

from pokerkit import StandardHighHand

from poker_equity.core.card import (
    ALL_CARDS,
    parse_hand_with_unknowns,
    validate_no_duplicates,
)
from poker_equity.core.five_card_draw_range import (
    FiveCardDrawSampler,
    looks_like_5card_draw_range,
    parse_5card_draw_range,
)
from poker_equity.exceptions import (
    EquityCalcError,
    InvalidCardError,
    MissingPlayerError,
    WrongCardCountError,
)

logger = logging.getLogger(__name__)


# ----- Helpers -----


_RANK_VALUE_HIGH = {
    "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7,
    "8": 8, "9": 9, "T": 10, "J": 11, "Q": 12, "K": 13, "A": 14,
}


def _rank_value_high(rank: str) -> int:
    """High poker rank value：2=2、A=14。"""
    return _RANK_VALUE_HIGH[rank]


def _hand_category(hand: list[str]) -> str:
    """偵測 5-card hand category（用於 heuristic policy）。

    Returns: 'straight_flush' / 'quads' / 'full_house' / 'flush' / 'straight'
             / 'trips' / 'two_pair' / 'pair' / 'high_card'
    """
    if len(hand) != 5:
        return "high_card"
    ranks = [c[0] for c in hand]
    suits = [c[1] for c in hand]
    rank_counts = Counter(ranks)
    counts = sorted(rank_counts.values(), reverse=True)
    is_flush = len(set(suits)) == 1

    rank_vals = sorted(_rank_value_high(r) for r in ranks)
    is_straight = (
        len(set(rank_vals)) == 5
        and (rank_vals[-1] - rank_vals[0] == 4)
    ) or rank_vals == [2, 3, 4, 5, 14]  # wheel A-2-3-4-5

    if is_straight and is_flush:
        return "straight_flush"
    if counts == [4, 1]:
        return "quads"
    if counts == [3, 2]:
        return "full_house"
    if is_flush:
        return "flush"
    if is_straight:
        return "straight"
    if counts == [3, 1, 1]:
        return "trips"
    if counts == [2, 2, 1]:
        return "two_pair"
    if counts == [2, 1, 1, 1]:
        return "pair"
    return "high_card"


# ----- DrawPolicy -----


class Draw5hPolicy(Protocol):
    """5-card Draw High 抽牌策略介面。"""

    name: str

    def decide(self, hand: list[str], draws_left: int) -> list[int]:
        """回傳要丟的卡片 index list。"""
        ...


class Draw5hBasicPolicy:
    """永遠 stand pat。"""

    name = "basic"

    def decide(self, hand: list[str], draws_left: int) -> list[int]:
        """永遠不換。"""
        return []


class Draw5hPairOrBetterPolicy:
    """有 pair+ pat；無 pair 換 3 張（保留 2 張高）。"""

    name = "pair-or-better"

    def decide(self, hand: list[str], draws_left: int) -> list[int]:
        """簡化策略：pair+ pat、其餘換 3。"""
        cat = _hand_category(hand)
        if cat != "high_card":
            return []
        # 高牌 → 保留前 2 張（最高 rank），換 3
        rank_vals = [_rank_value_high(c[0]) for c in hand]
        sorted_idx = sorted(range(5), key=lambda i: rank_vals[i], reverse=True)
        keep = set(sorted_idx[:2])
        return [i for i in range(5) if i not in keep]


class Draw5hHeuristicPolicy:
    """5-card draw high 教科書策略（推薦預設）：

    | 牌型 | 換幾張 | 保留 |
    |---|---|---|
    | straight_flush / quads / full_house / flush / straight | 0 | pat |
    | trips | 2 | 三張 trips |
    | two_pair | 1 | 兩對（換 kicker）|
    | pair | 3 | 對子 |
    | 高牌 + 4-card flush | 1 | 4 張同花 |
    | 高牌 | 3 | 最高 2 張 |
    """

    name = "heuristic"

    def decide(self, hand: list[str], draws_left: int) -> list[int]:
        """依牌型決定換牌。"""
        cat = _hand_category(hand)
        ranks = [c[0] for c in hand]
        rank_counts = Counter(ranks)
        suits = [c[1] for c in hand]

        # Pat hands
        if cat in ("straight_flush", "quads", "full_house", "flush", "straight"):
            return []

        if cat == "trips":
            # 留 trips、換非 trips 兩張
            trip_rank = max(rank_counts, key=lambda r: rank_counts[r])
            return [i for i, r in enumerate(ranks) if r != trip_rank]

        if cat == "two_pair":
            # 留兩對、換 kicker（1 張）
            kicker_ranks = {r for r, c in rank_counts.items() if c == 1}
            return [i for i, r in enumerate(ranks) if r in kicker_ranks]

        if cat == "pair":
            # 留 pair、換其餘 3 張
            pair_rank = [r for r, c in rank_counts.items() if c == 2][0]
            return [i for i, r in enumerate(ranks) if r != pair_rank]

        # High card：先檢查 4-flush draw
        suit_counts = Counter(suits)
        if max(suit_counts.values()) == 4:
            # 4 張同花 → 換不同花的那張
            bad_suits = {s for s, c in suit_counts.items() if c == 1}
            return [i for i, s in enumerate(suits) if s in bad_suits]

        # 否則保留最高 1-2 張高牌（≥J 都留，最多保 2 張）
        rank_vals = [_rank_value_high(r) for r in ranks]
        sorted_idx = sorted(range(5), key=lambda i: rank_vals[i], reverse=True)
        keep: set[int] = {sorted_idx[0]}  # 至少留最高
        if rank_vals[sorted_idx[1]] >= 11:  # J+
            keep.add(sorted_idx[1])
        return [i for i in range(5) if i not in keep]


POLICIES: dict[str, type] = {
    "basic": Draw5hBasicPolicy,
    "pair-or-better": Draw5hPairOrBetterPolicy,
    "heuristic": Draw5hHeuristicPolicy,
}


def get_policy(name: str) -> Draw5hPolicy:
    """依名取 policy 實例。"""
    if name not in POLICIES:
        raise ValueError(f"未知 5-card draw policy '{name}'，可選：{list(POLICIES)}")
    return POLICIES[name]()


# ----- Input -----


@dataclass
class Draw5hInput:
    """5-card Draw High 輸入。"""

    players: dict[str, list[str]]
    unknown_per_player: dict[str, int]
    draws_left: int
    policy_name: str = "heuristic"
    trials: int = 10_000
    seed: int | None = None
    # Range 支援：range 玩家為 sampler；具體 / unknown 為 None
    range_samplers: dict[str, FiveCardDrawSampler | None] | None = None
    range_input_strs: dict[str, str] | None = None
    # Per-player policy override（給策略比較工具用）
    per_player_policies: dict[str, "Draw5hPolicy"] | None = None


def parse_draw5h_input(
    p_hands: dict[str, str],
    draws_left: int,
    max_draws: int = 1,
    policy_name: str = "heuristic",
    trials: int = 10_000,
    seed: int | None = None,
) -> Draw5hInput:
    """解析 5-card Draw High CLI input。

    Args:
        p_hands: {player_id: hand_str}，每位 5 張（含未知 'xx'）。
        draws_left: 剩下幾次抽牌（0..max_draws）。
        max_draws: 最大抽牌次數（傳統 1，多抽變體可更高）。
    """
    if len(p_hands) < 2:
        raise MissingPlayerError(
            "至少需要 2 位玩家", "Need at least 2 players"
        )
    if not (0 <= draws_left <= max_draws):
        raise ValueError(f"draws-left 必須 0..{max_draws}")

    players: dict[str, list[str]] = {}
    unknown_per_player: dict[str, int] = {}
    range_samplers: dict[str, FiveCardDrawSampler | None] = {}
    range_input_strs: dict[str, str] = {}
    all_known: list[str] = []

    for pid, hs in p_hands.items():
        # 1. 先試 5-card draw range
        if looks_like_5card_draw_range(hs):
            try:
                sampler = parse_5card_draw_range(hs)
            except ValueError as e:
                raise WrongCardCountError(
                    f"{pid} range「{hs}」解析失敗：{e}",
                    f"{pid} range parse error",
                    context=pid,
                ) from e
            players[pid] = []
            unknown_per_player[pid] = 0
            range_samplers[pid] = sampler
            range_input_strs[pid] = sampler.name
            continue

        # 2. 具體手牌（含未知）
        try:
            known, unk = parse_hand_with_unknowns(hs)
        except InvalidCardError as e:
            raise WrongCardCountError(
                f"{pid} 手牌「{hs}」格式錯：{e.message_zh}",
                f"{pid} hand format error",
                context=pid,
            ) from e
        if len(known) + unk != 5:
            raise WrongCardCountError(
                f"{pid} 手牌（5-card draw 必為 5 張，含未知）：實際 {len(known) + unk} 張",
                f"{pid} hand must be 5 cards",
                expected=5,
                got=len(known) + unk,
                context=pid,
            )
        players[pid] = known
        unknown_per_player[pid] = unk
        range_samplers[pid] = None
        range_input_strs[pid] = ""
        all_known.extend(known)

    validate_no_duplicates(all_known, context="所有玩家已知手牌合計")
    return Draw5hInput(
        players=players,
        unknown_per_player=unknown_per_player,
        draws_left=draws_left,
        policy_name=policy_name,
        trials=trials,
        seed=seed,
        range_samplers=range_samplers,
        range_input_strs=range_input_strs,
    )


# ----- Evaluator + Simulation -----


def _evaluate_5h(hand: list[str]):
    """評估 5-card high hand。"""
    return StandardHighHand.from_game("".join(hand), "")


def _simulate_one_hand_5h(
    players: dict[str, list[str]],
    deck: list[str],
    draws_left: int,
    policy: Draw5hPolicy,
    rng: random.Random,
    per_player_policies: dict[str, Draw5hPolicy] | None = None,
) -> list[str]:
    """跑一局 5-card draw 模擬，回傳贏家 list。"""
    current_hands = {pid: list(cards) for pid, cards in players.items()}
    deck_copy = list(deck)

    for _ in range(draws_left):
        for pid in current_hands:
            p_policy = (
                per_player_policies[pid]
                if per_player_policies and pid in per_player_policies
                else policy
            )
            discard_idx = p_policy.decide(current_hands[pid], draws_left)
            if not discard_idx:
                continue
            new_hand = [
                c for i, c in enumerate(current_hands[pid]) if i not in discard_idx
            ]
            n_draw = len(discard_idx)
            if n_draw > len(deck_copy):
                continue
            drawn = rng.sample(deck_copy, n_draw)
            for d in drawn:
                deck_copy.remove(d)
            new_hand.extend(drawn)
            current_hands[pid] = new_hand

    evaluated = {pid: _evaluate_5h(cards) for pid, cards in current_hands.items()}
    best = max(evaluated.values())
    winners = [pid for pid, h in evaluated.items() if h == best]
    return winners


def calc_draw5h_equity(inp: Draw5hInput, game_name: str = "draw5h") -> dict[str, Any]:
    """5-card Draw High equity 計算（支援未知牌 + range）。"""
    start = time.perf_counter()

    # 已知（具體）牌：用來決定 deck（range 玩家不算在內）
    used_cards: set[str] = set()
    for cards in inp.players.values():
        used_cards.update(cards)
    deck_full = [c for c in ALL_CARDS if c not in used_cards]

    policy = get_policy(inp.policy_name)
    pids = list(inp.players.keys())
    total_unknown = sum(inp.unknown_per_player.values())
    range_samplers = inp.range_samplers or {pid: None for pid in pids}
    has_range = any(range_samplers.get(pid) is not None for pid in pids)

    rng = random.Random(inp.seed) if inp.seed is not None else random.Random()
    wins = {pid: 0 for pid in pids}
    ties = {pid: 0 for pid in pids}
    trials = inp.trials
    completed = 0
    attempts = 0
    max_attempts = trials * 10  # range 衝突 → 加大上限

    while completed < trials and attempts < max_attempts:
        attempts += 1

        # Step 1: 對 range 玩家先抽 5 張
        current_players: dict[str, list[str]] = {}
        used_this_trial: set[str] = set(used_cards)
        ok = True
        for pid in pids:
            sampler = range_samplers.get(pid)
            if sampler is None:
                current_players[pid] = list(inp.players[pid])
                continue
            available = [c for c in ALL_CARDS if c not in used_this_trial]
            sampled = sampler.sample(available, rng)
            if sampled is None:
                ok = False
                break
            current_players[pid] = list(sampled)
            used_this_trial.update(sampled)
        if not ok:
            continue

        # Step 2: 對 unknown 玩家補牌
        deck_after_range = [c for c in deck_full if c not in used_this_trial]
        if total_unknown > 0:
            if total_unknown > len(deck_after_range):
                continue
            initial_fill = rng.sample(deck_after_range, total_unknown)
            idx = 0
            for pid in pids:
                unk = inp.unknown_per_player[pid]
                if unk > 0:
                    fill = initial_fill[idx : idx + unk]
                    idx += unk
                    current_players[pid] = current_players[pid] + fill
                    used_this_trial.update(fill)
            current_deck = [c for c in deck_full if c not in used_this_trial]
        else:
            current_deck = deck_after_range

        winners = _simulate_one_hand_5h(
            current_players, current_deck, inp.draws_left, policy, rng,
            per_player_policies=inp.per_player_policies,
        )
        if len(winners) == 1:
            wins[winners[0]] += 1
        else:
            for w in winners:
                ties[w] += 1
        completed += 1

    trials = completed
    if trials == 0:
        raise EquityCalcError("無法完成模擬", "Could not complete simulation")

    elapsed = time.perf_counter() - start
    results = []
    for pid in pids:
        win = wins[pid] / trials
        tie = ties[pid] / trials
        lose = max(0.0, 1.0 - win - tie)
        unk = inp.unknown_per_player[pid]
        sampler = range_samplers.get(pid)
        if sampler is not None:
            hand_str = sampler.name
            range_str = sampler.name
        else:
            hand_str = "".join(inp.players[pid]) + "??" * unk
            range_str = ""
        results.append({
            "player": pid,
            "hand": hand_str,
            "unknown_cards": unk,
            "range": range_str,
            "win": round(win, 6),
            "tie": round(tie, 6),
            "lose": round(lose, 6),
        })

    warnings: list[str] = []
    if inp.draws_left > 0:
        warnings.append(
            f"Auto-draw policy '{inp.policy_name}' applied for both players. "
            f"Equity is sensitive to draw strategy choice."
        )
    if has_range:
        warnings.append(
            "Range sampler used: equity averaged over sampled hands."
        )

    return {
        "game": game_name,
        "trials": trials,
        "exact": False,
        "elapsed_seconds": round(elapsed, 4),
        "seed": inp.seed,
        "draws_left": inp.draws_left,
        "policy": inp.policy_name,
        "results": results,
        "warnings": warnings,
    }
