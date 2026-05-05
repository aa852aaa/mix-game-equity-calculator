"""Drawmaha Badugi 變體（hand_side='badugi'）的 hand range。

Drawmaha Badugi 規則：5 張底牌，hand side 評估時取 best 4-card Badugi 子集。
Range syntax 描述「5 張底牌中的 4-card Badugi 強度」。

| 寫法 | 意思 |
|---|---|
| `random` / `any` | 任何 5 張 |
| `pat-N` (4..13) | 5 張底，含 N-low 4-card Badugi（最高 rank ≤ N，A=1）|
| `pat-wheel` / `nuts` | 同 `pat-4`（A-2-3-4 rainbow，Badugi 完美牌）|
| `pat` | 同 `pat-9`（rough Badugi 上限）|

⚠️ 與 Badugi family（badugi/badacey/badeucey）的 range 區分：
- Badugi family 既有 range 給 4 張底（pure badugi）或 5 張底（badacey/badeucey 帶 27/A-5 split）
- Drawmaha Badugi 只看 5 張底中 4-card Badugi，第 5 張任意（不影響 Badugi 評估）
"""

from __future__ import annotations

import logging
import random
from dataclasses import dataclass
from typing import Protocol

from poker_equity.core.card import RANKS

logger = logging.getLogger(__name__)


# ----- Constants -----


_RANK_VALUE_LOW = {
    "A": 1, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7,
    "8": 8, "9": 9, "T": 10, "J": 11, "Q": 12, "K": 13,
}


# ----- Sampler 介面 -----


class DrawmahaBadugiSampler(Protocol):
    """Drawmaha Badugi range sampler。"""

    name: str

    def sample(
        self, available: list[str], rng: random.Random
    ) -> tuple[str, ...] | None:
        """從 available 抽 5 張符合 range 的卡。"""
        ...


# ----- 實作 -----


@dataclass
class RandomBadugiHoleSampler:
    """任何 5 張。"""

    name: str = "random"

    def sample(self, available, rng):
        """從 available 抽 5 張。"""
        if len(available) < 5:
            return None
        return tuple(rng.sample(available, 5))


@dataclass
class PatBadugiHoleSampler:
    """5 張底牌，含 N-low 4-card Badugi。

    threshold: 4..13（4=nuts A234 rainbow）

    抽法：
    1. 從 ≤ threshold 的 ranks 中選 4 個不同 rank
    2. 各分配不同 suit（rainbow Badugi）
    3. 第 5 張從 available 中任意挑（不重複，suit/rank 不限）
    """

    threshold: int
    name: str = ""

    def __post_init__(self) -> None:
        """預設 name = "pat-N"。"""
        if not self.name:
            self.name = f"pat-{self.threshold}"

    def sample(self, available, rng):
        """抽符合 pat-N 的 5 張底。"""
        if not (4 <= self.threshold <= 13):
            return None
        valid_ranks = [r for r in RANKS if _RANK_VALUE_LOW[r] <= self.threshold]
        if len(valid_ranks) < 4:
            return None

        for _ in range(80):
            # Step 1: 抽 4 張 rainbow Badugi
            chosen_ranks = rng.sample(valid_ranks, 4)
            cards: list[str] = []
            used_suits: set[str] = set()
            ok = True
            for r in chosen_ranks:
                pool = [c for c in available if c[0] == r and c[1] not in used_suits]
                if not pool:
                    ok = False
                    break
                picked = rng.choice(pool)
                cards.append(picked)
                used_suits.add(picked[1])
            if not ok:
                continue

            # Step 2: 第 5 張任意（不在 already_chosen）
            remaining = [c for c in available if c not in cards]
            if not remaining:
                continue
            cards.append(rng.choice(remaining))
            return tuple(cards)
        return None


# ----- Parser -----


def parse_drawmaha_badugi_range(s: str) -> DrawmahaBadugiSampler:
    """解析 Drawmaha Badugi range 字串。

    Args:
        s: range 字串（如 "pat-5"、"pat-wheel"、"nuts"、"random"）。

    Returns:
        對應 sampler。

    Raises:
        ValueError: 無法解析。
    """
    if not s:
        raise ValueError("空 range")
    s_lower = s.strip().lower()

    if s_lower in ("random", "any"):
        return RandomBadugiHoleSampler()

    # alias
    if s_lower in ("nuts", "pat-wheel", "wheel"):
        return PatBadugiHoleSampler(threshold=4)
    if s_lower == "pat":
        return PatBadugiHoleSampler(threshold=9)

    # pat-N
    if s_lower.startswith("pat-"):
        try:
            n = int(s_lower[4:])
        except ValueError as e:
            raise ValueError(f"pat-N 中 N 必須是數字：'{s}'") from e
        if not (4 <= n <= 13):
            raise ValueError(f"drawmaha badugi pat-{n} 超範圍（4-13）")
        return PatBadugiHoleSampler(threshold=n)

    raise ValueError(
        f"無法解析 Drawmaha Badugi range：'{s}'"
        f"（支援 random / pat-N (4-13) / nuts / pat-wheel / pat）"
    )


def looks_like_drawmaha_badugi_range(s: str) -> bool:
    """判斷字串是否像 Drawmaha Badugi range。"""
    if not s:
        return False
    s_lower = s.strip().lower()
    if s_lower in ("random", "any", "nuts", "wheel", "pat-wheel", "pat"):
        return True
    if s_lower.startswith("pat-"):
        return True
    return False
