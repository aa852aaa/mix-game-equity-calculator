"""2-7 Lowball 系列 equity 計算（Limit Triple Draw + NL Single Draw）。

2-7 Lowball 規則：
- 5 張手牌（無 community）
- A 為高牌（不能做最低）
- 順子與同花算 high（毀 low）
- Pair 也是 high
- 最佳牌：2-3-4-5-7（rainbow）= "Number One"

兩種變體：
- 2-7 Triple Draw（Limit）：3 次抽牌
- NL 2-7 Single Draw：1 次抽牌

⚠ DrawPolicy 是核心：對手抽牌策略影響 equity 極大（Codex 警告）。
   提供 3 個內建 policies 讓使用者選。
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass
from typing import Any, Callable, Protocol

from pokerkit import StandardLowHand

from poker_equity.core.card import (
    ALL_CARDS,
    parse_hand_with_unknowns,
    validate_no_duplicates,
)
from poker_equity.core.draw_range import (
    DrawSampler,
    looks_like_draw_range,
    parse_draw_range,
)
from poker_equity.exceptions import (
    EquityCalcError,
    InvalidCardError,
    MissingPlayerError,
    WrongCardCountError,
)


# ----- DrawPolicy 框架 -----


class DrawPolicy(Protocol):
    """抽牌策略介面：給定當前手牌，回傳要丟哪幾張。"""

    name: str

    def decide(self, hand: list[str], draws_left: int) -> list[int]:
        """回傳要丟掉的 card indices（in hand）。空 list = stand pat。"""
        ...


def _rank_value(card: str) -> int:
    """卡片 rank 在 2-7 lowball 的數值（A 最大 = 14）。"""
    rank = card[0]
    order = {
        "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7,
        "8": 8, "9": 9, "T": 10, "J": 11, "Q": 12, "K": 13, "A": 14,
    }
    return order[rank]


def _is_made_low(hand: list[str], threshold: int = 8) -> bool:
    """判斷是否成 made low（5 張不重複、無 pair、無順子同花、最高 ≤ threshold）。"""
    if len(hand) != 5:
        return False
    ranks = [c[0] for c in hand]
    rank_vals = [_rank_value(c) for c in hand]
    if len(set(ranks)) != 5:  # 有 pair
        return False
    if max(rank_vals) > threshold:
        return False
    suits = [c[1] for c in hand]
    if len(set(suits)) == 1:  # 同花
        return False
    sorted_vals = sorted(rank_vals)
    # 順子：5 張連續
    if sorted_vals[-1] - sorted_vals[0] == 4 and len(set(sorted_vals)) == 5:
        return False
    # 特殊順子 A-2-3-4-5（在 2-7 中還是順子，不算 low）
    if set(rank_vals) == {2, 3, 4, 5, 14}:  # A=14
        return False
    return True


# ----- Built-in policies -----


class BasicPolicy:
    """永遠 stand pat（最保守，對 PAT 8-low 以下用）。"""

    name = "basic"

    def decide(self, hand: list[str], draws_left: int) -> list[int]:
        return []


class PatOrDraw1Policy:
    """已成 8-low 以下 pat；否則丟最高 1 張。"""

    name = "pat-or-draw1"

    def decide(self, hand: list[str], draws_left: int) -> list[int]:
        if _is_made_low(hand, threshold=8):
            return []
        # 找最高的 1 張
        rank_vals = [_rank_value(c) for c in hand]
        max_idx = rank_vals.index(max(rank_vals))
        return [max_idx]


class HeuristicPolicy:
    """保留 ≤7 的低牌、棄 pair / A / ≥8（推薦預設）。"""

    name = "heuristic"

    def decide(self, hand: list[str], draws_left: int) -> list[int]:
        if _is_made_low(hand, threshold=8):
            return []  # pat 8-low 以下

        ranks = [c[0] for c in hand]
        rank_vals = [_rank_value(c) for c in hand]
        discards: list[int] = []

        # 找重複 rank（pair 處理：留一張、丟其他）
        seen_ranks: dict[str, int] = {}
        for i, r in enumerate(ranks):
            if r in seen_ranks:
                discards.append(i)
            else:
                seen_ranks[r] = i

        # 找 ≥ 8 的高牌（A 算 14）
        for i, v in enumerate(rank_vals):
            if v >= 8 and i not in discards:
                discards.append(i)

        # 限制：最多丟 3 張（保守）；最後一次 draw 可全丟
        if draws_left == 1:
            return discards[:5]  # 最後一次可全丟
        return discards[:3]


# 字串 → policy 對照
POLICIES: dict[str, type] = {
    "basic": BasicPolicy,
    "pat-or-draw1": PatOrDraw1Policy,
    "heuristic": HeuristicPolicy,
}


def get_policy(name: str) -> DrawPolicy:
    """取得內建 policy instance。"""
    if name not in POLICIES:
        raise ValueError(
            f"未知的 draw policy「{name}」，可選：{', '.join(POLICIES)}"
        )
    return POLICIES[name]()


# ----- Input -----


@dataclass
class DrawInput:
    """2-7 Lowball Draw 輸入。

    每位玩家三選一：
    1. specific cards：players[pid] = [...5 張...]
    2. unknown：unknown_per_player[pid] = 5（players[pid] = []）
    3. range：samplers[pid] = DrawSampler（players[pid] = [], unknown=0）
    """

    players: dict[str, list[str]]
    unknown_per_player: dict[str, int]
    samplers: dict[str, DrawSampler | None]
    draws_left: int
    policy_name: str = "heuristic"
    trials: int = 10_000
    seed: int | None = None
    range_input_strs: dict[str, str] | None = None
    # Per-player policy override（給策略比較工具用）
    per_player_policies: dict[str, "DrawPolicy"] | None = None


def parse_draw_input(
    p_hands: dict[str, str],
    draws_left: int,
    max_draws: int,
    policy_name: str = "heuristic",
    trials: int = 10_000,
    seed: int | None = None,
) -> DrawInput:
    """解析 Draw CLI input。

    每位玩家自動辨識三種輸入：
    1. specific：'2c3d4s5h7c'（10 字符）
    2. unknown：'xxxxxxxxxx' / '2c3d4sxxxx'（含 x/?）
    3. range：'random' / 'pat-7' / 'pat-8' / '1card-to-7' 等
    """
    if len(p_hands) < 2:
        raise MissingPlayerError(
            f"至少需要 2 位玩家，目前只有 {len(p_hands)} 位",
            f"Need at least 2 players, got {len(p_hands)}",
        )
    if not (0 <= draws_left <= max_draws):
        raise ValueError(
            f"draws-left 必須在 0..{max_draws} 之間，目前 {draws_left}"
        )
    players: dict[str, list[str]] = {}
    unknown_per_player: dict[str, int] = {}
    samplers: dict[str, DrawSampler | None] = {}
    range_input_strs: dict[str, str] = {}
    all_known: list[str] = []

    for pid, hs in p_hands.items():
        # 1. range（looks_like_draw_range 比 unknown 先判，因 'random' 會被 'x' check 誤判）
        if looks_like_draw_range(hs):
            try:
                sampler = parse_draw_range(hs)
            except (ValueError, InvalidCardError) as e:
                raise WrongCardCountError(
                    f"{pid} range「{hs}」解析失敗：{e}",
                    f"{pid} range '{hs}' parse failed",
                    context=pid,
                ) from e
            players[pid] = []
            unknown_per_player[pid] = 0
            samplers[pid] = sampler
            range_input_strs[pid] = hs
            continue

        # 2. unknown
        if "?" in hs or "x" in hs.lower():
            try:
                known, unk = parse_hand_with_unknowns(hs)
            except InvalidCardError as e:
                raise WrongCardCountError(
                    f"{pid} 手牌「{hs}」格式錯：{e.message_zh}",
                    f"{pid} hand '{hs}' format error",
                    context=pid,
                ) from e
            if len(known) + unk != 5:
                raise WrongCardCountError(
                    f"{pid} 手牌（2-7 必為 5 張，含未知）：實際 {len(known) + unk} 張",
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

        # 3. specific
        try:
            known, unk = parse_hand_with_unknowns(hs)
        except InvalidCardError as e:
            raise WrongCardCountError(
                f"{pid} 手牌「{hs}」格式錯：{e.message_zh}",
                f"{pid} hand '{hs}' format error",
                context=pid,
            ) from e
        if len(known) + unk != 5:
            raise WrongCardCountError(
                f"{pid} 手牌（2-7 必為 5 張）：實際 {len(known) + unk} 張",
                f"{pid} hand must be 5 cards, got {len(known) + unk}",
                expected=5,
                got=len(known) + unk,
                context=pid,
            )
        players[pid] = known
        unknown_per_player[pid] = unk
        samplers[pid] = None
        all_known.extend(known)

    validate_no_duplicates(all_known, context="所有玩家已知手牌合計")
    return DrawInput(
        players=players,
        unknown_per_player=unknown_per_player,
        samplers=samplers,
        draws_left=draws_left,
        policy_name=policy_name,
        trials=trials,
        seed=seed,
        range_input_strs=range_input_strs,
    )


# ----- Equity 計算 -----


def _evaluate_27_low(hand: list[str]):
    """評估 5-card 2-7 lowball hand strength。"""
    return StandardLowHand.from_game("".join(hand), "")


def _simulate_one_hand(
    players: dict[str, list[str]],
    deck: list[str],
    draws_left: int,
    policy: DrawPolicy,
    rng: random.Random,
    per_player_policies: dict[str, DrawPolicy] | None = None,
) -> list[str]:
    """模擬一局：跑完所有 draws，回傳贏家 list。"""
    current_hands = {pid: list(cards) for pid, cards in players.items()}
    deck_copy = list(deck)

    for _ in range(draws_left):
        # 每個玩家依 policy 決定丟哪幾張
        for pid in current_hands:
            p_policy = (
                per_player_policies[pid]
                if per_player_policies and pid in per_player_policies
                else policy
            )
            discard_idx = p_policy.decide(current_hands[pid], draws_left)
            if not discard_idx:
                continue
            # 丟牌 → 從 deck 抽相同張數
            new_hand = [
                c for i, c in enumerate(current_hands[pid]) if i not in discard_idx
            ]
            n_draw = len(discard_idx)
            if n_draw > len(deck_copy):
                # 牌不夠（極罕見），直接 stand pat
                continue
            drawn = rng.sample(deck_copy, n_draw)
            for d in drawn:
                deck_copy.remove(d)
            new_hand.extend(drawn)
            current_hands[pid] = new_hand

    # 攤牌：找贏家
    evaluated = {pid: _evaluate_27_low(cards) for pid, cards in current_hands.items()}
    best = max(evaluated.values())  # 2-7 lowball：max hand_value = 最強 low
    winners = [pid for pid, h in evaluated.items() if h == best]
    return winners


def calc_27_draw_equity(inp: DrawInput, game_name: str) -> dict[str, Any]:
    """共用：2-7 TD 與 NL 2-7 SD 都用這個函式。

    支援對手未知牌：每 trial 先隨機填充對手未知牌位，再跑抽牌模擬。
    """
    start = time.perf_counter()

    used_cards: set[str] = set()
    for cards in inp.players.values():
        used_cards.update(cards)
    deck = [c for c in ALL_CARDS if c not in used_cards]

    policy = get_policy(inp.policy_name)
    pids = list(inp.players.keys())
    total_unknown = sum(inp.unknown_per_player.values())

    rng = random.Random(inp.seed) if inp.seed is not None else random.Random()
    wins = {pid: 0 for pid in pids}
    ties = {pid: 0 for pid in pids}
    trials = inp.trials

    has_range = any(inp.samplers.get(pid) for pid in pids)
    completed = 0
    attempts = 0
    max_attempts = trials * 10

    while completed < trials and attempts < max_attempts:
        attempts += 1
        current_players: dict[str, list[str]] = {pid: list(inp.players[pid]) for pid in pids}
        used_init: set[str] = set()
        for cards in current_players.values():
            used_init.update(cards)

        # 1. range player 抽 5-card combo（順序隨機）
        range_pids = [pid for pid in pids if inp.samplers.get(pid)]
        rng.shuffle(range_pids)
        skip_trial = False
        for pid in range_pids:
            sampler = inp.samplers[pid]
            available_for_range = [c for c in deck if c not in used_init]
            combo = sampler.sample(available_for_range, rng)
            if combo is None:
                skip_trial = True
                break
            current_players[pid] = list(combo)
            used_init.update(combo)
        if skip_trial:
            continue

        # 2. unknown player 補
        if total_unknown > 0:
            available = [c for c in deck if c not in used_init]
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

        # 3. 跑 draw simulation
        current_deck = [c for c in deck if c not in used_init]
        winners = _simulate_one_hand(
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
        raise EquityCalcError(
            "無法完成任何模擬：range / unknown 與已知 cards 衝突",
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
        "game": game_name,
        "trials": trials,
        "exact": False,
        "elapsed_seconds": round(elapsed, 4),
        "seed": inp.seed,
        "draws_left": inp.draws_left,
        "policy": inp.policy_name,
        "results": results,
        "warnings": [
            f"Auto-draw policy '{inp.policy_name}' applied for both players. "
            f"Equity is sensitive to draw strategy choice. "
            f"For more accuracy, both players need to specify draw choices manually (v2 feature)."
        ] if inp.draws_left > 0 else [],
    }
