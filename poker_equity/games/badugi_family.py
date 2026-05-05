"""Badugi 家族 equity 計算（Badugi + Badacey + Badeucey）。

三款 draw 遊戲，三次換牌：

| 遊戲 | 手牌數 | 結構 | High side | Low side |
|---|---|---|---|---|
| **Badugi** | 4 | 純 low（Badugi）| - | Badugi |
| **Badacey** | 5 | Split | A-5 lowball | Badugi |
| **Badeucey** | 5 | Split | 2-7 lowball | Badugi |

Badugi 規則：
- 4 張全不同點 + 全不同花 = 4-card Badugi（最佳）
- 自動排除 pair 與 same-suit（PokerKit BadugiHand 處理）
- A 為 low（A-2-3-4 rainbow = nuts）

PokerKit hand value 同方向：max() 找 winner。
"""

from __future__ import annotations

import logging
import random
import time
from dataclasses import dataclass
from typing import Any, Callable, Protocol

from pokerkit import (
    BadugiHand,
    RegularLowHand,
    StandardLowHand,
)

from poker_equity.core.badugi_range import (
    BadugiFamilySampler,
    looks_like_badugi_range,
    parse_badugi_range,
)
from poker_equity.core.card import (
    ALL_CARDS,
    parse_hand_with_unknowns,
    validate_no_duplicates,
)
from poker_equity.exceptions import (
    EquityCalcError,
    InvalidCardError,
    MissingPlayerError,
    WrongCardCountError,
)

logger = logging.getLogger(__name__)


# ----- DrawPolicy（Badugi 系列用）-----


class BadugiDrawPolicy(Protocol):
    """Badugi 系列抽牌策略。"""

    name: str

    def decide(self, hand: list[str], game: str, draws_left: int) -> list[int]:
        """回傳要丟掉的 card indices。空 list = stand pat。

        game: 'badugi' / 'badacey' / 'badeucey'（影響策略）
        """
        ...


def _is_pat_badugi(cards: list[str], threshold: int = 9) -> bool:
    """檢查是否為 pat Badugi（4 張 rainbow ≤threshold）。

    僅用前 4 張判斷（適用 Badugi 純牌；Badacey/Badeucey 可能 5 張，先取 4 張 best subset）。
    """
    if len(cards) < 4:
        return False
    # 用 PokerKit 的 BadugiHand 判斷
    try:
        h = BadugiHand.from_game("".join(cards[:4]), "")
        # repr 含 4 張表示是 4-card badugi
        return len(str(h).split("(")[-1].split(")")[0]) >= 8  # 8 chars = 4 cards
    except Exception:
        return False


def _rank_value_low(card: str) -> int:
    """Badugi/A-5 中 rank value（A=1 最低）。"""
    order = {"A": 1, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7,
             "8": 8, "9": 9, "T": 10, "J": 11, "Q": 12, "K": 13}
    return order[card[0]]


class BadugiBasicPolicy:
    """永遠 stand pat。"""

    name = "basic"

    def decide(self, hand: list[str], game: str, draws_left: int) -> list[int]:
        return []


