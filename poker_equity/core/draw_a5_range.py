"""A-5 Lowball Draw 系列（A-5 TD / SD / California Lowball）的 hand range。

A-5 lowball range：

| 寫法 | 意思 |
|---|---|
| `random` / `any` | 任何 5 張 |
| `pat-N` (5..9) | 5 張 unpaired、最高 ≤ N（A=1）|
| `pat-wheel` / `nuts` | 同 `pat-5`（A-2-3-4-5 wheel）|
| `1card-to-N` (5..8) | 4 張 unpaired ≤N + 1 張 high（>N）|
| `2card-to-N` (5..8) | 3 張 unpaired ≤N + 2 張 high（>N）|

與 2-7 lowball 主要差異：
- A 是 **low**（rank value = 1），永遠算低牌
- 順子 **無害**（不排除）
- 同花 **無害**（不排除）

例：A-5 中 23456 是 6-low（valid）、Ac2c3c4c5c 是 wheel（valid）。
"""

from __future__ import annotations

import logging
import random
from dataclasses import dataclass
from itertools import combinations
from typing import Protocol

from poker_equity.core.card import RANKS

logger = logging.getLogger(__name__)

Combo = tuple[str, ...]


# ----- Rank value -----


_RANK_VALUE_A5 = {
    "A": 1, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7,
    "8": 8, "9": 9, "T": 10, "J": 11, "Q": 12, "K": 13,
}


def _rank_value_a5(rank: str) -> int:
    """A-5 lowball rank value：A=1（最低）、K=13（最高）。"""
    return _RANK_VALUE_A5[rank]


# ----- Pat-N rank tuples -----


def _gen_pat_a5_rank_tuples(n: int) -> list[tuple[str, ...]]:
    """產生 A-5 pat-N 合法的 rank-tuple（5 張 unpaired，所有 rank ≤ N，A=1）。

    A-5 中順子 / 同花無害，所以只要 unpaired + 都 ≤N 即可。
    """
    if not (5 <= n <= 9):
        return []
    candidate = [r for r in RANKS if _rank_value_a5(r) <= n]
    return list(combinations(candidate, 5))


def _gen_xcard_to_n_a5_rank_tuples(
    x_high_count: int, n: int
) -> list[tuple[str, ...]]:
    """產生 A-5 X-card-to-N 的 rank-tuples。

    Args:
        x_high_count: 高牌（>N）數量
        n: low threshold（A=1）

    回傳：(5-x_high) 張 ≤N unpaired + x_high 張 >N（不含 A，因為 A 是 low）。
    """
    if not (5 <= n <= 8):
        return []
    if not (1 <= x_high_count <= 4):
        return []
    low_count = 5 - x_high_count
    candidate_low = [r for r in RANKS if _rank_value_a5(r) <= n]
    # A 永遠是 low，high = rank > N（不含 A）
    candidate_high = [r for r in RANKS if r != "A" and _rank_value_a5(r) > n]
    if len(candidate_low) < low_count or len(candidate_high) < x_high_count:
        return []
    valid: list[tuple[str, ...]] = []
    for low_combo in combinations(candidate_low, low_count):
        for high_combo in combinations(candidate_high, x_high_count):
            valid.append(tuple(low_combo) + tuple(high_combo))
    return valid


# ----- Sampler 介面 -----


class A5DrawSampler(Protocol):
    """A-5 Draw range sampler。"""

    name: str

    def sample(
        self, available: list[str], rng: random.Random
    ) -> Combo | None:
        """從 available cards 抽一個合法 5-card combo。"""
        ...


# ----- 實作 -----


@dataclass
class RandomA5Sampler:
    """任何 5 張。"""

    name: str = "random"

    def sample(self, available: list[str], rng: random.Random) -> Combo | None:
        """從 available 中隨機抽 5 張。"""
        if len(available) < 5:
            return None
        return tuple(rng.sample(available, 5))


@dataclass
class PatA5Sampler:
    """A-5 pat-N（5 張 unpaired ≤N）。

    threshold = 5 (wheel) / 6 / 7 / 8 / 9
    """

    threshold: int
    name: str = ""
    _rank_tuples: list[tuple[str, ...]] | None = None

    def __post_init__(self) -> None:
        """初始化 name 與 rank tuples。"""
        if not self.name:
            self.name = f"pat-{self.threshold}"
        self._rank_tuples = _gen_pat_a5_rank_tuples(self.threshold)

    def sample(self, available: list[str], rng: random.Random) -> Combo | None:
        """從 available 中抽一個 pat-N hand（任意 suit 配色）。"""
        if not self._rank_tuples:
            return None
        for _ in range(80):
            ranks = rng.choice(self._rank_tuples)
            chosen: list[str] = []
            ok = True
            for r in ranks:
                pool = [c for c in available if c[0] == r and c not in chosen]
                if not pool:
                    ok = False
                    break
                chosen.append(rng.choice(pool))
            if ok:
                return tuple(chosen)
        return None


