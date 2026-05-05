"""A-5 Lowball Draw 系列（A-5 Triple Draw + A-5 Single Draw / California Lowball）。

A-5 Lowball 規則：
- 5 張手牌（無 community）
- A 為 low（最小）
- 順子與同花**無害**（不算 high）
- Pair 仍是壞（弱）
- 最佳：A-2-3-4-5（wheel）

兩種變體：
- A-5 Triple Draw（Limit）：3 次抽牌
- A-5 Single Draw（NL/Limit）：1 次抽牌（罕見）

與 2-7 Lowball 主要差異：
| 面向 | A-5 | 2-7 |
|---|---|---|
| A 是 | low (1) | high (14) |
| 順子 | 無害 | 算 high（破 low）|
| 同花 | 無害 | 算 high（破 low）|
| 最佳 | A-2-3-4-5 (wheel) | 2-3-4-5-7 (Number One) |
| 命名 | California Lowball | Kansas City Lowball |

PokerKit 用 RegularLowHand 評估（max() 找贏家）。
"""

from __future__ import annotations

import logging
import random
import time
from dataclasses import dataclass
from typing import Any, Protocol

from pokerkit import RegularLowHand

from poker_equity.core.card import (
    ALL_CARDS,
    parse_hand_with_unknowns,
    validate_no_duplicates,
)
from poker_equity.core.draw_a5_range import (
    A5DrawSampler,
    looks_like_a5_range,
    parse_a5_range,
)
from poker_equity.exceptions import (
    EquityCalcError,
    InvalidCardError,
    MissingPlayerError,
    WrongCardCountError,
)

logger = logging.getLogger(__name__)


# ----- Helpers -----


def _rank_value_a5(rank: str) -> int:
    """A-5 lowball rank value：A=1（最低）、2=2、9=9、T=10、J=11、Q=12、K=13。"""
    order = {
        "A": 1, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7,
        "8": 8, "9": 9, "T": 10, "J": 11, "Q": 12, "K": 13,
    }
    return order[rank]


def _is_made_low_a5(hand: list[str], threshold: int = 8) -> bool:
    """A-5 lowball pat 判定：5 張 unpaired、最高 ≤ threshold。

    順子/同花無害（不檢查）。
    """
    if len(hand) != 5:
        return False
    ranks = [c[0] for c in hand]
    if len(set(ranks)) != 5:  # pair
        return False
    rank_vals = [_rank_value_a5(r) for r in ranks]
    return max(rank_vals) <= threshold


# ----- DrawPolicy -----


class A5DrawPolicy(Protocol):
    name: str

    def decide(self, hand: list[str], draws_left: int) -> list[int]:
        ...


class A5BasicPolicy:
    """永遠 stand pat。"""

    name = "basic"

    def decide(self, hand: list[str], draws_left: int) -> list[int]:
        return []


class A5PatOrDraw1Policy:
    """成 8-low 以下 pat；否則丟最高 1 張。"""

    name = "pat-or-draw1"

    def decide(self, hand: list[str], draws_left: int) -> list[int]:
        if _is_made_low_a5(hand, threshold=8):
            return []
        rank_vals = [_rank_value_a5(c[0]) for c in hand]
        max_idx = rank_vals.index(max(rank_vals))
        return [max_idx]


class A5HeuristicPolicy:
    """A-5 heuristic（推薦預設）：
    - Pat 8-low 以下：pat
    - 否則：保留 ≤7 的低牌、棄 pair / ≥8
    - A 是 low，**永遠保留 A**
    """

    name = "heuristic"

    def decide(self, hand: list[str], draws_left: int) -> list[int]:
        if _is_made_low_a5(hand, threshold=8):
            return []  # pat 8-low 以下

        ranks = [c[0] for c in hand]
        rank_vals = [_rank_value_a5(r) for r in ranks]
        discards: list[int] = []

        # 處理 pair（保留先見的低 rank）
        seen_ranks: dict[str, int] = {}
        for i, r in enumerate(ranks):
            if r in seen_ranks:
                discards.append(i)
            else:
                seen_ranks[r] = i

        # 棄 ≥ 8 的高牌（A=1 不算高）
        for i, v in enumerate(rank_vals):
            if v >= 8 and i not in discards:
                discards.append(i)

        if draws_left == 1:
            return discards[:5]
        return discards[:3]