class BadugiHeuristicPolicy:
    """Badugi 系列 heuristic：
    1. 先檢查是否為 pat 雙邊強牌 → pat
    2. 否則：排除同花/同點重複、棄高牌
    """

    name = "heuristic"

    def decide(self, hand: list[str], game: str, draws_left: int) -> list[int]:
        if not hand:
            return []

        # 1. Pat check（最高優先）
        if self._is_pat(hand, game):
            return []

        # 2. 否則跑 Badugi-like discard
        n = len(hand)
        discards: set[int] = set()
        seen_ranks: dict[str, int] = {}
        seen_suits: dict[str, int] = {}
        order = sorted(range(n), key=lambda i: _rank_value_low(hand[i]))

        for i in order:
            r = hand[i][0]
            s = hand[i][1]
            if i in discards:
                continue
            if r in seen_ranks:
                discards.add(i)
                continue
            if s in seen_suits:
                discards.add(i)
                continue
            seen_ranks[r] = i
            seen_suits[s] = i

        threshold = 9
        for i in range(n):
            if i in discards:
                continue
            if _rank_value_low(hand[i]) > threshold:
                discards.add(i)

        max_discard = n - 1
        if len(discards) > max_discard:
            sorted_discard = sorted(
                discards, key=lambda i: -_rank_value_low(hand[i])
            )
            discards = set(sorted_discard[:max_discard])

        return sorted(discards)

    def _is_pat(self, hand: list[str], game: str) -> bool:
        """檢查是否為 pat 強牌：至少有 4-card Badugi + (split games) hi side qualified。"""
        n = len(hand)
        if n < 4:
            return False

        # 必有 4-card Badugi
        badugi = _try_badugi(hand)
        if badugi is None:
            return False
        badugi_str = repr(badugi)
        # PokerKit 的 BadugiHand __repr__ 是 'XsYhZdWc'（4 cards = 8 chars）
        # 從 repr 提取 cards 部分（可能有多種格式）
        # 簡化：count 出現的 rank chars
        rank_count = sum(1 for c in badugi_str if c in "23456789TJQKA")
        if rank_count != 4:
            return False  # 不是 4-card Badugi

        # 檢查 4 張 Badugi 是否 ≤ 9 (rough Badugi)
        # 提取 Badugi 用的 4 張 cards
        bcards = [badugi_str[i : i + 2] for i in range(0, len(badugi_str), 2)
                  if i + 1 < len(badugi_str) and badugi_str[i] in "23456789TJQKA"]
        if any(_rank_value_low(c) > 9 for c in bcards):
            return False  # rough Badugi (T-K) → 抽

        # Split games：再檢查 hi side
        if game == "badacey":
            # A-5 lowball：5 張 unpaired ≤ 9 即 pat
            if n != 5:
                return False
            ranks = [c[0] for c in hand]
            if len(set(ranks)) != 5:
                return False
            return max(_rank_value_low(c) for c in hand) <= 9
        elif game == "badeucey":
            # 2-7 lowball：5 張 unpaired ≤ 9、無順無同花、A 是 high
            if n != 5:
                return False
            from poker_equity.games.draw_27 import _is_made_low
            return _is_made_low(hand, 9)
        else:
            # 純 Badugi：4 張 rainbow ≤ 9
            return n == 4


POLICIES: dict[str, type] = {
    "basic": BadugiBasicPolicy,
    "heuristic": BadugiHeuristicPolicy,
}


def get_policy(name: str) -> BadugiDrawPolicy:
    if name not in POLICIES:
        raise ValueError(f"未知 policy '{name}'，可選：{list(POLICIES)}")
    return POLICIES[name]()


# ----- Input -----


@dataclass
class BadugiInput:
    """Badugi 系列輸入。

    每位玩家三選一：
    1. specific cards
    2. unknown（含 ?? / xx）
    3. range（pat-N / random / nuts 等）
    """

    game: str  # 'badugi' / 'badacey' / 'badeucey'
    players: dict[str, list[str]]
    unknown_per_player: dict[str, int]
    samplers: dict[str, BadugiFamilySampler | None]
    draws_left: int
    policy_name: str = "heuristic"
    trials: int = 10_000
    seed: int | None = None
    range_input_strs: dict[str, str] | None = None
    # Per-player policy override（給策略比較工具用）
    per_player_policies: dict[str, "BadugiPolicy"] | None = None


