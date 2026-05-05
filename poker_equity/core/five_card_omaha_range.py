"""5-card Omaha 變體（PLO5 / Big O / Courchevel / Courchevel8）的 hand range。

⚠️ 命名澄清：
- PLO5 = 5-Card PLO hi-only
- Big O = 5-Card PLO Hi-Lo 8/B split（業界標準定義）

仿 PLO 4-card range syntax 但擴展到 5 張底牌。

| 寫法 | 意思 |
|---|---|
| `random` / `any` | 任何 5 張 |
| `AAxxx` | 含 AA + 3 張任意 |
| `KKxxx` / `QQxxx` / ... | 含某對 + 3 張任意 |
| `A2xxx` / `AKxxx` | 含 A2（或 AK 等任二 rank）+ 3 張任意 |
| `AAAxx` | 含 trip A + 2 張任意 |
| `AAKKx` | 含 AA + KK + 1 張任意（雙對）|
| `AAKKxx` | 5-card with AA + KK + 1 任意（同 AAKKx）|

⚠️ 與 PLO 4-card 區分：
- PLO 4-card 用 `AAxx`（4 char），5-card 用 `AAxxx`（5 char）
- Parser 嚴格依 length 區分

第一版**不支援 ds (double-suited)**（5-card 中花色組合多樣，留 v0.4.x 設計）。
"""

from __future__ import annotations

import logging
import random
from dataclasses import dataclass
from typing import Protocol

from poker_equity.core.card import RANKS

logger = logging.getLogger(__name__)

Combo5 = tuple[str, str, str, str, str]


# ----- Sampler 介面 -----


class FiveCardOmahaSampler(Protocol):
    """5-card Omaha range sampler。"""

    name: str

    def sample(
        self, available: list[str], rng: random.Random
    ) -> tuple[str, ...] | None:
        """從 available 抽符合 range 的 5 張。"""
        ...


# ----- 實作 -----


@dataclass
class RandomFiveSampler:
    """任何 5 張。"""

    name: str = "random"

    def sample(self, available, rng):
        """從 available 抽 5 張。"""
        if len(available) < 5:
            return None
        return tuple(rng.sample(available, 5))


@dataclass
class PairXxxSampler:
    """AAxxx / KKxxx / QQxxx 等：含某對 + 3 張任意。"""

    pair_rank: str  # "A" / "K" / ...
    name: str = ""

    def __post_init__(self) -> None:
        """預設 name = "AAxxx"。"""
        if not self.name:
            self.name = f"{self.pair_rank}{self.pair_rank}xxx"

    def sample(self, available, rng):
        """抽 2 張對 + 3 張任意。"""
        pair_pool = [c for c in available if c[0] == self.pair_rank]
        if len(pair_pool) < 2:
            return None
        pair_cards = rng.sample(pair_pool, 2)
        remaining = [c for c in available if c not in pair_cards]
        if len(remaining) < 3:
            return None
        rest = rng.sample(remaining, 3)
        return tuple(pair_cards + rest)


@dataclass
class TwoRanksXxxSampler:
    """A2xxx / AKxxx 等：含 2 張不同 rank + 3 張任意。"""

    rank1: str
    rank2: str
    name: str = ""

    def __post_init__(self) -> None:
        """預設 name = "A2xxx"。"""
        if not self.name:
            self.name = f"{self.rank1}{self.rank2}xxx"

    def sample(self, available, rng):
        """抽 1 張 rank1 + 1 張 rank2 + 3 張任意。"""
        r1_pool = [c for c in available if c[0] == self.rank1]
        if not r1_pool:
            return None
        c1 = rng.choice(r1_pool)
        r2_pool = [c for c in available if c[0] == self.rank2 and c != c1]
        if not r2_pool:
            return None
        c2 = rng.choice(r2_pool)
        remaining = [c for c in available if c != c1 and c != c2]
        if len(remaining) < 3:
            return None
        rest = rng.sample(remaining, 3)
        return tuple([c1, c2] + rest)


@dataclass
class TripleXxSampler:
    """AAAxx / KKKxx 等：含 trip rank + 2 張任意。"""

    rank: str
    name: str = ""

    def __post_init__(self) -> None:
        """預設 name = "AAAxx"。"""
        if not self.name:
            self.name = f"{self.rank}{self.rank}{self.rank}xx"

    def sample(self, available, rng):
        """抽 3 張 rank + 2 張任意。"""
        pool = [c for c in available if c[0] == self.rank]
        if len(pool) < 3:
            return None
        triples = rng.sample(pool, 3)
        remaining = [c for c in available if c not in triples]
        if len(remaining) < 2:
            return None
        rest = rng.sample(remaining, 2)
        return tuple(triples + rest)


