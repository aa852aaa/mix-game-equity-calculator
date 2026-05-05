"""Archie（5-card Draw Hi-Lo Split，雙 qualifier）。

規則：
- 5 張底牌（無 community）
- 1 次抽牌（傳統）
- 池分 Hi / Lo 兩半，**雙 qualifier**：
  - **Hi qualifier**：≥ pair of 9s（99+）或 ≥ pair of 6s（66+），依規則變體
  - **Lo qualifier**：A-5 lowball ≤ 8（8-or-better，含 A=1）
- Hi 評估：standard high hand（順子/同花算強）
- Lo 評估：A-5 lowball（順子/同花無害）

Pot 分配規則：
- Hi 與 Lo 都 qualify：split 50/50
- Hi qualify only：Hi 通吃整池
- Lo qualify only：Lo 通吃整池
- **都沒人 qualify**：兩種規則世界上都存在
  - **`split`（預設、亞洲規則常用）**：所有走到 showdown 的玩家平分整池
  - `best-high`（須明指）：最高 high hand 拿池（不論是否 qualify）

Hi qualifier 變體：
- `66+`（**預設**，亞洲規則常用、較鬆）：要 ≥ pair of 6s
- `99+`（較嚴）：要 ≥ pair of 9s（含 two pair / trips / 任何更高 category）

PokerKit：
- Hi: StandardHighHand
- Lo: RegularLowHand + 自加 ≤8 qualifier 過濾
"""

from __future__ import annotations

import logging
import random
import time
from dataclasses import dataclass
from typing import Any, Protocol

from pokerkit import RegularLowHand, StandardHighHand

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
from poker_equity.games.draw_5h import _hand_category, _rank_value_high
from poker_equity.games.draw_a5 import _is_made_low_a5, _rank_value_a5

logger = logging.getLogger(__name__)


# ----- DrawPolicy -----


class ArchiePolicy(Protocol):
    """Archie 抽牌策略介面。"""

    name: str

    def decide(self, hand: list[str], draws_left: int) -> list[int]:
        """回傳要丟的卡片 index list。"""
        ...


class ArchieBasicPolicy:
    """永遠 stand pat。"""

    name = "basic"

    def decide(self, hand: list[str], draws_left: int) -> list[int]:
        """永遠不換。"""
        return []