def parse_badugi_input(
    p_hands: dict[str, str],
    game: str,
    draws_left: int,
    policy_name: str = "heuristic",
    trials: int = 10_000,
    seed: int | None = None,
) -> BadugiInput:
    """解析 Badugi 系列 CLI input。

    game = 'badugi' (4 張) / 'badacey' (5 張) / 'badeucey' (5 張)
    """
    expected_cards = 4 if game == "badugi" else 5
    max_draws = 3
    if not (0 <= draws_left <= max_draws):
        raise ValueError(f"draws-left 必須 0..{max_draws}")
    if len(p_hands) < 2:
        raise MissingPlayerError(
            f"至少需要 2 位玩家", "Need at least 2 players"
        )

    players: dict[str, list[str]] = {}
    unknown_per_player: dict[str, int] = {}
    samplers: dict[str, BadugiFamilySampler | None] = {}
    range_input_strs: dict[str, str] = {}
    all_known: list[str] = []

    for pid, hs in p_hands.items():
        # 1. 先判 range（pat-N / random / nuts）
        if looks_like_badugi_range(hs):
            try:
                sampler = parse_badugi_range(hs, game)
            except (ValueError, InvalidCardError) as e:
                raise WrongCardCountError(
                    f"{pid} range「{hs}」解析失敗：{e}",
                    f"{pid} range parse failed",
                    context=pid,
                ) from e
            players[pid] = []
            unknown_per_player[pid] = 0
            samplers[pid] = sampler
            range_input_strs[pid] = hs
            continue

        # 2. specific 或 unknown
        try:
            known, unk = parse_hand_with_unknowns(hs)
        except InvalidCardError as e:
            raise WrongCardCountError(
                f"{pid} 手牌「{hs}」格式錯：{e.message_zh}",
                f"{pid} hand format error",
                context=pid,
            ) from e
        if len(known) + unk != expected_cards:
            raise WrongCardCountError(
                f"{pid} 手牌（{game} 必為 {expected_cards} 張，含未知）：實際 {len(known) + unk} 張",
                f"{pid} hand must be {expected_cards} cards",
                expected=expected_cards,
                got=len(known) + unk,
                context=pid,
            )
        players[pid] = known
        unknown_per_player[pid] = unk
        samplers[pid] = None
        all_known.extend(known)

    validate_no_duplicates(all_known, context="所有玩家已知手牌合計")
    return BadugiInput(
        game=game,
        players=players,
        unknown_per_player=unknown_per_player,
        samplers=samplers,
        draws_left=draws_left,
        policy_name=policy_name,
        trials=trials,
        seed=seed,
        range_input_strs=range_input_strs,
    )


# ----- Evaluator -----


def _eval_badugi(cards: list[str]):
    """評估 Badugi。"""
    return BadugiHand.from_game("".join(cards), "")


def _eval_a5_low(cards: list[str]):
    """評估 A-5 lowball（Badacey high side）。"""
    return RegularLowHand.from_game("".join(cards), "")


def _eval_27_low(cards: list[str]):
    """評估 2-7 lowball（Badeucey high side）。"""
    return StandardLowHand.from_game("".join(cards), "")


# ----- Simulation -----


def _simulate_one_hand(
    players: dict[str, list[str]],
    deck: list[str],
    draws_left: int,
    policy: BadugiDrawPolicy,
    game: str,
    rng: random.Random,
    per_player_policies: dict[str, BadugiDrawPolicy] | None = None,
) -> dict[str, list[str]]:
    """跑一手抽牌模擬，回傳每個 player 的最終手牌。"""
    current_hands = {pid: list(cards) for pid, cards in players.items()}
    deck_copy = list(deck)

    for _ in range(draws_left):
        for pid in current_hands:
            p_policy = (
                per_player_policies[pid]
                if per_player_policies and pid in per_player_policies
                else policy
            )
            discard_idx = p_policy.decide(current_hands[pid], game, draws_left)
            if not discard_idx:
                continue
            new_hand = [c for i, c in enumerate(current_hands[pid]) if i not in discard_idx]
            n_draw = len(discard_idx)
            if n_draw > len(deck_copy):
                continue
            drawn = rng.sample(deck_copy, n_draw)
            for d in drawn:
                deck_copy.remove(d)
            new_hand.extend(drawn)
            current_hands[pid] = new_hand
    return current_hands


