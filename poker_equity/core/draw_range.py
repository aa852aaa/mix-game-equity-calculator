"""Draw 系列（2-7 TD / SD）的 hand range。

Draw range 用「made-hand category」：

| 寫法 | 意思 |
|---|---|
| `random` / `any` | 任何 5 張（同 `xxxxxxxxxx`）|
| `pat-7` | 已成 7-low（5 張 unpaired ≤7、無順無同花、最高 = 7）|
| `pat-8` | 已成 8-low（最高 = 8）|
| `pat-9` | 已成 9-low（最高 = 9）|
| `1card-to-7` | 4 張 unpaired ≤7（無順子潛能）+ 1 張 high |
| `1card-to-8` | 4 張 unpaired ≤8（無順）+ 1 張 high |
| `2card-to-7` | 3 張 unpaired ≤7（無順）+ 2 張 high |

注意：2-7 lowball 中 **A 是 high**，不是 low。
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


def _rank_value_27(rank: str) -> int:
    """2-7 lowball rank value：2=2、9=9、T=10、J=11、Q=12、K=13、A=14（high）。"""
    order = {
        "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7,
        "8": 8, "9": 9, "T": 10, "J": 11, "Q": 12, "K": 13, "A": 14,
    }
    return order[rank]


def _is_pat_n(cards: list[str], n: int) -> bool:
    """檢查 5 張是否為 pat-N（5 張 unpaired ≤N、最高 = N、無順無同花）。"""
    if len(cards) != 5:
        return False
    ranks = [c[0] for c in cards]
    suits = [c[1] for c in cards]
    if len(set(ranks)) != 5:  # 有 pair
        return False
    vals = [_rank_value_27(r) for r in ranks]
    if max(vals) != n:
        return False
    if max(vals) > n:  # 有 > n 的牌
        return False
    if len(set(suits)) == 1:  # 同花
        return False
    sorted_vals = sorted(vals)
    if sorted_vals[-1] - sorted_vals[0] == 4 and len(set(sorted_vals)) == 5:
        return False  # 順子
    return True


def _gen_pat_n_rank_tuples(n: int) -> list[tuple[str, ...]]:
    """產生所有 pat-N 合法的 rank-tuple（不含 suits）。"""
    if n < 5 or n > 13:
        return []
    n_rank_str = {2: "2", 3: "3", 4: "4", 5: "5", 6: "6", 7: "7",
                  8: "8", 9: "9", 10: "T", 11: "J", 12: "Q", 13: "K"}
    if n not in n_rank_str:
        return []
    target_rank = n_rank_str[n]
    # 候選 rank：≤ n（不含 A）
    candidate_ranks = [r for r in RANKS if r != "A" and _rank_value_27(r) <= n]
    valid = []
    for combo in combinations(candidate_ranks, 5):
        if target_rank not in combo:
            continue
        vals = sorted(_rank_value_27(r) for r in combo)
        if vals[-1] - vals[0] == 4 and len(set(vals)) == 5:
            continue  # 排除順子
        valid.append(combo)
    return valid


def _gen_xcard_to_n_rank_tuples(
    x_low_count: int, n: int
) -> list[tuple[str, ...]]:
    """產生 X-card-to-N 的 rank-tuples（X 張 ≤N unpaired no-straight，剩餘 5-X 張 high）。

    例：1card-to-7 = 4 張 ≤7 unpaired + 1 張 high。
    """
    if n < 4 or n > 13:
        return []
    low_count = 5 - x_low_count  # 例：1card-to-7 → 4 張低
    candidate_low = [r for r in RANKS if r != "A" and _rank_value_27(r) <= n]
    candidate_high = [r for r in RANKS if r == "A" or _rank_value_27(r) > n]
    valid = []
    for low_combo in combinations(candidate_low, low_count):
        # 檢查 low 部分無順子潛能（避免抽到 high 變順）
        # 簡化：低牌部分本身不應已是順
        vals = sorted(_rank_value_27(r) for r in low_combo)
        if low_count >= 4 and vals[-1] - vals[0] == low_count - 1 and len(set(vals)) == low_count:
            continue  # low 部分已是 4 張連續 → 容易變順
        for high_combo in combinations(candidate_high, x_low_count):
            valid.append(tuple(low_combo) + tuple(high_combo))
    return valid


# ----- Sampler 介面 -----


class DrawSampler(Protocol):
    """Draw range sampler。"""

    name: str

    def sample(self, available: list[str], rng: random.Random) -> Combo | None:
        """從 available cards 中抽一個合法 5-card combo。"""
        ...


# ----- 實作 -----


@dataclass
class RandomDrawSampler:
    name: str = "random"

    def sample(self, available: list[str], rng: random.Random) -> Combo | None:
        if len(available) < 5:
            return None
        return tuple(rng.sample(available, 5))


@dataclass
class PatNSampler:
    """Pat-N low（已成牌）。"""

    n: int
    name: str = ""
    _rank_tuples: list[tuple[str, ...]] | None = None

    def __post_init__(self):
        if not self.name:
            self.name = f"pat-{self.n}"
        self._rank_tuples = _gen_pat_n_rank_tuples(self.n)

    def sample(self, available: list[str], rng: random.Random) -> Combo | None:
        if not self._rank_tuples:
            return None
        for _ in range(50):
            ranks = rng.choice(self._rank_tuples)
            chosen: list[str] = []
            ok = True
            for r in ranks:
                pool = [c for c in available if c[0] == r and c not in chosen]
                if not pool:
                    ok = False
                    break
                chosen.append(rng.choice(pool))
            if not ok:
                continue
            # 排除全同花
            if len(set(c[1] for c in chosen)) == 1:
                continue
            # 確認真為 pat-N（防 edge case）
            if _is_pat_n(chosen, self.n):
                return tuple(chosen)
        return None


@dataclass
class XCardToNSampler:
    """X-card-to-N draw（如 1card-to-7、2card-to-7）。"""

    x: int  # high cards 數
    n: int  # low threshold
    name: str = ""
    _rank_tuples: list[tuple[str, ...]] | None = None

    def __post_init__(self):
        if not self.name:
            self.name = f"{self.x}card-to-{self.n}"
        self._rank_tuples = _gen_xcard_to_n_rank_tuples(self.x, self.n)

    def sample(self, available: list[str], rng: random.Random) -> Combo | None:
        if not self._rank_tuples:
            return None
        for _ in range(50):
            ranks = rng.choice(self._rank_tuples)
            chosen: list[str] = []
            ok = True
            for r in ranks:
                pool = [c for c in available if c[0] == r and c not in chosen]
                if not pool:
                    ok = False
                    break
                chosen.append(rng.choice(pool))
            if not ok:
                continue
            return tuple(chosen)
        return None


@dataclass
class DrawSpecificCombo:
    """具體 5 張 combo。"""

    cards: tuple[str, str, str, str, str]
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


def parse_draw_range(s: str) -> DrawSampler:
    """解析 Draw range 字串。"""
    if not s:
        raise ValueError("空 range")
    s_clean = s.strip().lower()

    if s_clean in ("random", "any"):
        return RandomDrawSampler()

    # pat-N
    if s_clean.startswith("pat-"):
        try:
            n = int(s_clean[4:])
        except ValueError:
            raise ValueError(f"pat-N 中 N 必須是數字：'{s}'")
        if not (5 <= n <= 13):
            raise ValueError(f"pat-{n} 超範圍（5-13）")
        return PatNSampler(n)

    # Xcard-to-N（如 1card-to-7、2card-to-8）
    if "card-to-" in s_clean:
        try:
            x_part, n_part = s_clean.split("card-to-")
            x = int(x_part)
            n = int(n_part)
        except ValueError:
            raise ValueError(f"格式錯：'{s}'，預期 'Xcard-to-N'")
        if not (1 <= x <= 4):
            raise ValueError(f"X 必須 1-4：'{s}'")
        if not (4 <= n <= 13):
            raise ValueError(f"N 必須 4-13：'{s}'")
        return XCardToNSampler(x, n)

    raise ValueError(
        f"無法解析 Draw range：'{s}'（支援 random / pat-N / Xcard-to-N）"
    )


def looks_like_draw_range(s: str) -> bool:
    """判斷字串是否像 Draw range。"""
    if not s:
        return False
    s_lower = s.lower()
    if s_lower in ("random", "any"):
        return True
    if s_lower.startswith("pat-"):
        return True
    if "card-to-" in s_lower:
        return True
    return False