POLICIES: dict[str, type] = {
    "basic": A5BasicPolicy,
    "pat-or-draw1": A5PatOrDraw1Policy,
    "heuristic": A5HeuristicPolicy,
}


def get_policy(name: str) -> A5DrawPolicy:
    if name not in POLICIES:
        raise ValueError(f"未知 A-5 policy '{name}'，可選：{list(POLICIES)}")
    return POLICIES[name]()


# ----- Input -----


@dataclass
class A5DrawInput:
    """A-5 Draw 輸入。"""

    players: dict[str, list[str]]
    unknown_per_player: dict[str, int]
    draws_left: int
    policy_name: str = "heuristic"
    trials: int = 10_000
    seed: int | None = None
    # Range 支援：若該玩家為 range，存對應 sampler；具體手牌則 None
    range_samplers: dict[str, A5DrawSampler | None] | None = None
    range_input_strs: dict[str, str] | None = None
    # Per-player policy override（給策略比較工具用）
    per_player_policies: dict[str, "A5DrawPolicy"] | None = None


def parse_a5_draw_input(
    p_hands: dict[str, str],
    draws_left: int,
    max_draws: int,
    policy_name: str = "heuristic",
    trials: int = 10_000,
    seed: int | None = None,
) -> A5DrawInput:
    """解析 A-5 Draw CLI input。

    支援未知牌（同 27td）。
    """
    if len(p_hands) < 2:
        raise MissingPlayerError(
            f"至少需要 2 位玩家", "Need at least 2 players"
        )
    if not (0 <= draws_left <= max_draws):
        raise ValueError(f"draws-left 必須 0..{max_draws}")

    players: dict[str, list[str]] = {}
    unknown_per_player: dict[str, int] = {}
    range_samplers: dict[str, A5DrawSampler | None] = {}
    range_input_strs: dict[str, str] = {}
    all_known: list[str] = []

    for pid, hs in p_hands.items():
        # 先試 range
        if looks_like_a5_range(hs):
            try:
                sampler = parse_a5_range(hs)
            except ValueError as e:
                raise WrongCardCountError(
                    f"{pid} range「{hs}」解析失敗：{e}",
                    f"{pid} range parse error",
                    context=pid,
                ) from e
            players[pid] = []  # range 玩家無固定手牌
            unknown_per_player[pid] = 0
            range_samplers[pid] = sampler
            range_input_strs[pid] = sampler.name
            continue

        # 具體手牌（含未知）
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
                f"{pid} 手牌（A-5 必為 5 張，含未知）：實際 {len(known) + unk} 張",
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
    return A5DrawInput(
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


def _evaluate_a5_low(hand: list[str]):
    """評估 5-card A-5 lowball。"""
    return RegularLowHand.from_game("".join(hand), "")


def _simulate_one_hand_a5(
    players: dict[str, list[str]],
    deck: list[str],
    draws_left: int,
    policy: A5DrawPolicy,
    rng: random.Random,
    per_player_policies: dict[str, A5DrawPolicy] | None = None,
) -> list[str]:
    """跑一局 A-5 draw 模擬，回傳贏家 list。"""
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

    evaluated = {pid: _evaluate_a5_low(cards) for pid, cards in current_hands.items()}
    best = max(evaluated.values())
    winners = [pid for pid, h in evaluated.items() if h == best]
    return winners


def calc_a5_draw_equity(inp: A5DrawInput, game_name: str) -> dict[str, Any]:
    """共用：A-5 TD / SD equity 計算（支援未知牌 + range）。"""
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
    max_attempts = trials * 10  # range 衝突可能較多 → 加大上限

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

        winners = _simulate_one_hand_a5(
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
            hand_str = sampler.name  # range 顯示 sampler 名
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