class ArchieHeuristicPolicy:
    """Archie 教科書策略（推薦預設）：

    決策樹：
    1. 同時 pat hi（≥straight）+ pat lo（≤8）→ pat（雙贏 monster）
    2. Pat hi（≥flush 或 ≥straight）→ pat（hi 主導）
    3. Pat lo（≤8）→ pat（lo 主導）
    4. Trips → 換 2（攻 hi side full house / quads）
    5. Two pair → 換 1
    6. Pair → 換 3（攻 hi side trips）
    7. 4-card to 7-low（如 As2s3s4sKh）→ 換 1（攻 lo）
    8. 高牌：保留最低 3 張 ≤8 → 攻 lo（draw to wheel/8-low）
    """

    name = "heuristic"

    def decide(self, hand: list[str], draws_left: int) -> list[int]:
        """依牌型決定換牌。"""
        # 1. Pat hi + lo（雙 pat）
        hi_cat = _hand_category(hand)
        lo_pat = _is_made_low_a5(hand, threshold=8)

        # 雙 pat：直接 pat（不論哪個強都贏）
        if lo_pat and hi_cat in ("straight", "straight_flush", "flush"):
            return []

        # 強 hi 也 pat
        if hi_cat in ("straight_flush", "quads", "full_house", "flush", "straight"):
            return []

        # Pat lo（單獨）也 pat
        if lo_pat:
            return []

        # Trips → 換 2
        if hi_cat == "trips":
            from collections import Counter
            ranks = [c[0] for c in hand]
            rank_counts = Counter(ranks)
            trip_rank = max(rank_counts, key=lambda r: rank_counts[r])
            return [i for i, r in enumerate(ranks) if r != trip_rank]

        # Two pair → 換 1
        if hi_cat == "two_pair":
            from collections import Counter
            ranks = [c[0] for c in hand]
            rank_counts = Counter(ranks)
            kicker_ranks = {r for r, c in rank_counts.items() if c == 1}
            return [i for i, r in enumerate(ranks) if r in kicker_ranks]

        # Pair → 換 3
        if hi_cat == "pair":
            from collections import Counter
            ranks = [c[0] for c in hand]
            rank_counts = Counter(ranks)
            pair_rank = [r for r, c in rank_counts.items() if c == 2][0]
            return [i for i, r in enumerate(ranks) if r != pair_rank]

        # 高牌：偏向攻 lo
        # 數有幾張 ≤8（A-5 low candidates），unpaired 部分
        ranks = [c[0] for c in hand]
        lo_idx = [
            i for i, r in enumerate(ranks)
            if _rank_value_a5(r) <= 8
        ]
        # 若 4 張 ≤8 且不重複：4-card to 8-low → 換 1（高牌）
        lo_ranks_unique = {ranks[i] for i in lo_idx}
        if len(lo_idx) == 4 and len(lo_ranks_unique) == 4:
            # 換非 lo 那 1 張
            return [i for i in range(5) if i not in lo_idx]
        # 若 ≥3 張 ≤8 unpaired → 攻 lo，換高的
        if len(lo_idx) >= 3 and len(lo_ranks_unique) >= 3:
            high_idx = [i for i in range(5) if i not in lo_idx]
            return high_idx
        # 否則 fallback：保留最低 1 張，換其餘 4
        rank_vals_a5 = [_rank_value_a5(r) for r in ranks]
        sorted_idx = sorted(range(5), key=lambda i: rank_vals_a5[i])
        keep = {sorted_idx[0]}
        return [i for i in range(5) if i not in keep]


POLICIES: dict[str, type] = {
    "basic": ArchieBasicPolicy,
    "heuristic": ArchieHeuristicPolicy,
}


def get_policy(name: str) -> ArchiePolicy:
    """依名取 policy 實例。"""
    if name not in POLICIES:
        raise ValueError(f"未知 Archie policy '{name}'，可選：{list(POLICIES)}")
    return POLICIES[name]()


# ----- Input -----


@dataclass
class ArchieInput:
    """Archie 輸入。

    Attributes:
        hi_qualifier_rank: hi side qualifier，6 表 66+（預設、亞洲），9 表 99+。
        no_qualifier_rule: 雙無 qualify 時規則，"split"（預設、平分）或 "best-high"（最高 high hand 拿池）。
    """

    players: dict[str, list[str]]
    unknown_per_player: dict[str, int]
    draws_left: int
    policy_name: str = "heuristic"
    trials: int = 10_000
    seed: int | None = None
    hi_qualifier_rank: int = 6  # 預設 66+（亞洲規則常用）
    no_qualifier_rule: str = "split"  # 預設平分（亞洲規則常用）
    # Range 支援
    range_samplers: dict[str, FiveCardDrawSampler | None] | None = None
    range_input_strs: dict[str, str] | None = None
    # Per-player policy override（給策略比較工具用）
    per_player_policies: dict[str, "ArchiePolicy"] | None = None


