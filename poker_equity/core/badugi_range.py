"""Badugi 家族（Badugi / Badacey / Badeucey）的 hand range sampler。

Badugi 4 張：
| 寫法 | 意思 |
|---|---|
| `random` | 任何 4 張 |
| `pat-N` (4..13) | 4-card Badugi，最高 rank ≤ N（A=1）|
| `pat` | 同 `pat-9`（rough Badugi 上限）|
| `nuts` | 同 `pat-4`（A-2-3-4 rainbow）|

Badacey 5 張：
| 寫法 | 意思 |
|---|---|
| `random` | 任何 5 張 |
| `pat-N` (5..9) | 5 張 unpaired ≤N（A-5 lowball pat）+ 4-card Badugi |
| `pat-wheel` | 同 `pat-5`（A-2-3-4-5 wheel + Badugi）|

Badeucey 5 張：
| 寫法 | 意思 |
|---|---|
| `random` | 任何 5 張 |
| `pat-N` (7..9) | 5 張 unpaired ≤N、無順無同花（2-7 lowball pat）+ 4-card Badugi |

A 在所有 Badugi side 視為 low（PokerKit 預設）。
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Protocol

from poker_equity.core.card import RANKS

# ---- Constants ----

_RANK_VALUE_LOW = {
    "A": 1, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7,
    "8": 8, "9": 9, "T": 10, "J": 11, "Q": 12, "K": 13,
}
_RANK_VALUE_HIGH_A = {
    "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7,
    "8": 8, "9": 9, "T": 10, "J": 11, "Q": 12, "K": 13, "A": 14,
}


# ---- Sampler 介面 ----


class BadugiFamilySampler(Protocol):
    """Badugi 系列 range sampler。"""

    name: str
    needed: int  # 抽幾張（4 for Badugi, 5 for Badacey/Badeucey）

    def sample(self, available: list[str], rng: random.Random) -> tuple[str, ...] | None:
        """從 available 抽符合 range 的牌組。"""
        ...


# ---- Badugi (4 張) ----


@dataclass
class RandomBadugiSampler:
    """任何 4 張。"""

    name: str = "random"
    needed: int = 4

    def sample(self, available, rng):
        if len(available) < 4:
            return None
        return tuple(rng.sample(available, 4))


@dataclass
class PatBadugiSampler:
    """4-card Badugi 最高 rank ≤ threshold（A=1）。

    e.g., pat-4 = A-2-3-4 (nuts), pat-9 = rough Badugi。
    """

    threshold: int  # 4..13
    name: str = ""
    needed: int = 4

    def __post_init__(self):
        if not self.name:
            self.name = f"pat-{self.threshold}"

    def sample(self, available, rng):
        if not (4 <= self.threshold <= 13):
            return None
        valid_ranks = [r for r in RANKS if _RANK_VALUE_LOW[r] <= self.threshold]
        if len(valid_ranks) < 4:
            return None
        for _ in range(80):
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
            if ok:
                return tuple(cards)
        return None


# ---- Badacey (5 張) ----


@dataclass
class RandomBadaceySampler:
    name: str = "random"
    needed: int = 5

    def sample(self, available, rng):
        if len(available) < 5:
            return None
        return tuple(rng.sample(available, 5))


@dataclass
class PatBadaceySampler:
    """Badacey 5 張：unpaired ≤N（A-5 hi side qualified）+ 內含 4-card Badugi。

    threshold = 5 (wheel) / 6 (6-low) / 7 / 8 / 9
    """

    threshold: int
    name: str = ""
    needed: int = 5

    def __post_init__(self):
        if not self.name:
            self.name = f"pat-{self.threshold}"

    def sample(self, available, rng):
        if not (5 <= self.threshold <= 9):
            return None
        valid_ranks = [r for r in RANKS if _RANK_VALUE_LOW[r] <= self.threshold]
        if len(valid_ranks) < 5:
            return None
        for _ in range(100):
            chosen_ranks = rng.sample(valid_ranks, 5)
            cards: list[str] = []
            ok = True
            used_suits: set[str] = set()
            # 先給前 4 張 rainbow（保證 4-card Badugi）
            for r in chosen_ranks[:4]:
                pool = [c for c in available if c[0] == r and c[1] not in used_suits]
                if not pool:
                    ok = False
                    break
                picked = rng.choice(pool)
                cards.append(picked)
                used_suits.add(picked[1])
            if not ok:
                continue
            # 第 5 張任意 suit（不同 rank）
            r5 = chosen_ranks[4]
            pool5 = [c for c in available if c[0] == r5 and c not in cards]
            if not pool5:
                continue
            cards.append(rng.choice(pool5))
            return tuple(cards)
        return None


# ---- Badeucey (5 張) ----


@dataclass
class RandomBadeuceySampler:
    name: str = "random"
    needed: int = 5

    def sample(self, available, rng):
        if len(available) < 5:
            return None
        return tuple(rng.sample(available, 5))


@dataclass
class PatBadeuceySampler:
    """Badeucey 5 張：2-7 lowball pat（unpaired ≤N、無順無同花、A 為 high）+ 4-card Badugi。

    threshold = 7 (Number One) / 8 / 9
    """

    threshold: int
    name: str = ""
    needed: int = 5

    def __post_init__(self):
        if not self.name:
            self.name = f"pat-{self.threshold}"

    def sample(self, available, rng):
        if not (7 <= self.threshold <= 9):
            return None
        # 2-7 lowball ranks 不含 A（A 是 high → 不可作 low）
        valid_ranks = [
            r for r in RANKS
            if r != "A" and _RANK_VALUE_HIGH_A[r] <= self.threshold
        ]
        if len(valid_ranks) < 5:
            return None
        for _ in range(150):
            chosen_ranks = rng.sample(valid_ranks, 5)
            # 排除順子（5 連 rank）
            vals = sorted(_RANK_VALUE_HIGH_A[r] for r in chosen_ranks)
            if vals[-1] - vals[0] == 4 and len(set(vals)) == 5:
                continue  # straight
            # 配花：4 張 rainbow + 第 5 張 suit 不能與所有同（避全同花）
            cards: list[str] = []
            ok = True
            used_suits: set[str] = set()
            for r in chosen_ranks[:4]:
                pool = [c for c in available if c[0] == r and c[1] not in used_suits]
                if not pool:
                    ok = False
                    break
                picked = rng.choice(pool)
                cards.append(picked)
                used_suits.add(picked[1])
            if not ok:
                continue
            r5 = chosen_ranks[4]
            # 第 5 張任意 suit（但避免全 5 張同花 → 5th suit 不能與前 4 張全相同）
            pool5 = [c for c in available if c[0] == r5 and c not in cards]
            if not pool5:
                continue
            picked5 = rng.choice(pool5)
            cards.append(picked5)
            # 排除全 5 同花
            if len(set(c[1] for c in cards)) == 1:
                continue
            return tuple(cards)
        return None


# ---- Parser ----


def parse_badugi_range(s: str, game: str) -> BadugiFamilySampler:
    """解析 Badugi 系列 range。

    Args:
        s: range 字串。
        game: 'badugi' / 'badacey' / 'badeucey'
    """
    s_lower = s.strip().lower()

    if s_lower in ("random", "any"):
        if game == "badugi":
            return RandomBadugiSampler()
        if game == "badacey":
            return RandomBadaceySampler()
        if game == "badeucey":
            return RandomBadeuceySampler()
        raise ValueError(f"未知 game：{game}")

    # alias
    if s_lower == "nuts" and game == "badugi":
        return PatBadugiSampler(4)
    if s_lower == "pat-wheel" and game == "badacey":
        return PatBadaceySampler(5)
    if s_lower == "pat" and game == "badugi":
        return PatBadugiSampler(9)

    if s_lower.startswith("pat-"):
        try:
            n = int(s_lower[4:])
        except ValueError:
            raise ValueError(f"pat-N 中 N 必須是數字：'{s}'")
        if game == "badugi":
            if not (4 <= n <= 13):
                raise ValueError(f"badugi pat-{n} 超範圍（4-13）")
            return PatBadugiSampler(n)
        if game == "badacey":
            if not (5 <= n <= 9):
                raise ValueError(f"badacey pat-{n} 超範圍（5-9）")
            return PatBadaceySampler(n)
        if game == "badeucey":
            if not (7 <= n <= 9):
                raise ValueError(f"badeucey pat-{n} 超範圍（7-9）")
            return PatBadeuceySampler(n)

    raise ValueError(f"無法解析 {game} range：'{s}'")


def looks_like_badugi_range(s: str) -> bool:
    """判斷字串是否像 Badugi 系列 range。"""
    if not s:
        return False
    s_lower = s.lower()
    if s_lower in ("random", "any", "nuts", "pat-wheel", "pat"):
        return True
    if s_lower.startswith("pat-"):
        return True
    return False