def _process_winners_badugi(
    full_hands: dict[str, list[str]], wins: dict, ties: dict, pids: list[str]
):
    """純 Badugi（4 張）：max() 找贏家。"""
    evaluated = {pid: _eval_badugi(cards) for pid, cards in full_hands.items()}
    best = max(evaluated.values())
    winners = [pid for pid, h in evaluated.items() if h == best]
    if len(winners) == 1:
        wins[winners[0]] += 1
    else:
        for w in winners:
            ties[w] += 1


def _try_badugi(cards: list[str]):
    """嘗試做 4-card Badugi（5 張選 4 張 best subset），無法時回 None。

    Badugi 必為 4 張；5 張要從中選最強 4 張子集。
    """
    if len(cards) < 4:
        return None
    from itertools import combinations
    best = None
    for sub in combinations(cards, 4):
        try:
            h = _eval_badugi(list(sub))
            if best is None or h > best:
                best = h
        except Exception:
            continue
    return best


def _process_split(
    full_hands: dict[str, list[str]],
    high_eval: Callable,
    counters: dict,
    pids: list[str],
):
    """Badacey / Badeucey split pot 邏輯。

    - high_eval：A-5 (Badacey) 或 2-7 (Badeucey) 的 5-card eval
    - low side：Badugi（從 5 張選最強 4-card badugi）
    """
    # High side (5 cards)
    hi_hands = {pid: high_eval(cards) for pid, cards in full_hands.items()}
    hi_best = max(hi_hands.values())
    hi_winners = [pid for pid, h in hi_hands.items() if h == hi_best]
    hi_share_each = 0.5 / len(hi_winners)

    # Low side (Badugi, 4-card from 5)
    lo_hands = {pid: _try_badugi(cards) for pid, cards in full_hands.items()}
    qualified = {pid: h for pid, h in lo_hands.items() if h is not None}

    if not qualified:
        # 不可能（任何 5 張至少能找到 1-card badugi）→ 用 hi 全收
        lo_winners = []
        lo_share_each = 0.0
        hi_share_each = 1.0 / len(hi_winners)
    else:
        lo_best = max(qualified.values())
        lo_winners = [pid for pid, h in qualified.items() if h == lo_best]
        lo_share_each = 0.5 / len(lo_winners) if lo_winners else 0.0

    for pid in pids:
        won_hi = pid in hi_winners
        won_lo = pid in lo_winners
        hi_split = len(hi_winners)
        lo_split = len(lo_winners) if lo_winners else 0
        share = (hi_share_each if won_hi else 0.0) + (lo_share_each if won_lo else 0.0)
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


