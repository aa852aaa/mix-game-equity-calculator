"""Hand Range parser（Hold'em 用）。

支援標準 PokerStove 風格的 range 字串：

| 寫法 | 意思 | combo 數 |
|---|---|---|
| `AA` | 一對 A | 6 |
| `AKs` | A K 同花 | 4 |
| `AKo` | A K 不同花 | 12 |
| `AK` | AKs + AKo | 16 |
| `AsKs` | 具體一對牌 | 1 |
| `JJ+` | JJ, QQ, KK, AA | 24 |
| `AJs+` | AJs, AQs, AKs | 12 |
| `K8s+` | K8s, K9s, KTs, KJs, KQs | 20 |
| `JJ-99` | JJ, TT, 99 | 18 |
| `JTs-87s` | JTs, T9s, 98s, 87s（同 gap）| 16 |
| `KQs-K9s` | KQs, KJs, KTs, K9s（同 K kicker）| 16 |
| `AA, KK, AKs` | 多 range 串接 | 16 |
| `random` | 全 1326 combos | 1326 |

回傳：list of (card1, card2) tuples，去重。
"""

from __future__ import annotations

import logging

from poker_equity.core.card import RANKS, SUITS, parse_card

logger = logging.getLogger(__name__)


def _rank_idx(r: str) -> int:
    """Rank 在 2-A 順序中的 index（2=0、A=12）。"""
    return RANKS.index(r)


def parse_range(s: str) -> list[tuple[str, str]]:
    """解析 range 字串，回傳 (card1, card2) tuple list（去重）。

    Args:
        s: range 字串，如 "QQ+, AKs+, AKo"。

    Returns:
        所有合法 combo 的 list。每個 tuple 是 (card1_str, card2_str)。

    Raises:
        ValueError: 格式無法解析。
    """
    if not s:
        return []
    s = s.replace(" ", "")
    if s.lower() in ("random", "any"):
        return _all_random_combos()

    combos: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for part in s.split(","):
        if not part:
            continue
        for c in _parse_single(part):
            key = tuple(sorted(c))
            if key not in seen:
                combos.append(c)
                seen.add(key)
    return combos


# ----- 單一 element 解析 -----


def _parse_single(part: str) -> list[tuple[str, str]]:
    """解析一個 range element（不含逗號）。"""
    if "+" in part:
        return _expand_plus(part.replace("+", ""))
    if "-" in part:
        a, b = part.split("-", 1)
        return _expand_dash(a, b)
    return _expand_unit(part)


def _expand_unit(part: str) -> list[tuple[str, str]]:
    """擴展單一 range unit：'AA', 'AKs', 'AKo', 'AK', 'AsKs'。"""
    # 4 char = 具體 combo（如 'AsKs'）
    if len(part) == 4 and part[1] in SUITS and part[3] in SUITS:
        c1 = parse_card(part[:2])
        c2 = parse_card(part[2:])
        if c1 == c2:
            raise ValueError(f"重複牌：'{part}'")
        return [(c1, c2)]
    # 2 char
    if len(part) == 2:
        if part[0] not in RANKS or part[1] not in RANKS:
            raise ValueError(f"無效 range '{part}'：rank 必須是 2-9TJQKA")
        if part[0] == part[1]:
            return _all_pairs(part[0])
        return _all_suited(part[0], part[1]) + _all_offsuit(part[0], part[1])
    # 3 char like 'AKs' / 'AKo'
    if len(part) == 3:
        if part[0] not in RANKS or part[1] not in RANKS:
            raise ValueError(f"無效 range '{part}'")
        if part[0] == part[1]:
            raise ValueError(f"pair 不能加 s/o 後綴：'{part}'")
        suit_kind = part[2].lower()
        if suit_kind == "s":
            return _all_suited(part[0], part[1])
        if suit_kind == "o":
            return _all_offsuit(part[0], part[1])
        raise ValueError(f"無效 suit 標記 '{part[2]}'：必須是 s / o")
    raise ValueError(f"無法解析 range unit：'{part}'")


# ----- 工具 -----


def _all_pairs(rank: str) -> list[tuple[str, str]]:
    """同 rank 的 6 個 pair combos。"""
    combos = []
    for i in range(4):
        for j in range(i + 1, 4):
            combos.append((rank + SUITS[i], rank + SUITS[j]))
    return combos


def _all_suited(r1: str, r2: str) -> list[tuple[str, str]]:
    """高 + 低同花，4 個 combos。"""
    high, low = _order_ranks(r1, r2)
    return [(high + s, low + s) for s in SUITS]


def _all_offsuit(r1: str, r2: str) -> list[tuple[str, str]]:
    """高 + 低不同花，12 個 combos。"""
    high, low = _order_ranks(r1, r2)
    combos = []
    for s1 in SUITS:
        for s2 in SUITS:
            if s1 != s2:
                combos.append((high + s1, low + s2))
    return combos


def _order_ranks(r1: str, r2: str) -> tuple[str, str]:
    """回傳 (high_rank, low_rank)。"""
    if _rank_idx(r1) >= _rank_idx(r2):
        return r1, r2
    return r2, r1


def _all_random_combos() -> list[tuple[str, str]]:
    """所有 1326 個 combos（52 choose 2）。"""
    from poker_equity.core.card import ALL_CARDS

    combos = []
    for i in range(len(ALL_CARDS)):
        for j in range(i + 1, len(ALL_CARDS)):
            combos.append((ALL_CARDS[i], ALL_CARDS[j]))
    return combos