def parse_archie_input(
    p_hands: dict[str, str],
    draws_left: int,
    max_draws: int = 1,
    policy_name: str = "heuristic",
    trials: int = 10_000,
    seed: int | None = None,
    hi_qualifier_rank: int = 6,
    no_qualifier_rule: str = "split",
) -> ArchieInput:
    """解析 Archie CLI input。

    Args:
        hi_qualifier_rank: 6 表 66+ qualifier（預設、亞洲規則常用），9 表 99+。
        no_qualifier_rule: "split"（預設、平分）或 "best-high"（最高 high hand 拿池）。
    """
    if len(p_hands) < 2:
        raise MissingPlayerError(
            "至少需要 2 位玩家", "Need at least 2 players"
        )
    if not (0 <= draws_left <= max_draws):
        raise ValueError(f"draws-left 必須 0..{max_draws}")
    if hi_qualifier_rank not in (6, 9):
        raise ValueError(f"hi_qualifier_rank 必須 6（66+）或 9（99+），got {hi_qualifier_rank}")
    if no_qualifier_rule not in ("split", "best-high"):
        raise ValueError(f"no_qualifier_rule 必須 'split' 或 'best-high'，got '{no_qualifier_rule}'")

    players: dict[str, list[str]] = {}
    unknown_per_player: dict[str, int] = {}
    range_samplers: dict[str, FiveCardDrawSampler | None] = {}
    range_input_strs: dict[str, str] = {}
    all_known: list[str] = []

    for pid, hs in p_hands.items():
        # 1. 先試 5-card draw range（包含 AAxxx / pair+ / trips+ 等）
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
                f"{pid} 手牌（Archie 必為 5 張，含未知）：實際 {len(known) + unk} 張",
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
    return ArchieInput(
        players=players,
        unknown_per_player=unknown_per_player,
        draws_left=draws_left,
        policy_name=policy_name,
        trials=trials,
        seed=seed,
        hi_qualifier_rank=hi_qualifier_rank,
        no_qualifier_rule=no_qualifier_rule,
        range_samplers=range_samplers,
        range_input_strs=range_input_strs,
    )


# ----- Evaluator -----


def _try_lo_a5_qualified(hand: list[str], threshold: int = 8):
    """若 hand qualify A-5 ≤threshold，回傳 RegularLowHand；否則 None。"""
    if not _is_made_low_a5(hand, threshold=threshold):
        return None
    return RegularLowHand.from_game("".join(hand), "")


def _hi_qualifies(hand: list[str], qualifier_rank: int) -> bool:
    """判斷 5-card hand 是否 qualify hi side（≥ pair of qualifier_rank）。

    qualifier_rank=6 表 66+；=9 表 99+。
    任何 two_pair 以上都自動 qualify。
    """
    cat = _hand_category(hand)
    if cat == "high_card":
        return False
    if cat == "pair":
        from collections import Counter
        ranks = [c[0] for c in hand]
        rank_counts = Counter(ranks)
        pair_rank_str = [r for r, c in rank_counts.items() if c == 2][0]
        return _rank_value_high(pair_rank_str) >= qualifier_rank
    return True  # two_pair / trips / straight / flush / etc. 都 qualify


