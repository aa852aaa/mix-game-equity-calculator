"""Drawmaha（5-card Hole + 5-card Community + 1 Draw + Board/Hand Split，3 變體）。

規則：
- 5 張底牌（hole）+ 5 張 community board
- 1 次抽牌：**flop 後 turn 前**（calculator 模擬：先補到 board=3 → draw → 補 turn+river）
- 池分兩半（**無 qualifier**，永遠 50/50 split）：
  - **Board side**：Omaha 5-card 規則（5 hole + 5 board，PokerKit 自動 C(5,2)×C(5,3) 取最佳）
  - **Hand side**：用 5 張底牌（**完全不用 board**），3 變體：
    - **`hi`**（Drawmaha Hi）：5-card draw hi（standard high hand）
    - **`27`**（Drawmaha 2-7）：2-7 lowball（順子/同花算 high）
    - **`badugi`**（Drawmaha Badugi）：Badugi（5 張選最佳 4-card Badugi 子集）

PokerKit 評估器：
- Board side: `OmahaHoldemHand`（接受 5 hole）
- Hand side hi: `StandardHighHand.from_game(hole, "")`
- Hand side 27: `StandardLowHand.from_game(hole, "")`（lowball，max() 仍是 winner）
- Hand side badugi: `_try_badugi(hole)`（從 5 張選最強 4-card Badugi，import from badugi_family）

⚠️ 重要實作細節：
- Board side 與 hand side 完全獨立（不同 evaluator、不同 cards 來源）
- 「scoop」 = 同人贏雙邊（board winner == hand winner）
- 因無 qualifier、池永遠 50/50 split，沒有 "no_qual_split" outcome
- result key 用 `board_*` / `hand_*` 命名（不用 hi/lo，避免 27/badugi 變體混淆）
"""

from __future__ import annotations

import logging
import random
import time
from dataclasses import dataclass
from typing import Any, Protocol

from pokerkit import OmahaHoldemHand, StandardHighHand, StandardLowHand