# ----- + 擴展 -----


def _expand_plus(part: str) -> list[tuple[str, str]]:
    """擴展 `X+` 寫法：JJ+, AJs+, K8s+, AJ+。"""
    if len(part) == 2 and part[0] == part[1]:
        # JJ+ = JJ, QQ, KK, AA
        start_idx = _rank_idx(part[0])
        result = []
        for i in range(start_idx, len(RANKS)):
            result.extend(_all_pairs(RANKS[i]))
        return result
    if len(part) == 3:
        # AJs+ / K8s+ / AJo+
        high, low, suit_kind = part[0], part[1], part[2].lower()
        if high == low:
            raise ValueError(f"'{part}+' 中 rank 不能相同")
        high_idx = _rank_idx(high)
        low_idx = _rank_idx(low)
        if low_idx >= high_idx:
            raise ValueError(f"'{part}+' 中 second rank 必須小於 first")
        result = []
        for i in range(low_idx, high_idx):
            r2 = RANKS[i]
            if suit_kind == "s":
                result.extend(_all_suited(high, r2))
            elif suit_kind == "o":
                result.extend(_all_offsuit(high, r2))
            else:
                raise ValueError(f"'{part}+' 無效 suit 標記")
        return result
    if len(part) == 2:
        # AJ+ = AJs+ + AJo+
        return _expand_plus(part + "s") + _expand_plus(part + "o")
    raise ValueError(f"無法解析 +：'{part}+'")


# ----- - 擴展 -----


def _expand_dash(a: str, b: str) -> list[tuple[str, str]]:
    """擴展 `A-B`：JJ-99, JTs-87s, KQs-K9s。"""
    # Pair-pair：JJ-99
    if len(a) == 2 and a[0] == a[1] and len(b) == 2 and b[0] == b[1]:
        ai, bi = _rank_idx(a[0]), _rank_idx(b[0])
        lo, hi = min(ai, bi), max(ai, bi)
        result = []
        for i in range(lo, hi + 1):
            result.extend(_all_pairs(RANKS[i]))
        return result

    # Suited / Offsuit dash：JTs-87s 或 KQs-K9s
    if len(a) == 3 and len(b) == 3 and a[2] == b[2]:
        suit_kind = a[2].lower()
        a_high_idx = _rank_idx(a[0])
        a_low_idx = _rank_idx(a[1])
        b_high_idx = _rank_idx(b[0])
        b_low_idx = _rank_idx(b[1])

        # 情況 1：同 high kicker（KQs-K9s）→ low 在變
        if a[0] == b[0]:
            lo, hi = min(a_low_idx, b_low_idx), max(a_low_idx, b_low_idx)
            result = []
            for i in range(lo, hi + 1):
                low_rank = RANKS[i]
                high_rank = a[0]
                if low_rank == high_rank:
                    continue
                if suit_kind == "s":
                    result.extend(_all_suited(high_rank, low_rank))
                else:
                    result.extend(_all_offsuit(high_rank, low_rank))
            return result

        # 情況 2：同 gap connector（JTs-87s）→ high 與 low 一起變
        gap_a = a_high_idx - a_low_idx
        gap_b = b_high_idx - b_low_idx
        if gap_a == gap_b:
            lo_high = min(a_high_idx, b_high_idx)
            hi_high = max(a_high_idx, b_high_idx)
            result = []
            for hi in range(lo_high, hi_high + 1):
                high = RANKS[hi]
                low = RANKS[hi - gap_a]
                if suit_kind == "s":
                    result.extend(_all_suited(high, low))
                else:
                    result.extend(_all_offsuit(high, low))
            return result

        raise ValueError(
            f"不支援的 dash range '{a}-{b}'：必須同 high kicker 或同 gap connector"
        )

    raise ValueError(f"不支援的 dash range '{a}-{b}'")


# ----- Helper：是否看起來像 range -----


def looks_like_range(s: str) -> bool:
    """簡單判斷字串是否像 range（vs 純 specific hand）。

    range 特徵：含 `+`、`-`、`,`、`o`、或 pair（兩個相同 rank）。
    """
    if not s:
        return False
    if "+" in s or "," in s:
        return True
    if s.lower() in ("random", "any"):
        return True
    # 'JJ-99' 這種有 dash 但 dash 也可能在其他地方
    if "-" in s and len(s.split("-")) == 2:
        return True
    # 'AKo' 結尾 o
    if len(s) >= 3 and s[-1].lower() == "o":
        return True
    # 'AKs' 結尾 s 但 s 也可能是 'As' 的花色
    # 規則：3 字符 'AKs' 是 range；2 字符 'As' 是 specific card
    # 4 字符 'AsKs' 是 specific combo
    if len(s) == 3 and s[-1].lower() == "s" and s[0] in RANKS and s[1] in RANKS:
        return True
    # 'AA' / 'KK' (pair without suit) → range
    if len(s) == 2 and s[0] in RANKS and s[0] == s[1]:
        return True
    # 'AK' (no suit suffix, both rank chars)
    if len(s) == 2 and s[0] in RANKS and s[1] in RANKS and s[0] != s[1]:
        return True
    return False