@dataclass
class TwoPairsXSampler:
    """AAKKx / AAQQx 等：含兩個對子 + 1 張任意。"""

    rank1: str  # 大對
    rank2: str  # 小對
    name: str = ""

    def __post_init__(self) -> None:
        """預設 name = "AAKKx"。"""
        if not self.name:
            self.name = f"{self.rank1}{self.rank1}{self.rank2}{self.rank2}x"

    def sample(self, available, rng):
        """抽 2 張 rank1 + 2 張 rank2 + 1 張任意。"""
        r1_pool = [c for c in available if c[0] == self.rank1]
        if len(r1_pool) < 2:
            return None
        c12 = rng.sample(r1_pool, 2)
        r2_pool = [c for c in available if c[0] == self.rank2 and c not in c12]
        if len(r2_pool) < 2:
            return None
        c34 = rng.sample(r2_pool, 2)
        remaining = [c for c in available if c not in c12 and c not in c34]
        if not remaining:
            return None
        c5 = rng.choice(remaining)
        return tuple(c12 + c34 + [c5])


# ----- Parser -----


def _is_valid_rank(r: str) -> bool:
    """檢查單字元是否為合法 rank。"""
    return r.upper() in RANKS


def parse_5card_omaha_range(s: str) -> FiveCardOmahaSampler:
    """解析 5-card Omaha range 字串。

    Args:
        s: range 字串（如 "AAxxx"、"A2xxx"、"AAAxx"、"AAKKx"）。

    Returns:
        對應 sampler。

    Raises:
        ValueError: 無法解析。
    """
    if not s:
        raise ValueError("空 range")
    s_clean = s.strip()
    s_lower = s_clean.lower()

    if s_lower in ("random", "any"):
        return RandomFiveSampler()

    # AAKKx (5 chars: pair + pair + x)
    if (
        len(s_clean) == 5
        and s_clean[0] == s_clean[1]
        and s_clean[2] == s_clean[3]
        and s_clean[4].lower() == "x"
        and _is_valid_rank(s_clean[0])
        and _is_valid_rank(s_clean[2])
        and s_clean[0].upper() != s_clean[2].upper()
    ):
        return TwoPairsXSampler(
            rank1=s_clean[0].upper(),
            rank2=s_clean[2].upper(),
        )

    # AAAxx (5 chars: triple + xx)
    if (
        len(s_clean) == 5
        and s_clean[0] == s_clean[1] == s_clean[2]
        and s_clean[3:5].lower() == "xx"
        and _is_valid_rank(s_clean[0])
    ):
        return TripleXxSampler(rank=s_clean[0].upper())

    # AAxxx (5 chars: pair + xxx)
    if (
        len(s_clean) == 5
        and s_clean[0] == s_clean[1]
        and s_clean[2:5].lower() == "xxx"
        and _is_valid_rank(s_clean[0])
    ):
        return PairXxxSampler(pair_rank=s_clean[0].upper())

    # A2xxx / AKxxx (5 chars: 2 ranks + xxx)
    if (
        len(s_clean) == 5
        and s_clean[2:5].lower() == "xxx"
        and _is_valid_rank(s_clean[0])
        and _is_valid_rank(s_clean[1])
        and s_clean[0].upper() != s_clean[1].upper()
    ):
        return TwoRanksXxxSampler(
            rank1=s_clean[0].upper(),
            rank2=s_clean[1].upper(),
        )

    raise ValueError(
        f"無法解析 5-card Omaha range：'{s}'"
        f"（支援 random / AAxxx / A2xxx / AAAxx / AAKKx）"
    )


def looks_like_5card_omaha_range(s: str) -> bool:
    """判斷字串是否像 5-card Omaha range（區別於具體手牌或未知）。

    嚴格 length=5 且含 'x'/'X'，且 leading char 為合法 rank。
    """
    if not s:
        return False
    s_clean = s.strip()
    s_lower = s_clean.lower()
    if s_lower in ("random", "any"):
        return True
    # 只接受長度 5 且含 'x'（避免與具體 5-card hand 如 "AsKsQsJsTs"=10 chars 混淆）
    if len(s_clean) == 5 and ("x" in s_lower) and _is_valid_rank(s_clean[0]):
        return True
    return False