from poker_equity.core.card import (
    ALL_CARDS,
    parse_hand,
    parse_hand_with_unknowns,
    validate_no_duplicates,
)
from poker_equity.core.draw_range import (
    looks_like_draw_range,
    parse_draw_range,
)
from poker_equity.core.drawmaha_badugi_range import (
    looks_like_drawmaha_badugi_range,
    parse_drawmaha_badugi_range,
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
from poker_equity.games.badugi_family import _try_badugi
from poker_equity.games.draw_5h import _hand_category, _rank_value_high
from poker_equity.games.draw_a5 import _rank_value_a5

logger = logging.getLogger(__name__)


HAND_SIDE_VARIANTS = ("hi", "27", "badugi")


# ----- DrawPolicy -----


class DrawmahaPolicy(Protocol):
    """Drawmaha 抽牌策略介面（換的牌會影響 board side 與 hand side 兩面）。"""

    name: str

    def decide(
        self, hand: list[str], board: list[str], hand_side: str, draws_left: int
    ) -> list[int]:
        """回傳要丟的卡片 index list。

        Args:
            hand: 5 張 hole cards
            board: 當前 board（draw 時 board=3 張 flop）
            hand_side: "hi" / "27" / "badugi"，影響策略傾向
        """
        ...


class DrawmahaBasicPolicy:
    """永遠 stand pat。"""

    name = "basic"

    def decide(
        self, hand: list[str], board: list[str], hand_side: str, draws_left: int
    ) -> list[int]:
        """永遠不換。"""
        return []


# FixedDiscardPolicy 已 migrate 到 core/strategy_compare.py（duck-typed across all draw games）
# Backward-compat re-export:
from poker_equity.core.strategy_compare import FixedDiscardPolicy  # noqa: E402, F401


class DrawmahaHeuristicPolicy:
    """Drawmaha 教科書策略（推薦預設）：

    依 hand_side 決定主攻方向：
    - **`hi`**：照 5-card draw heuristic（pat ≥flush、trips 換 2、pair 換 3、4-flush 換 1）
    - **`27`**：照 2-7 lowball heuristic（pat ≤8 unpaired no-straight、否則丟最高 1-2 張）
    - **`badugi`**：照 Badugi heuristic（pat 4-card Badugi、否則丟重複/同花/最高）

    ⚠️ 簡化：第一版不參考 board 內容，只用 hand 與 hand_side 決定。
    """

    name = "heuristic"

    def decide(
        self, hand: list[str], board: list[str], hand_side: str, draws_left: int
    ) -> list[int]:
        """依 hand_side 路由到對應子策略。"""
        if hand_side == "hi":
            return self._decide_hi(hand)
        if hand_side == "27":
            return self._decide_27(hand)
        if hand_side == "badugi":
            return self._decide_badugi(hand)
        return []

    def _decide_hi(self, hand: list[str]) -> list[int]:
        """5-card draw hi 策略（同 draw_5h heuristic）。"""
        from collections import Counter
        cat = _hand_category(hand)
        ranks = [c[0] for c in hand]
        rank_counts = Counter(ranks)
        suits = [c[1] for c in hand]

        if cat in ("straight_flush", "quads", "full_house", "flush", "straight"):
            return []
        if cat == "trips":
            trip_rank = max(rank_counts, key=lambda r: rank_counts[r])
            return [i for i, r in enumerate(ranks) if r != trip_rank]
        if cat == "two_pair":
            kicker_ranks = {r for r, c in rank_counts.items() if c == 1}
            return [i for i, r in enumerate(ranks) if r in kicker_ranks]
        if cat == "pair":
            pair_rank = [r for r, c in rank_counts.items() if c == 2][0]
            return [i for i, r in enumerate(ranks) if r != pair_rank]

        # 高牌：4-flush 換 1
        suit_counts = Counter(suits)
        if max(suit_counts.values()) == 4:
            bad_suits = {s for s, c in suit_counts.items() if c == 1}
            return [i for i, s in enumerate(suits) if s in bad_suits]

        # 否則保留最高 1-2 張高牌
        rank_vals = [_rank_value_high(r) for r in ranks]
        sorted_idx = sorted(range(5), key=lambda i: rank_vals[i], reverse=True)
        keep = {sorted_idx[0]}
        if rank_vals[sorted_idx[1]] >= 11:
            keep.add(sorted_idx[1])
        return [i for i in range(5) if i not in keep]

    def _decide_27(self, hand: list[str]) -> list[int]:
        """2-7 lowball 策略（簡化）：unpaired ≤9 no-straight no-flush → pat；否則丟最高/重複。"""
        # 2-7 中 A 是 high (rank=14)
        from poker_equity.games.draw_27 import _is_made_low, _rank_value
        if _is_made_low(hand, threshold=9):
            return []
        # 否則丟重複 rank + ≥9 的高牌
        ranks = [c[0] for c in hand]
        discards: list[int] = []
        seen: set[str] = set()
        for i, r in enumerate(ranks):
            if r in seen:
                discards.append(i)
            else:
                seen.add(r)
        # 加上 ≥9 的高牌（A 在 2-7 算 14）
        for i, c in enumerate(hand):
            if i in discards:
                continue
            if _rank_value(c) >= 9:
                discards.append(i)
        return discards[:3]

    def _decide_badugi(self, hand: list[str]) -> list[int]:
        """Badugi 策略（簡化）：5 張中找最強 4-card Badugi → pat 該 4 張、丟剩 1 張。

        若無 4-card Badugi（rare），丟同花/同 rank 的多餘卡。
        """
        from itertools import combinations
        # 找最強 4-card Badugi 子集
        best_subset_idx = None
        best_hand_obj = None
        for sub_idx in combinations(range(5), 4):
            sub_cards = [hand[i] for i in sub_idx]
            # 4-card Badugi 必須 4 ranks 不同 + 4 suits 不同
            ranks = [c[0] for c in sub_cards]
            suits = [c[1] for c in sub_cards]
            if len(set(ranks)) != 4 or len(set(suits)) != 4:
                continue
            try:
                from pokerkit import BadugiHand
                h = BadugiHand.from_game("".join(sub_cards), "")
                if best_hand_obj is None or h > best_hand_obj:
                    best_hand_obj = h
                    best_subset_idx = sub_idx
            except Exception:
                continue
        if best_subset_idx is not None:
            # 丟不在 best 4-card Badugi 的那 1 張
            return [i for i in range(5) if i not in best_subset_idx]
        # 無 4-card Badugi → 丟同 rank/同 suit 多的
        from collections import Counter
        suits = [c[1] for c in hand]
        suit_counts = Counter(suits)
        ranks = [c[0] for c in hand]
        rank_counts = Counter(ranks)
        discards: list[int] = []
        # 丟重複 suit
        seen_suits: set[str] = set()
        for i, s in enumerate(suits):
            if s in seen_suits:
                discards.append(i)
            else:
                seen_suits.add(s)
        return discards[:3]


POLICIES: dict[str, type] = {
    "basic": DrawmahaBasicPolicy,
    "heuristic": DrawmahaHeuristicPolicy,
}


def get_policy(name: str) -> DrawmahaPolicy:
    """依名取 policy 實例。"""
    if name not in POLICIES:
        raise ValueError(f"未知 Drawmaha policy '{name}'，可選：{list(POLICIES)}")
    return POLICIES[name]()


# ----- Input -----


@dataclass
class DrawmahaInput:
    """Drawmaha 輸入。

    Attributes:
        hand_side: "hi" / "27" / "badugi" — hand side 評估器變體。
    """

    players: dict[str, list[str]]
    board: list[str]
    unknown_per_player: dict[str, int]
    draws_left: int
    hand_side: str = "hi"
    policy_name: str = "heuristic"
    trials: int = 10_000
    seed: int | None = None
    # Range 支援
    range_samplers: dict[str, FiveCardDrawSampler | None] | None = None
    range_input_strs: dict[str, str] | None = None
    # Per-player policy override（給策略比較工具用；None 表用 default policy_name）
    per_player_policies: dict[str, "DrawmahaPolicy"] | None = None


def _try_parse_drawmaha_range(
    hs: str, hand_side: str
) -> tuple[FiveCardDrawSampler | None, str]:
    """依 hand_side 路由 parse range。回 (sampler, range_label) 或 (None, "")。

    Priority：
    - hand_side="27"：先試 27 made-hand range（pat-N、Xcard-to-N），fallback 5-card omaha/draw syntax
    - hand_side="badugi"：先試 Badugi made-hand range（pat-N、nuts），fallback 5-card omaha/draw syntax
    - hand_side="hi"：用 5-card omaha/draw syntax + made-hand category
    """
    if hand_side == "27":
        # 優先 27 made-hand range
        if looks_like_draw_range(hs):
            try:
                s = parse_draw_range(hs)
                return s, s.name
            except ValueError:
                pass
        # Fallback: 5-card omaha/draw syntax
        if looks_like_5card_draw_range(hs):
            try:
                s = parse_5card_draw_range(hs)
                return s, s.name
            except ValueError:
                pass
    elif hand_side == "badugi":
        # 優先 Badugi made-hand range
        if looks_like_drawmaha_badugi_range(hs):
            try:
                s = parse_drawmaha_badugi_range(hs)
                return s, s.name
            except ValueError:
                pass
        # Fallback
        if looks_like_5card_draw_range(hs):
            try:
                s = parse_5card_draw_range(hs)
                return s, s.name
            except ValueError:
                pass
    else:  # hand_side == "hi"
        if looks_like_5card_draw_range(hs):
            try:
                s = parse_5card_draw_range(hs)
                return s, s.name
            except ValueError:
                pass
    return None, ""


def parse_drawmaha_input(
    p_hands: dict[str, str],
    board_str: str = "",
    draws_left: int = 1,
    max_draws: int = 1,
    hand_side: str = "hi",
    policy_name: str = "heuristic",
    trials: int = 10_000,
    seed: int | None = None,
) -> DrawmahaInput:
    """解析 Drawmaha CLI input。

    Args:
        hand_side: "hi" / "27" / "badugi"。
    """
    if len(p_hands) < 2:
        raise MissingPlayerError(
            "至少需要 2 位玩家", "Need at least 2 players"
        )
    if not (0 <= draws_left <= max_draws):
        raise ValueError(f"draws-left 必須 0..{max_draws}")
    if hand_side not in HAND_SIDE_VARIANTS:
        raise ValueError(
            f"hand_side 必須是 {HAND_SIDE_VARIANTS} 之一，got '{hand_side}'"
        )

    players: dict[str, list[str]] = {}
    unknown_per_player: dict[str, int] = {}
    range_samplers: dict[str, FiveCardDrawSampler | None] = {}
    range_input_strs: dict[str, str] = {}
    all_known: list[str] = []

    for pid, hs in p_hands.items():
        # 1. 先試 range（依 hand_side 路由：27 / badugi / hi 用不同 parser）
        sampler, range_label = _try_parse_drawmaha_range(hs, hand_side)
        if sampler is not None:
            players[pid] = []
            unknown_per_player[pid] = 0
            range_samplers[pid] = sampler
            range_input_strs[pid] = range_label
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
                f"{pid} 手牌（Drawmaha 必為 5 張，含未知）：實際 {len(known) + unk} 張",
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

    board = parse_hand(board_str)
    if len(board) not in (0, 3, 4, 5):
        raise ValueError(f"Board 張數錯：預期 0/3/4/5 張，實際 {len(board)} 張")
    all_known.extend(board)
    validate_no_duplicates(all_known, context="所有玩家已知手牌與 board 合計")

    return DrawmahaInput(
        players=players,
        board=board,
        unknown_per_player=unknown_per_player,
        draws_left=draws_left,
        hand_side=hand_side,
        policy_name=policy_name,
        trials=trials,
        seed=seed,
        range_samplers=range_samplers,
        range_input_strs=range_input_strs,
    )


# ----- Evaluators -----


def _evaluate_board_side(hole: list[str], board: list[str]):
    """Board side（PLO 5-card omaha hi）評估。"""
    return OmahaHoldemHand.from_game("".join(hole), "".join(board))


def _evaluate_hand_side(hole: list[str], variant: str):
    """Hand side 評估，依 variant 選 evaluator。

    Returns:
        - "hi": StandardHighHand
        - "27": StandardLowHand（max() 仍是 winner）
        - "badugi": BadugiHand（從 5 張取最佳 4-card 子集）
    """
    if variant == "hi":
        return StandardHighHand.from_game("".join(hole), "")
    if variant == "27":
        return StandardLowHand.from_game("".join(hole), "")
    if variant == "badugi":
        return _try_badugi(hole)
    raise ValueError(f"未知 hand_side variant: {variant}")


def _evaluate_drawmaha_split(
    players: dict[str, list[str]],
    board: list[str],
    hand_side: str,
) -> dict[str, dict[str, float]]:
    """評估 Drawmaha split pot（board side vs hand side，無 qualifier、永遠 50/50）。

    Returns:
        {pid: {"board_share", "hand_share", "equity_share"}}
    """
    pids = list(players.keys())

    # Board side
    board_hands = {pid: _evaluate_board_side(cards, board) for pid, cards in players.items()}
    best_board = max(board_hands.values())
    board_winners = [pid for pid, h in board_hands.items() if h == best_board]
    board_share_each = 1.0 / len(board_winners)

    # Hand side
    hand_hands = {pid: _evaluate_hand_side(cards, hand_side) for pid, cards in players.items()}
    best_hand = max(hand_hands.values())
    hand_winners = [pid for pid, h in hand_hands.items() if h == best_hand]
    hand_share_each = 1.0 / len(hand_winners)

    result: dict[str, dict[str, float]] = {}
    for pid in pids:
        in_board = pid in board_winners
        in_hand = pid in hand_winners
        board_part = 0.5 * board_share_each if in_board else 0.0
        hand_part = 0.5 * hand_share_each if in_hand else 0.0
        result[pid] = {
            "board_share": board_share_each if in_board else 0.0,
            "hand_share": hand_share_each if in_hand else 0.0,
            "equity_share": board_part + hand_part,
        }
    return result


def _classify_drawmaha_outcome(share: dict[str, float]) -> str:
    """分類 Drawmaha outcome：
    - scoop：同人贏 board + hand
    - shared_both：拿一邊（board 或 hand）+ 另一邊也分到
    - board_only / hand_only：只贏一邊（且該邊獨佔）
    - quartered_board / quartered_hand：只贏一邊（且該邊被多人分）
    - zero：兩邊都沒贏
    """
    b = share["board_share"]
    h = share["hand_share"]

    if b == 1.0 and h == 1.0:
        return "scoop"
    if b == 1.0 and h == 0.0:
        return "board_only"
    if b == 0.0 and h == 1.0:
        return "hand_only"
    if 0 < b < 1 and 0 < h < 1:
        return "shared_both"
    if 0 < b < 1 and h == 0:
        return "quartered_board"
    if b == 0 and 0 < h < 1:
        return "quartered_hand"
    if b > 0 and h == 0:
        return "board_only"
    if b == 0 and h > 0:
        return "hand_only"
    return "zero"


# ----- Simulation -----


def _simulate_one_hand_drawmaha(
    players: dict[str, list[str]],
    board: list[str],
    deck: list[str],
    draws_left: int,
    hand_side: str,
    policy: DrawmahaPolicy,
    rng: random.Random,
    per_player_policies: dict[str, DrawmahaPolicy] | None = None,
) -> dict[str, dict[str, float]] | None:
    """跑一局 Drawmaha 模擬。

    流程（依 Drawmaha 規則「draw 在 flop 後 turn 前」）：
    1. 若 board < 3 張：補到 flop（3 張）
    2. Draw round（玩家依 policy 換牌）— 此時看到的 board=3 張 flop
    3. 補 turn + river（補到 5 張）
    4. 評估 split

    若 deck 不夠回 None。
    """
    current_hands = {pid: list(cards) for pid, cards in players.items()}
    deck_copy = list(deck)
    current_board = list(board)

    # Step 1: 補到 flop（≥3 張）
    flop_need = max(0, 3 - len(current_board))
    if flop_need > 0:
        if flop_need > len(deck_copy):
            return None
        flop_cards = rng.sample(deck_copy, flop_need)
        for c in flop_cards:
            deck_copy.remove(c)
        current_board.extend(flop_cards)

    # Step 2: Draw round（在 flop 後 turn 前）
    for _ in range(draws_left):
        for pid in current_hands:
            # 若有 per-player override，用該 policy；否則用 default
            p_policy = (
                per_player_policies[pid]
                if per_player_policies and pid in per_player_policies
                else policy
            )
            discard_idx = p_policy.decide(
                current_hands[pid], current_board, hand_side, draws_left
            )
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

    # Step 3: 補完 turn + river
    river_need = 5 - len(current_board)
    if river_need > 0:
        if river_need > len(deck_copy):
            return None
        river_cards = rng.sample(deck_copy, river_need)
        for c in river_cards:
            deck_copy.remove(c)
        current_board.extend(river_cards)

    # Step 4: 評估
    return _evaluate_drawmaha_split(current_hands, current_board, hand_side)


def calc_drawmaha_equity(inp: DrawmahaInput) -> dict[str, Any]:
    """Drawmaha equity 計算（3 變體共用，依 inp.hand_side 路由 + range 支援）。"""
    start = time.perf_counter()

    used_cards: set[str] = set()
    for cards in inp.players.values():
        used_cards.update(cards)
    used_cards.update(inp.board)
    deck_full = [c for c in ALL_CARDS if c not in used_cards]

    policy = get_policy(inp.policy_name)
    pids = list(inp.players.keys())
    total_unknown = sum(inp.unknown_per_player.values())
    range_samplers = inp.range_samplers or {pid: None for pid in pids}
    has_range = any(range_samplers.get(pid) is not None for pid in pids)

    rng = random.Random(inp.seed) if inp.seed is not None else random.Random()
    equity_sum = {pid: 0.0 for pid in pids}
    board_wins = {pid: 0 for pid in pids}
    hand_wins = {pid: 0 for pid in pids}
    outcome_counts: dict[str, dict[str, int]] = {
        pid: {
            "scoop": 0,
            "shared_both": 0,
            "board_only": 0,
            "hand_only": 0,
            "quartered_board": 0,
            "quartered_hand": 0,
            "zero": 0,
        } for pid in pids
    }

    trials = inp.trials
    completed = 0
    attempts = 0
    max_attempts = trials * 15  # range + simulator double-rejection → 加更大上限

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

        # Step 2: 補 unknown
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

        shares = _simulate_one_hand_drawmaha(
            current_players, inp.board, current_deck,
            inp.draws_left, inp.hand_side, policy, rng,
            per_player_policies=inp.per_player_policies,
        )
        if shares is None:
            continue
        for pid in pids:
            equity_sum[pid] += shares[pid]["equity_share"]
            if shares[pid]["board_share"] > 0:
                board_wins[pid] += 1
            if shares[pid]["hand_share"] > 0:
                hand_wins[pid] += 1
            outcome = _classify_drawmaha_outcome(shares[pid])
            outcome_counts[pid][outcome] += 1

        completed += 1

    trials = completed
    if trials == 0:
        raise EquityCalcError("無法完成模擬", "Could not complete simulation")

    elapsed = time.perf_counter() - start
    results = []
    for pid in pids:
        unk = inp.unknown_per_player[pid]
        sampler = range_samplers.get(pid)
        if sampler is not None:
            hand_str = sampler.name
            range_str = sampler.name
        else:
            hand_str = "".join(inp.players[pid]) + "??" * unk
            range_str = ""
        outcomes = outcome_counts[pid]
        results.append({
            "player": pid,
            "hand": hand_str,
            "unknown_cards": unk,
            "range": range_str,
            "equity": round(equity_sum[pid] / trials, 6),
            "board_win_rate": round(board_wins[pid] / trials, 6),
            "hand_win_rate": round(hand_wins[pid] / trials, 6),
            "scoop": round(outcomes["scoop"] / trials, 6),
            "shared_both": round(outcomes["shared_both"] / trials, 6),
            "board_only": round(outcomes["board_only"] / trials, 6),
            "hand_only": round(outcomes["hand_only"] / trials, 6),
            "quartered_board": round(outcomes["quartered_board"] / trials, 6),
            "quartered_hand": round(outcomes["quartered_hand"] / trials, 6),
            "zero": round(outcomes["zero"] / trials, 6),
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

    game_label = f"drawmaha-{inp.hand_side}"
    return {
        "game": game_label,
        "trials": trials,
        "exact": False,
        "elapsed_seconds": round(elapsed, 4),
        "seed": inp.seed,
        "draws_left": inp.draws_left,
        "policy": inp.policy_name,
        "hand_side": inp.hand_side,
        "board": "".join(inp.board) if inp.board else "",
        "board_street": _street_name(len(inp.board)),
        "results": results,
        "warnings": warnings,
    }


def _street_name(n_board: int) -> str:
    """根據 board 張數回傳街名。"""
    return {0: "preflop", 3: "flop", 4: "turn", 5: "river"}.get(
        n_board, f"{n_board}_cards"
    )