def _evaluate_archie_split(
    players: dict[str, list[str]],
    hi_qualifier_rank: int = 6,
    no_qualifier_rule: str = "split",
) -> dict[str, dict[str, float]]:
    """評估 Archie split pot（雙 qualifier）：

    Pot 分配：
    - 若 hi qualify + lo qualify：split 50/50，各自最強拿
    - 若只有 hi qualify：hi 通吃整池
    - 若只有 lo qualify：lo 通吃整池
    - 若都沒人 qualify：依 `no_qualifier_rule` 處理：
      - `"split"`（預設）：所有玩家平分整池
      - `"best-high"`：最高 high hand（不論 qualify）拿池

    Returns:
        {pid: {"hi_share": 0..1, "lo_share": 0..1, "equity_share": 0..1}}
        - hi_share / lo_share: 該玩家在該 side 的占比（0、1/N、1）
        - equity_share: 該玩家整池占比（已考慮 split 比例）
    """
    pids = list(players.keys())

    # 1. Hi: 計算所有人 hi hand + qualified set
    hi_hands = {
        pid: StandardHighHand.from_game("".join(cards), "")
        for pid, cards in players.items()
    }
    hi_qualified_pids = [
        pid for pid, cards in players.items()
        if _hi_qualifies(cards, hi_qualifier_rank)
    ]
    if hi_qualified_pids:
        hi_qualified_hands = {pid: hi_hands[pid] for pid in hi_qualified_pids}
        best_hi = max(hi_qualified_hands.values())
        hi_winners = [pid for pid in hi_qualified_pids if hi_hands[pid] == best_hi]
        hi_share_each = 1.0 / len(hi_winners)
    else:
        hi_winners = []
        hi_share_each = 0.0

    # 2. Lo: A-5 ≤8 qualifier
    lo_hands = {
        pid: _try_lo_a5_qualified(cards, threshold=8)
        for pid, cards in players.items()
    }
    lo_qualified = {pid: h for pid, h in lo_hands.items() if h is not None}
    if lo_qualified:
        best_lo = max(lo_qualified.values())
        lo_winners = [pid for pid, h in lo_qualified.items() if h == best_lo]
        lo_share_each = 1.0 / len(lo_winners)
    else:
        lo_winners = []
        lo_share_each = 0.0

    has_hi_qualifier = bool(hi_winners)
    has_lo_qualifier = bool(lo_winners)

    result: dict[str, dict[str, float]] = {}

    # Case A: 雙 qualifier → 50/50 split
    if has_hi_qualifier and has_lo_qualifier:
        for pid in pids:
            in_hi = pid in hi_winners
            in_lo = pid in lo_winners
            hi_part = 0.5 * hi_share_each if in_hi else 0.0
            lo_part = 0.5 * lo_share_each if in_lo else 0.0
            result[pid] = {
                "hi_share": hi_share_each if in_hi else 0.0,
                "lo_share": lo_share_each if in_lo else 0.0,
                "equity_share": hi_part + lo_part,
            }
        return result

    # Case B: 只有 hi qualify → hi 通吃整池
    if has_hi_qualifier and not has_lo_qualifier:
        for pid in pids:
            in_hi = pid in hi_winners
            result[pid] = {
                "hi_share": hi_share_each if in_hi else 0.0,
                "lo_share": 0.0,
                "equity_share": hi_share_each if in_hi else 0.0,
            }
        return result

    # Case C: 只有 lo qualify → lo 通吃整池
    if has_lo_qualifier and not has_hi_qualifier:
        for pid in pids:
            in_lo = pid in lo_winners
            result[pid] = {
                "hi_share": 0.0,
                "lo_share": lo_share_each if in_lo else 0.0,
                "equity_share": lo_share_each if in_lo else 0.0,
            }
        return result

    # Case D: 都沒 qualify
    if no_qualifier_rule == "split":
        # 所有玩家平分整池（預設、亞洲規則）
        share_each = 1.0 / len(pids)
        for pid in pids:
            result[pid] = {
                "hi_share": 0.0,
                "lo_share": 0.0,
                "equity_share": share_each,
            }
        return result

    # no_qualifier_rule == "best-high"：最高 high hand（不論 qualify）拿池
    best_hi_unqual = max(hi_hands.values())
    fallback_winners = [pid for pid, h in hi_hands.items() if h == best_hi_unqual]
    fallback_share_each = 1.0 / len(fallback_winners)
    for pid in pids:
        in_fb = pid in fallback_winners
        result[pid] = {
            "hi_share": fallback_share_each if in_fb else 0.0,
            "lo_share": 0.0,
            "equity_share": fallback_share_each if in_fb else 0.0,
        }
    return result