def _calc_badugi_family(inp: BadugiInput) -> dict[str, Any]:
    """共用 Badugi 系列計算。"""
    start = time.perf_counter()

    expected_cards = 4 if inp.game == "badugi" else 5
    used_cards: set[str] = set()
    for cards in inp.players.values():
        used_cards.update(cards)
    deck = [c for c in ALL_CARDS if c not in used_cards]

    policy = get_policy(inp.policy_name)
    pids = list(inp.players.keys())
    total_unknown = sum(inp.unknown_per_player.values())

    rng = random.Random(inp.seed) if inp.seed is not None else random.Random()
    is_split = inp.game in ("badacey", "badeucey")

    if is_split:
        counters = {
            pid: {
                "scoop": 0, "shared_both": 0,
                "hi_only": 0, "lo_only": 0,
                "quartered_hi": 0, "quartered_lo": 0,
                "zero": 0, "equity_sum": 0.0,
            } for pid in pids
        }
        high_eval = _eval_a5_low if inp.game == "badacey" else _eval_27_low
    else:
        wins = {pid: 0 for pid in pids}
        ties = {pid: 0 for pid in pids}

    trials = inp.trials
    completed = 0
    attempts = 0
    max_attempts = trials * 10

    has_range = any(inp.samplers.get(pid) for pid in pids)

    while completed < trials and attempts < max_attempts:
        attempts += 1
        used_init = set(used_cards)
        current_players: dict[str, list[str]] = {pid: list(inp.players[pid]) for pid in pids}

        # 1. range player 用 sampler 抽起手牌（順序隨機）
        skip = False
        range_pids = [pid for pid in pids if inp.samplers.get(pid)]
        rng.shuffle(range_pids)
        for pid in range_pids:
            sampler = inp.samplers[pid]
            available_for_sampler = [c for c in ALL_CARDS if c not in used_init]
            sampled = sampler.sample(available_for_sampler, rng)
            if sampled is None:
                skip = True
                break
            current_players[pid] = list(sampled)
            used_init.update(sampled)
        if skip:
            continue

        # 2. unknown player 補
        if total_unknown > 0:
            available = [c for c in ALL_CARDS if c not in used_init]
            if total_unknown > len(available):
                continue
            initial_fill = rng.sample(available, total_unknown)
            idx = 0
            for pid in pids:
                unk = inp.unknown_per_player[pid]
                if unk > 0:
                    fill = initial_fill[idx : idx + unk]
                    idx += unk
                    current_players[pid] = current_players[pid] + fill
                    used_init.update(fill)

        current_deck = [c for c in ALL_CARDS if c not in used_init]

        # 3. 跑 draw（range player 由 policy 操作；無對手 sampler 影響）
        full_hands = _simulate_one_hand(
            current_players, current_deck, inp.draws_left, policy, inp.game, rng,
            per_player_policies=inp.per_player_policies,
        )

        # 3. 評估
        if is_split:
            _process_split(full_hands, high_eval, counters, pids)
        else:
            _process_winners_badugi(full_hands, wins, ties, pids)
        completed += 1

    trials = completed
    if trials == 0:
        raise EquityCalcError("無法完成模擬", "Could not complete simulation")

    elapsed = time.perf_counter() - start
    results = []
    for pid in pids:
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
        base = {
            "player": pid,
            "hand": hand_str,
            "unknown_cards": unk,
            "range": range_used,
        }
        if is_split:
            c = counters[pid]
            base.update({
                "scoop": round(c["scoop"] / trials, 6),
                "shared_both": round(c["shared_both"] / trials, 6),
                "hi_only": round(c["hi_only"] / trials, 6),
                "lo_only": round(c["lo_only"] / trials, 6),
                "quartered_hi": round(c["quartered_hi"] / trials, 6),
                "quartered_lo": round(c["quartered_lo"] / trials, 6),
                "zero": round(c["zero"] / trials, 6),
                "equity": round(c["equity_sum"] / trials, 6),
            })
        else:
            win = wins[pid] / trials
            tie = ties[pid] / trials
            lose = max(0.0, 1.0 - win - tie)
            base.update({
                "win": round(win, 6),
                "tie": round(tie, 6),
                "lose": round(lose, 6),
            })
        results.append(base)

    return {
        "game": inp.game,
        "trials": trials,
        "exact": False,
        "elapsed_seconds": round(elapsed, 4),
        "seed": inp.seed,
        "draws_left": inp.draws_left,
        "policy": inp.policy_name,
        "results": results,
        "warnings": [
            f"Auto-draw policy '{inp.policy_name}' applied for both players. "
            f"Equity is sensitive to draw strategy choice."
        ] if inp.draws_left > 0 else [],
    }


# ----- 對外 API（CLI 用）-----


def calc_badugi_equity(inp: BadugiInput) -> dict[str, Any]:
    """Badugi（4 張、純 low）。"""
    return _calc_badugi_family(inp)


def calc_badacey_equity(inp: BadugiInput) -> dict[str, Any]:
    """Badacey（5 張、A-5 + Badugi split）。"""
    return _calc_badugi_family(inp)


def calc_badeucey_equity(inp: BadugiInput) -> dict[str, Any]:
    """Badeucey（5 張、2-7 + Badugi split）。"""
    return _calc_badugi_family(inp)
