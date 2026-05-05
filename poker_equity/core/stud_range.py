"""Stud / Razz / Stud8 用的暗牌 range sampler。

Stud 系列的 range 概念與 Hold'em / Draw 不同：
- 你**看得到自己的明牌**，看不到對手暗牌
- 對手的 starting range 通常用「暗牌類型」描述，不是「整手 5 張類型」
- 所以 range = 暗牌 sampler，明牌仍是具體已知

支援的 keyword（用法 `(keyword)up_cards`）：

| 寫法 | 意思 | 適用 |
|---|---|---|
| `(low)X` | 暗 2 張都 ≤8 unpaired（A 視為低）| Razz / Stud8 起手 |
| `(wheel)X` | 暗 2 張都 wheel cards (A,2,3,4,5) unpaired | Razz nut draw |
| `(big)X` | 暗 2 張都 ≥J unpaired | Stud high pair 起手 |
| `(pair)X` | 暗 1 張與明牌 X 成 pair（split pair）| Stud / Razz |
| `(any)X` / `(random)X` | 任意（同 `(xx)X`，給 unknown 處理）| 已支援 |
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Protocol


class StudDownSampler(Protocol):
    """暗牌 range sampler 介面。"""

    name: str

    def sample(
        self,
        available: list[str],
        up_cards: list[str],
        existing_down: list[str],
        needed: int,
        rng: random.Random,
    ) -> list[str] | None:
        """從 available 抽 `needed` 張暗牌，符合條件。

        Args:
            available: 可用的牌（已扣 used_cards）
            up_cards: 玩家明牌（context）
            existing_down: 已給定的暗牌（部分已知時）
            needed: 還要抽幾張
            rng: 隨機產生器

        Returns:
            抽到的牌 list，無法時 None。
        """
        ...


# ----- 工具 -----


def _check_no_pair_within(cards: list[str]) -> bool:
    """檢查 list 內無 pair（rank 都不重複）。"""
    return len(set(c[0] for c in cards)) == len(cards)


def _no_pair_with(new_cards: list[str], existing: list[str]) -> bool:
    """new_cards 內部 unpaired 且不與 existing pair。"""
    if not _check_no_pair_within(new_cards):
        return False
    existing_ranks = set(c[0] for c in existing)
    for c in new_cards:
        if c[0] in existing_ranks:
            return False
    return True


# ----- Sampler 實作 -----


@dataclass
class LowDownRange:
    """暗牌都 ≤8 unpaired（A 為低，符合 Razz / Stud8）。"""

    name: str = "low"

    def sample(self, available, up_cards, existing_down, needed, rng):
        if needed <= 0:
            return list(existing_down)
        # ≤8 含 A, 2-8（A 在 Razz 是 low）
        candidates = [
            c
            for c in available
            if c[0] in "A2345678"
            and c not in existing_down
            and c not in up_cards
        ]
        if needed > len(candidates):
            return None
        for _ in range(100):
            chosen = rng.sample(candidates, needed)
            if _no_pair_with(chosen, existing_down):
                return chosen
        return None


@dataclass
class WheelDownRange:
    """暗牌都 wheel cards (A,2,3,4,5) unpaired。"""

    name: str = "wheel"

    def sample(self, available, up_cards, existing_down, needed, rng):
        if needed <= 0:
            return list(existing_down)
        candidates = [
            c
            for c in available
            if c[0] in "A2345"
            and c not in existing_down
            and c not in up_cards
        ]
        if needed > len(candidates):
            return None
        for _ in range(100):
            chosen = rng.sample(candidates, needed)
            if _no_pair_with(chosen, existing_down):
                return chosen
        return None


@dataclass
class BigDownRange:
    """暗牌都 ≥J unpaired（high pair starting）。"""

    name: str = "big"

    def sample(self, available, up_cards, existing_down, needed, rng):
        if needed <= 0:
            return list(existing_down)
        candidates = [
            c
            for c in available
            if c[0] in "JQKA"
            and c not in existing_down
            and c not in up_cards
        ]
        if needed > len(candidates):
            return None
        for _ in range(100):
            chosen = rng.sample(candidates, needed)
            if _no_pair_with(chosen, existing_down):
                return chosen
        return None


@dataclass
class PairDownRange:
    """暗 1 張與明牌成 pair（split pair on third street）。"""

    name: str = "pair"

    def sample(self, available, up_cards, existing_down, needed, rng):
        if not up_cards:
            return None  # 沒明牌無法判斷 pair
        if needed <= 0:
            return list(existing_down)
        # 隨機選一張明牌作 pair target
        for _ in range(50):
            up_target = rng.choice(up_cards)
            target_rank = up_target[0]
            # 找該 rank 的可用暗牌
            pair_candidates = [
                c
                for c in available
                if c[0] == target_rank
                and c not in existing_down
                and c not in up_cards
            ]
            if not pair_candidates:
                continue
            pair_card = rng.choice(pair_candidates)
            if needed == 1:
                return [pair_card]
            # needed >= 2：再抽 needed-1 張任意（不與 existing 或 pair_card pair）
            rest_pool = [
                c
                for c in available
                if c not in existing_down
                and c not in up_cards
                and c != pair_card
                and c[0] != target_rank
            ]
            if needed - 1 > len(rest_pool):
                continue
            for _ in range(20):
                rest = rng.sample(rest_pool, needed - 1)
                if _no_pair_with(rest, existing_down + [pair_card]):
                    return [pair_card] + rest
        return None


# ----- Parser -----


_KEYWORD_RANGES = {
    "low": LowDownRange,
    "wheel": WheelDownRange,
    "big": BigDownRange,
    "pair": PairDownRange,
}


def parse_stud_down_range(s: str) -> StudDownSampler | None:
    """解析暗牌 range keyword。

    Returns:
        StudDownSampler instance；'any' / 'random' 回傳 None（用 unknown 處理）。
    """
    s_lower = s.strip().lower()
    if s_lower in ("any", "random"):
        return None  # alias for full unknown
    if s_lower in _KEYWORD_RANGES:
        return _KEYWORD_RANGES[s_lower]()
    raise ValueError(
        f"未知 Stud down range：'{s}'（可選：low / wheel / big / pair / any / random）"
    )


def looks_like_stud_down_range(s: str) -> bool:
    """判斷是否為 keyword range。"""
    s_lower = s.strip().lower()
    return s_lower in _KEYWORD_RANGES or s_lower in ("any", "random")