@dataclass
class XCardToNA5Sampler:
    """A-5 X-card-to-N draw（X = high cards 數，N = low threshold）。

    例：1card-to-5 = 4 張 ≤5 unpaired（必含 A-5 的子集）+ 1 張 ≥6。
    """

    x: int  # high cards 數
    n: int  # low threshold
    name: str = ""
    _rank_tuples: list[tuple[str, ...]] | None = None

    def __post_init__(self) -> None:
        """初始化 name 與 rank tuples。"""
        if not self.name:
            self.name = f"{self.x}card-to-{self.n}"
        self._rank_tuples = _gen_xcard_to_n_a5_rank_tuples(self.x, self.n)

    def sample(self, available: list[str], rng: random.Random) -> Combo | None:
        """從 available 中抽一個 X-card-to-N hand。"""
        if not self._rank_tuples:
            return None
        for _ in range(80):
            ranks = rng.choice(self._rank_tuples)
            chosen: list[str] = []
            ok = True
            for r in ranks:
                pool = [c for c in available if c[0] == r and c not in chosen]
                if not pool:
                    ok = False
                    break
                chosen.append(rng.choice(pool))
            if ok:
                return tuple(chosen)
        return None


@dataclass
class A5SpecificCombo:
    """具體 5 張 combo。"""

    cards: tuple[str, str, str, str, str]
    name: str = ""

    def __post_init__(self) -> None:
        """初始化 name。"""
        if not self.name:
            self.name = "".join(self.cards)

    def sample(self, available: list[str], rng: random.Random) -> Combo | None:
        """檢查指定的 5 張是否都還在 available 中。"""
        for c in self.cards:
            if c not in available:
                return None
        return self.cards


# ----- Parser -----


def parse_a5_range(s: str) -> A5DrawSampler:
    """解析 A-5 Draw range 字串。

    Args:
        s: range 字串（如 "pat-5"、"pat-wheel"、"1card-to-7"）。

    Returns:
        對應的 A5DrawSampler。

    Raises:
        ValueError: 字串無法解析或超範圍。
    """
    if not s:
        raise ValueError("空 range")
    s_clean = s.strip().lower()

    if s_clean in ("random", "any"):
        return RandomA5Sampler()

    # alias
    if s_clean in ("pat-wheel", "nuts", "wheel"):
        return PatA5Sampler(5)
    if s_clean == "pat":
        return PatA5Sampler(8)  # 標準 A-5 強牌上限

    # pat-N
    if s_clean.startswith("pat-"):
        try:
            n = int(s_clean[4:])
        except ValueError as e:
            raise ValueError(f"pat-N 中 N 必須是數字：'{s}'") from e
        if not (5 <= n <= 9):
            raise ValueError(f"a5 pat-{n} 超範圍（5-9）")
        return PatA5Sampler(n)

    # Xcard-to-N
    if "card-to-" in s_clean:
        try:
            x_part, n_part = s_clean.split("card-to-")
            x = int(x_part)
            n = int(n_part)
        except ValueError as e:
            raise ValueError(f"格式錯：'{s}'，預期 'Xcard-to-N'") from e
        if not (1 <= x <= 4):
            raise ValueError(f"X 必須 1-4：'{s}'")
        if not (5 <= n <= 8):
            raise ValueError(f"a5 Xcard-to-{n} 超範圍（5-8）")
        return XCardToNA5Sampler(x, n)

    raise ValueError(
        f"無法解析 A-5 range：'{s}'（支援 random / pat-N / Xcard-to-N / pat-wheel / nuts）"
    )


def looks_like_a5_range(s: str) -> bool:
    """判斷字串是否像 A-5 Draw range（區別於具體手牌或未知）。"""
    if not s:
        return False
    s_lower = s.lower()
    if s_lower in ("random", "any", "pat-wheel", "nuts", "wheel", "pat"):
        return True
    if s_lower.startswith("pat-"):
        return True
    if "card-to-" in s_lower:
        return True
    return False
