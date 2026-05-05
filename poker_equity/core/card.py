"""Card 與 Hand 字串解析。

格式規範詳見 `docs/card_format.md`。

主要函式：
- `parse_card("As")` → `"As"`（驗證 + 正規化）
- `parse_hand("AsKs")` → `["As", "Ks"]`
- `parse_stud_hand("(AsKs)Qc")` → `StudHand(down=["As","Ks"], up=["Qc"])`
- `validate_no_duplicates([...])` → 檢查所有牌不重複
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from poker_equity.exceptions import (
    DuplicateCardError,
    InvalidCardError,
    WrongCardCountError,
)

# ----- 常數 -----

#: 13 種點數（rank）
RANKS = "23456789TJQKA"

#: 4 種花色（suit）
SUITS = "shdc"

#: 完整 52 張牌
ALL_CARDS = [r + s for r in RANKS for s in SUITS]

# ----- 單張牌解析 -----


def parse_card(s: str) -> str:
    """解析單張牌字串，回傳正規化後的 'rank+suit' 兩字符。

    >>> parse_card("As")
    'As'
    >>> parse_card("ah")  # 不分大小寫
    'Ah'
    >>> parse_card("Tc")  # T 代表 10
    'Tc'

    Args:
        s: 兩字符字串，如 'As'、'Tc'、'2h'。

    Returns:
        正規化後的字串：rank 大寫、suit 小寫。

    Raises:
        InvalidCardError: 字串非兩字符、或含無效 rank/suit。
    """
    if not isinstance(s, str) or len(s) != 2:
        raise InvalidCardError(
            f"「{s}」不是有效的牌（必須是兩個字符，如 'As'）",
            f"'{s}' is not a valid card (must be two chars like 'As')",
            input=s,
        )
    rank = s[0].upper()
    suit = s[1].lower()
    if rank not in RANKS:
        raise InvalidCardError(
            f"「{s}」中 '{s[0]}' 不是合法 rank（必須是 2-9, T, J, Q, K, A）",
            f"'{s}' has invalid rank '{s[0]}'",
            input=s,
        )
    if suit not in SUITS:
        raise InvalidCardError(
            f"「{s}」中 '{s[1]}' 不是合法 suit（必須是 s, h, d, c）",
            f"'{s}' has invalid suit '{s[1]}'",
            input=s,
        )
    return rank + suit


# ----- 多張牌解析 -----


def parse_hand(s: str) -> list[str]:
    """把連寫字串拆成 card list。

    >>> parse_hand("AsKs")
    ['As', 'Ks']
    >>> parse_hand("AcKcQcJcTc")
    ['Ac', 'Kc', 'Qc', 'Jc', 'Tc']
    >>> parse_hand("")
    []

    Args:
        s: 連寫字串（無空格無分隔），如 'AsKs'。

    Returns:
        Card 字串 list。
    """
    if not s:
        return []
    if len(s) % 2 != 0:
        raise InvalidCardError(
            f"手牌字串「{s}」長度必須是偶數（每張牌兩字符）",
            f"Hand string '{s}' must have even length",
            input=s,
        )
    cards = [parse_card(s[i : i + 2]) for i in range(0, len(s), 2)]
    return cards


def parse_hand_with_unknowns(s: str) -> tuple[list[str], int]:
    """解析含未知牌的手牌字串。

    未知牌用 `??` 表示（兩個 `?`，與已知 card 兩字符對齊）。
    可混用：'AsKs??' = 1 張已知 + 1 張未知。

    >>> parse_hand_with_unknowns("AsKs")
    (['As', 'Ks'], 0)
    >>> parse_hand_with_unknowns("????")
    ([], 2)
    >>> parse_hand_with_unknowns("As??")
    (['As'], 1)
    >>> parse_hand_with_unknowns("")
    ([], 0)

    Args:
        s: 連寫字串，可含 `??` 表示未知。

    Returns:
        (known_cards, unknown_count)
    """
    if not s:
        return [], 0
    if len(s) % 2 != 0:
        raise InvalidCardError(
            f"手牌字串「{s}」長度必須是偶數（每張牌兩字符；未知牌用 ??）",
            f"Hand string '{s}' must have even length (use ?? for unknown)",
            input=s,
        )
    known: list[str] = []
    unknown = 0
    for i in range(0, len(s), 2):
        token = s[i : i + 2]
        # 兩種未知牌寫法：?? 或 xx（xx 避開 shell wildcard 問題）
        if token in ("??", "xx", "XX", "Xx", "xX"):
            unknown += 1
        else:
            known.append(parse_card(token))
    return known, unknown


# ----- Stud 系列：明暗牌 -----


@dataclass(frozen=True)
class StudHand:
    """Stud 系列玩家手牌：分暗牌（down）與明牌（up）。

    支援三層：
    1. specific：down/up 為具體 cards
    2. unknown：unknown_down / unknown_up 計數
    3. range：down_range = StudDownSampler（取代 unknown_down，每 trial 用 sampler 抽）
    """

    down: list[str] = field(default_factory=list)
    up: list[str] = field(default_factory=list)
    unknown_down: int = 0
    unknown_up: int = 0
    down_range: object = None  # StudDownSampler instance；None 表示無 range
    down_range_input: str = ""  # 用於 output 顯示原 keyword

    @property
    def total(self) -> int:
        """總張數（含未知 / range 占位）。"""
        return len(self.down) + len(self.up) + self.unknown_down + self.unknown_up

    @property
    def all_known_cards(self) -> list[str]:
        """所有已知牌（暗 + 明）合併 list。"""
        return list(self.down) + list(self.up)

    @property
    def all_cards(self) -> list[str]:
        """別名：all_known_cards（向後相容）。"""
        return self.all_known_cards

    @property
    def total_unknown(self) -> int:
        """未知牌總數（含 range 待抽）。"""
        return self.unknown_down + self.unknown_up

    def __str__(self) -> str:
        """以簡寫格式顯示。"""
        if self.down_range is not None:
            down_str = f"({self.down_range_input})"
        else:
            down_str = "".join(self.down) + "??" * self.unknown_down
            down_str = f"({down_str})" if down_str else ""
        up_str = "".join(self.up) + "??" * self.unknown_up
        return down_str + up_str


# 簡寫格式的 regex：'(AsKs)Qc' → 括號內 + 括號外
# 允許 ?/x 字元表示未知牌（xx 避開 shell wildcard）
_STUD_PATTERN = re.compile(r"^\(([2-9TJQKAshdc?xX]*)\)([2-9TJQKAshdc?xX]*)$")

# 含 keyword range 的格式：(low)Qc / (wheel)Kd 等
_STUD_RANGE_PATTERN = re.compile(r"^\(([a-zA-Z]+)\)([2-9TJQKAshdc?xX]*)$")


def parse_stud_hand(s: str, range_needed: int = 2) -> StudHand:
    """解析 Stud 系列簡寫格式（支援 `??` 未知 + keyword range）。

    >>> sh = parse_stud_hand("(AsKs)Qc")
    >>> sh.down
    ['As', 'Ks']

    >>> sh = parse_stud_hand("(??)Qc")  # 對手暗牌未知
    >>> sh.unknown_down
    1

    >>> sh = parse_stud_hand("(low)Qc")  # range：暗 2 張低
    >>> sh.down_range is not None
    True

    Args:
        s: 簡寫字串。
        range_needed: 若是 range，預期需抽幾張暗牌（預設 2 = third street）。

    Returns:
        StudHand。

    Raises:
        InvalidCardError: 格式錯誤。
    """
    if not s:
        return StudHand()

    # 先試 keyword range 格式
    m_range = _STUD_RANGE_PATTERN.match(s)
    if m_range:
        keyword = m_range.group(1)
        up_str = m_range.group(2)
        # 延遲 import 避免 circular
        from poker_equity.core.stud_range import (
            looks_like_stud_down_range,
            parse_stud_down_range,
        )

        if looks_like_stud_down_range(keyword):
            up_known, up_unk = parse_hand_with_unknowns(up_str)
            sampler = parse_stud_down_range(keyword)
            if sampler is None:
                # any/random → 用 unknown 處理
                return StudHand(
                    down=[],
                    up=up_known,
                    unknown_down=range_needed,
                    unknown_up=up_unk,
                )
            return StudHand(
                down=[],
                up=up_known,
                unknown_down=range_needed,  # 數量；sampler 會 override
                unknown_up=up_unk,
                down_range=sampler,
                down_range_input=keyword,
            )
        # else: 是 keyword 但不認得 → 走標準 path 報錯

    # 標準格式：(cards 含 ??/xx)up
    m = _STUD_PATTERN.match(s)
    if not m:
        raise InvalidCardError(
            f"Stud 手牌「{s}」格式錯（應為 '(暗牌)明牌' 或 '(keyword)明牌'）",
            f"Stud hand '{s}' format error",
            input=s,
        )
    down, ud = parse_hand_with_unknowns(m.group(1))
    up, uu = parse_hand_with_unknowns(m.group(2))
    return StudHand(down=down, up=up, unknown_down=ud, unknown_up=uu)


def make_stud_hand(down: str, up: str, range_needed: int = 2) -> StudHand:
    """從明確的 down / up 字串建 StudHand。

    支援 `??` 未知 + keyword range（low / wheel / big / pair / any）。

    >>> sh = make_stud_hand("AsKs", "Qc")
    >>> sh.total
    3

    >>> sh = make_stud_hand("low", "Qc")  # keyword range
    >>> sh.down_range is not None
    True

    Args:
        down: 暗牌連寫（可含 ??）或 keyword（low/wheel/big/pair/any）。
        up: 明牌連寫（可含 ??）。
        range_needed: 若是 range，預期需抽幾張暗牌。

    Returns:
        StudHand。
    """
    # 先試 keyword
    from poker_equity.core.stud_range import (
        looks_like_stud_down_range,
        parse_stud_down_range,
    )

    if down and looks_like_stud_down_range(down):
        u_known, u_unk = parse_hand_with_unknowns(up)
        sampler = parse_stud_down_range(down)
        if sampler is None:
            return StudHand(
                down=[],
                up=u_known,
                unknown_down=range_needed,
                unknown_up=u_unk,
            )
        return StudHand(
            down=[],
            up=u_known,
            unknown_down=range_needed,
            unknown_up=u_unk,
            down_range=sampler,
            down_range_input=down,
        )

    # 標準路徑
    d_known, d_unk = parse_hand_with_unknowns(down)
    u_known, u_unk = parse_hand_with_unknowns(up)
    return StudHand(
        down=d_known, up=u_known, unknown_down=d_unk, unknown_up=u_unk
    )


# ----- 驗證 -----


def validate_no_duplicates(cards: list[str], context: str = "") -> None:
    """檢查 card list 無重複。

    Args:
        cards: card 字串 list。
        context: 用於錯誤訊息的情境描述。

    Raises:
        DuplicateCardError: 有重複。
    """
    seen: set[str] = set()
    dups: list[str] = []
    for c in cards:
        if c in seen:
            dups.append(c)
        seen.add(c)
    if dups:
        ctx = f"（{context}）" if context else ""
        raise DuplicateCardError(
            f"發現重複牌{ctx}：{', '.join(dups)}",
            f"Duplicate card{ctx}: {', '.join(dups)}",
            duplicates=dups,
            context=context,
        )


def validate_card_count(
    cards: list[str], expected: int, context: str = ""
) -> None:
    """檢查 card list 數量是否符合預期。"""
    if len(cards) != expected:
        ctx = f"（{context}）" if context else ""
        raise WrongCardCountError(
            f"張數錯誤{ctx}：預期 {expected} 張，實際 {len(cards)} 張",
            f"Wrong count{ctx}: expected {expected}, got {len(cards)}",
            expected=expected,
            got=len(cards),
            context=context,
        )
