"""PLO / LO8 用的 4-card hand range（簡化版）。

⚠️ 5-Card Omaha (PLO5 / Big O / Courchevel) 用 `five_card_omaha_range.py`，不是這個。

PLO 沒有 Hold'em 那種精確的 PokerStove range 語法，所以這裡支援
**最常用的幾種「條件式 range」**：

| 寫法 | 意思 | 例 |
|---|---|---|
| `random` / `any` | 任何 4 張 | - |
| `AAxx` | 含一對 A | AA**, AAJ7, AAQ2 等 |
| `KKxx` / `QQxx` / ... | 含某對 | |
| `AKxx` | 含 A 與 K（任意花色）| - |
| `A2xx` (LO8 用) | 含 A 與 2 | LO8 nut low draw |
| `AAKKds` | AA + KK 雙同花 | premium PLO |
| `AAds` | AA 含同花 ace | - |
| `AsAhKsKh` | 具體 combo | 1 個 |

實作方式：每個 range 是一個 **sampler function**，每 trial 隨機抽一個合法 combo。
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Callable, Protocol

from poker_equity.core.card import RANKS

Combo = tuple[str, str, str, str]


class PLOSampler(Protocol):
    """4-card range sampler 介面。"""

    name: str

    def sample(self, available: list[str], rng: random.Random) -> Combo | None:
        """從 available cards 中抽一個合法 4-card combo，無法時回傳 None。"""
        ...


# ----- 各種 sampler -----


@dataclass
class RandomSampler:
    """任何 4 張。"""

    name: str = "random"

    def sample(self, available: list[str], rng: random.Random) -> Combo | None:
        if len(available) < 4:
            return None
        return tuple(rng.sample(available, 4))


@dataclass
class PairXXSampler:
    """含某 pair（如 AAxx），其他 2 張任意。"""

    pair_rank: str
    name: str = ""

    def __post_init__(self):
        if not self.name:
            self.name = f"{self.pair_rank}{self.pair_rank}xx"

    def sample(self, available: list[str], rng: random.Random) -> Combo | None:
        pair_cards = [c for c in available if c[0] == self.pair_rank]
        if len(pair_cards) < 2:
            return None
        pair = rng.sample(pair_cards, 2)
        rest_pool = [c for c in available if c not in pair]
        if len(rest_pool) < 2:
            return None
        rest = rng.sample(rest_pool, 2)
        return tuple(pair + rest)


@dataclass
class TwoRanksXXSampler:
    """含兩個特定 rank（如 AKxx, A2xx），其他 2 張任意。"""

    rank1: str
    rank2: str
    name: str = ""

    def __post_init__(self):
        if not self.name:
            self.name = f"{self.rank1}{self.rank2}xx"

    def sample(self, available: list[str], rng: random.Random) -> Combo | None:
        r1_cards = [c for c in available if c[0] == self.rank1]
        r2_cards = [c for c in available if c[0] == self.rank2]
        if not r1_cards or not r2_cards:
            return None
        c1 = rng.choice(r1_cards)
        c2 = rng.choice([c for c in r2_cards if c != c1])
        if c2 is None:
            return None
        rest_pool = [c for c in available if c not in (c1, c2)]
        if len(rest_pool) < 2:
            return None
        rest = rng.sample(rest_pool, 2)
        return tuple([c1, c2] + rest)


@dataclass
class AADoubleSuited:
    """AAxx double-suited：AA + 兩張同花的 X、且 X 與 A 對應同花。

    例：AsAh-KsKh、AsAd-QsQd
    P1 sampler 限制：兩張 A 各對應一個同花的 X（X 任意 rank）。
    """

    name: str = "AAds"

    def sample(self, available: list[str], rng: random.Random) -> Combo | None:
        aces = [c for c in available if c[0] == "A"]
        if len(aces) < 2:
            return None
        # 嘗試多次找出 valid AA + 雙同花
        for _ in range(50):
            pair = rng.sample(aces, 2)
            suit1, suit2 = pair[0][1], pair[1][1]
            if suit1 == suit2:
                continue
            # 找兩張：一個 suit1（非 A）、一個 suit2（非 A）
            pool_s1 = [
                c for c in available if c[1] == suit1 and c[0] != "A" and c not in pair
            ]
            pool_s2 = [
                c for c in available if c[1] == suit2 and c[0] != "A" and c not in pair
            ]
            if not pool_s1 or not pool_s2:
                continue
            x1 = rng.choice(pool_s1)
            x2 = rng.choice([c for c in pool_s2 if c != x1])
            if not x2:
                continue
            return tuple(pair + [x1, x2])
        return None


@dataclass
class AAKKDoubleSuited:
    """AAKKds：AA + KK 雙同花。

    例：AsAh-KsKh
    P1 sampler 限制：兩張 A 雙花、兩張 K 對應 A 的同花。
    """

    name: str = "AAKKds"

    def sample(self, available: list[str], rng: random.Random) -> Combo | None:
        aces = [c for c in available if c[0] == "A"]
        kings = [c for c in available if c[0] == "K"]
        if len(aces) < 2 or len(kings) < 2:
            return None
        for _ in range(50):
            apair = rng.sample(aces, 2)
            suit1, suit2 = apair[0][1], apair[1][1]
            if suit1 == suit2:
                continue
            k1 = next((c for c in kings if c[1] == suit1), None)
            k2 = next((c for c in kings if c[1] == suit2), None)
            if not k1 or not k2:
                continue
            return tuple(apair + [k1, k2])
        return None


@dataclass
class SpecificCombo:
    """具體 4 張 combo（如 AsAhKsKh）。"""

    cards: tuple[str, str, str, str]
    name: str = ""

    def __post_init__(self):
        if not self.name:
            self.name = "".join(self.cards)

    def sample(self, available: list[str], rng: random.Random) -> Combo | None:
        for c in self.cards:
            if c not in available:
                return None
        return self.cards


# ----- Parser -----


def parse_plo_range(s: str) -> PLOSampler:
    """解析 PLO range 字串。

    Args:
        s: range 字串。

    Returns:
        PLOSampler instance。

    Raises:
        ValueError: 無法解析。
    """
    if not s:
        raise ValueError("空 range")
    s_clean = s.strip()
    s_lower = s_clean.lower()

    if s_lower in ("random", "any"):
        return RandomSampler()

    # AAKKds（雙 pair 雙同花）
    if s_lower == "aakkds":
        return AAKKDoubleSuited()

    # AAds（pair + 雙同花 X）
    if s_lower == "aads":
        return AADoubleSuited()

    # PairPair like 'AAKK' = 兩個 pair（不限 ds，更廣）
    if (
        len(s_clean) == 4
        and s_clean[0] == s_clean[1]
        and s_clean[2] == s_clean[3]
        and s_clean[0] in RANKS
        and s_clean[2] in RANKS
        and s_clean[0] != s_clean[2]
    ):
        return TwoPairsSampler(s_clean[0], s_clean[2])

    # XXxx（如 AAxx、KKxx）
    if len(s_clean) == 4 and s_clean[2:] == "xx" and s_clean[0] == s_clean[1]:
        if s_clean[0] not in RANKS:
            raise ValueError(f"無效 rank：{s_clean[0]}")
        return PairXXSampler(s_clean[0])

    # XYxx（如 AKxx、A2xx）
    if len(s_clean) == 4 and s_clean[2:] == "xx" and s_clean[0] != s_clean[1]:
        if s_clean[0] not in RANKS or s_clean[1] not in RANKS:
            raise ValueError(f"無效 rank：{s_clean[:2]}")
        return TwoRanksXXSampler(s_clean[0], s_clean[1])

    # 8-char specific combo（如 AsAhKsKh）
    if len(s_clean) == 8:
        from poker_equity.core.card import parse_hand

        cards = parse_hand(s_clean)
        if len(cards) == 4:
            return SpecificCombo(tuple(cards))

    raise ValueError(
        f"無法解析 PLO range：'{s}'（支援 random / AAxx / AKxx / A2xx / AAKK / AAds / AAKKds / 具體 8 字符 combo）"
    )


@dataclass
class TwoPairsSampler:
    """兩個 pair（如 AAKK），不限同花。"""

    rank1: str
    rank2: str
    name: str = ""

    def __post_init__(self):
        if not self.name:
            self.name = f"{self.rank1}{self.rank1}{self.rank2}{self.rank2}"

    def sample(self, available: list[str], rng: random.Random) -> Combo | None:
        r1_cards = [c for c in available if c[0] == self.rank1]
        r2_cards = [c for c in available if c[0] == self.rank2]
        if len(r1_cards) < 2 or len(r2_cards) < 2:
            return None
        pair1 = rng.sample(r1_cards, 2)
        pair2 = rng.sample(r2_cards, 2)
        return tuple(pair1 + pair2)


def looks_like_plo_range(s: str) -> bool:
    """簡單判斷字串是否像 PLO range。"""
    if not s:
        return False
    s_lower = s.lower()
    if s_lower in ("random", "any", "aads", "aakkds"):
        return True
    if s.endswith("xx") and len(s) == 4:
        return True
    # AAKK 雙 pair（4 字元，皆 rank、且 [0]==[1] && [2]==[3]）
    if (
        len(s) == 4
        and s[0] in RANKS
        and s[2] in RANKS
        and s[0] == s[1]
        and s[2] == s[3]
    ):
        return True
    return False