def _classify_outcome(
    pid: str, share: dict[str, float], all_shares: dict[str, dict[str, float]]
) -> str:
    """分類 split outcome：scoop / shared_both / hi_only / lo_only / quartered_hi / quartered_lo / no_qual_split / zero。"""
    hi = share["hi_share"]
    lo = share["lo_share"]
    eq = share["equity_share"]

    has_hi_qualifier = any(s["hi_share"] > 0 for s in all_shares.values())
    has_lo_qualifier = any(s["lo_share"] > 0 for s in all_shares.values())

    # 雙無 qualifier + split rule：所有玩家都拿到 equity 但 hi/lo 都是 0
    if not has_hi_qualifier and not has_lo_qualifier and eq > 0:
        return "no_qual_split"

    if hi == 1.0 and lo == 1.0:
        return "scoop"  # 通吃
    if hi == 1.0 and not has_lo_qualifier:
        return "scoop"  # hi 通吃（無 lo qualifier）
    if hi == 1.0 and lo == 0.0:
        return "hi_only"  # hi 拿 0.5（lo 別人贏）
    if hi == 0.0 and lo == 1.0:
        return "lo_only"
    if 0 < hi < 1 and 0 < lo < 1:
        return "shared_both"  # 雙邊都共享
    if 0 < hi < 1 and lo == 0:
        return "quartered_hi"  # hi 被 split（多人 tie hi）
    if hi == 0 and 0 < lo < 1:
        return "quartered_lo"
    if hi > 0 and lo == 0:
        return "hi_only"
    if hi == 0 and lo > 0:
        return "lo_only"
    return "zero"


# ----- Simulation -----


def _simulate_one_hand_archie(
    players: dict[str, list[str]],
    deck: list[str],
    draws_left: int,
    policy: ArchiePolicy,
    rng: random.Random,
    hi_qualifier_rank: int = 6,
    no_qualifier_rule: str = "split",
    per_player_policies: dict[str, ArchiePolicy] | None = None,
) -> dict[str, dict[str, float]]:
    """跑一局 Archie 模擬，回傳 split shares。"""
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

    return _evaluate_archie_split(
        current_hands,
        hi_qualifier_rank=hi_qualifier_rank,
        no_qualifier_rule=no_qualifier_rule,
    )


def calc_archie_equity(inp: ArchieInput) -> dict[str, Any]:
    """Archie equity 計算（5-card draw + A-5 ≤8 split + 雙 qualifier + range 支援）。"""
    start = time.perf_counter()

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
    equity_sum = {pid: 0.0 for pid in pids}
    hi_wins = {pid: 0 for pid in pids}
    lo_wins = {pid: 0 for pid in pids}
    outcome_counts: dict[str, dict[str, int]] = {
        pid: {
            "scoop": 0,
            "shared_both": 0,
            "hi_only": 0,
            "lo_only": 0,
            "quartered_hi": 0,
            "quartered_lo": 0,
            "no_qual_split": 0,
            "zero": 0,
        } for pid in pids
    }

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

        shares = _simulate_one_hand_archie(
            current_players, current_deck, inp.draws_left, policy, rng,
            hi_qualifier_rank=inp.hi_qualifier_rank,
            no_qualifier_rule=inp.no_qualifier_rule,
            per_player_policies=inp.per_player_policies,
        )
        for pid in pids:
            equity_sum[pid] += shares[pid]["equity_share"]
            if shares[pid]["hi_share"] > 0:
                hi_wins[pid] += 1
            if shares[pid]["lo_share"] > 0:
                lo_wins[pid] += 1
            outcome = _classify_outcome(pid, shares[pid], shares)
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
            "hi_win_rate": round(hi_wins[pid] / trials, 6),
            "lo_win_rate": round(lo_wins[pid] / trials, 6),
            "scoop": round(outcomes["scoop"] / trials, 6),
            "shared_both": round(outcomes["shared_both"] / trials, 6),
            "hi_only": round(outcomes["hi_only"] / trials, 6),
            "lo_only": round(outcomes["lo_only"] / trials, 6),
            "quartered_hi": round(outcomes["quartered_hi"] / trials, 6),
            "quartered_lo": round(outcomes["quartered_lo"] / trials, 6),
            "no_qual_split": round(outcomes["no_qual_split"] / trials, 6),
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

    return {
        "game": "archie",
        "trials": trials,
        "exact": False,
        "elapsed_seconds": round(elapsed, 4),
        "seed": inp.seed,
        "draws_left": inp.draws_left,
        "policy": inp.policy_name,
        "hi_qualifier": f"{inp.hi_qualifier_rank}{inp.hi_qualifier_rank}+",
        "no_qualifier_rule": inp.no_qualifier_rule,
        "results": results,
        "warnings": warnings,
    }
