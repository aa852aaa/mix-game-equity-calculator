"""5-card Draw 系列（draw5h / archie / drawmaha hi 變體）的 hand range。

支援兩類 syntax：

**Class A: 共用 5-card omaha syntax（hole-shape 描述）**

| 寫法 | 意思 |
|---|---|
| `random` / `any` | 任何 5 張 |
| `AAxxx` / `KKxxx` / ... | 含某對 + 3 任意 |
| `A2xxx` / `AKxxx` | 含 2 張不同 rank + 3 任意 |
| `AAAxx` | 含 trip + 2 任意 |
| `AAKKx` | 含兩對 + 1 任意 |

**Class B: Made-hand category（5-card draw 專屬）**

| 寫法 | 意思 |
|---|---|
| `pair+` / `pair-plus` | 5 張至少含 1 對 |
| `2pair+` / `twopair+` | 至少 two pair |
| `trips+` | 至少 trips |
| `straight+` | 至少 straight |
| `flush+` | 至少 flush |
| `fullhouse+` / `boat+` | 至少 full house |
| `quads+` | quads（最強，無 + 也可）|

⚠️ Class B sampler 用 reject sampling（隨機抽 5 張直到符合 category）。
對極稀有 category（如 quads）可能 sample 失敗（max_attempts 後回 None）。
"""

from __future__ import annotations

import logging
import random
from collections import Counter
from dataclasses import dataclass
from typing import Protocol

from poker_equity.core.five_card_omaha_range import (
    FiveCardOmahaSampler,
    PairXxxSampler,
    RandomFiveSampler,
    TripleXxSampler,
    TwoPairsXSampler,
    TwoRanksXxxSampler,
    looks_like_5card_omaha_range,
    parse_5card_omaha_range,
)

logger = logging.getLogger(__name__)


# ----- Sampler 介面（與 5-card omaha 一致）-----


class FiveCardDrawSampler(Protocol):
    """5-card Draw range sampler。"""

    name: str

    def sample(
        self, available: list[str], rng: random.Random
    ) -> tuple[str, ...] | None:
        """從 available 抽 5 張符合 range 的卡。"""
        ...


# ----- Made-hand category samplers -----


_RANK_VALUE_HIGH = {
    "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7,
    "8": 8, "9": 9, "T": 10, "J": 11, "Q": 12, "K": 13, "A": 14,
}


def _hand_category_5(cards: list[str]) -> str:
    """5-card high hand 偵測（與 draw_5h._hand_category 同邏輯但獨立避免循環 import）。"""
    if len(cards) != 5:
        return "high_card"
    ranks = [c[0] for c in cards]
    suits = [c[1] for c in cards]
    rank_counts = Counter(ranks)
    counts = sorted(rank_counts.values(), reverse=True)
    is_flush = len(set(suits)) == 1
    rank_vals = sorted(_RANK_VALUE_HIGH[r] for r in ranks)
    is_straight = (
        len(set(rank_vals)) == 5 and rank_vals[-1] - rank_vals[0] == 4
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


# Hand category 順序（弱 → 強）
_CATEGORY_ORDER = [
    "high_card", "pair", "two_pair", "trips", "straight",
    "flush", "full_house", "quads", "straight_flush",
]


def _category_value(cat: str) -> int:
    """返回 category 在 strength 排序中的值（弱=0，straight_flush=8）。"""
    return _CATEGORY_ORDER.index(cat) if cat in _CATEGORY_ORDER else 0


@dataclass
class MadeHandPlusSampler:
    """≥ given category 的 5 張。

    用 reject sampling（隨機抽 5 直到符合）。
    對極稀有 category（quads/straight_flush）可能 max_attempts 後失敗 → None。
    """

    min_category: str  # "pair" / "two_pair" / "trips" / "straight" / "flush" / "full_house" / "quads"
    name: str = ""
    max_attempts: int = 500

    def __post_init__(self) -> None:
        """預設 name = "{category}+"。"""
        if not self.name:
            self.name = f"{self.min_category}+"

    def sample(self, available, rng):
        """Reject sample 直到 hand category ≥ min_category。"""
        if len(available) < 5:
            return None
        target_val = _category_value(self.min_category)
        for _ in range(self.max_attempts):
            cards = rng.sample(available, 5)
            cat = _hand_category_5(cards)
            if _category_value(cat) >= target_val:
                return tuple(cards)
        return None


# ----- Parser -----


# Made-hand keyword aliases
_MADE_HAND_ALIASES: dict[str, str] = {
    "pair+": "pair",
    "pair-plus": "pair",
    "2pair+": "two_pair",
    "twopair+": "two_pair",
    "two-pair+": "two_pair",
    "trips+": "trips",
    "set+": "trips",
    "straight+": "straight",
    "flush+": "flush",
    "fullhouse+": "full_house",
    "full-house+": "full_house",
    "boat+": "full_house",
    "quads+": "quads",
    "quads": "quads",
    "straight-flush+": "straight_flush",
    "sf+": "straight_flush",
}


def parse_5card_draw_range(s: str) -> FiveCardDrawSampler:
    """解析 5-card Draw range。

    優先順序：
    1. Made-hand category（pair+, trips+ 等）
    2. 共用 5-card omaha syntax（AAxxx, A2xxx 等，delegate to parse_5card_omaha_range）
    """
    if not s:
        raise ValueError("空 range")
    s_lower = s.strip().lower()

    # 1. Made-hand category
    if s_lower in _MADE_HAND_ALIASES:
        return MadeHandPlusSampler(min_category=_MADE_HAND_ALIASES[s_lower])

    # 2. Delegate to 5-card omaha syntax
    return parse_5card_omaha_range(s)


def looks_like_5card_draw_range(s: str) -> bool:
    """判斷字串是否像 5-card Draw range。"""
    if not s:
        return False
    s_lower = s.strip().lower()
    if s_lower in _MADE_HAND_ALIASES:
        return True
    return looks_like_5card_omaha_range(s)
