"""5-card Omaha range parser + sampler + integration 測試。

涵蓋：plo5 / bigo / courchevel / courchevel8 4 個遊戲共用 5-card range syntax。

⚠️ 命名澄清：
- PLO5 = 5-Card PLO hi-only
- Big O = 5-Card PLO Hi-Lo 8/B split（業界標準定義）
"""

import random

import pytest

from poker_equity.core.card import ALL_CARDS
from poker_equity.core.five_card_omaha_range import (
    PairXxxSampler,
    RandomFiveSampler,
    TripleXxSampler,
    TwoPairsXSampler,
    TwoRanksXxxSampler,
    looks_like_5card_omaha_range,
    parse_5card_omaha_range,
)
from poker_equity.games import omaha


# ---- Parser ----


class TestParser:
    def test_random(self):
        assert isinstance(parse_5card_omaha_range("random"), RandomFiveSampler)

    def test_any(self):
        assert isinstance(parse_5card_omaha_range("any"), RandomFiveSampler)

    def test_pair_xxx(self):
        s = parse_5card_omaha_range("AAxxx")
        assert isinstance(s, PairXxxSampler)
        assert s.pair_rank == "A"

    def test_pair_kk_xxx(self):
        s = parse_5card_omaha_range("KKxxx")
        assert isinstance(s, PairXxxSampler)
        assert s.pair_rank == "K"

    def test_two_ranks_xxx(self):
        s = parse_5card_omaha_range("A2xxx")
        assert isinstance(s, TwoRanksXxxSampler)
        assert s.rank1 == "A"
        assert s.rank2 == "2"

    def test_AKxxx(self):
        s = parse_5card_omaha_range("AKxxx")
        assert isinstance(s, TwoRanksXxxSampler)
        assert s.rank1 == "A"
        assert s.rank2 == "K"

    def test_triple_xx(self):
        s = parse_5card_omaha_range("AAAxx")
        assert isinstance(s, TripleXxSampler)
        assert s.rank == "A"

    def test_two_pairs_x(self):
        s = parse_5card_omaha_range("AAKKx")
        assert isinstance(s, TwoPairsXSampler)
        assert s.rank1 == "A"
        assert s.rank2 == "K"

    def test_lowercase_x(self):
        """Lowercase x 也接受。"""
        s = parse_5card_omaha_range("aaxxx")
        # lowercase aa → should still parse if lowercase a is rank
        # 實際上 RANKS 是 uppercase，但 .upper() 處理
        assert isinstance(s, PairXxxSampler)

    def test_invalid_garbage(self):
        with pytest.raises(ValueError):
            parse_5card_omaha_range("garbage")

    def test_invalid_length_4(self):
        """4 chars (PLO syntax 'AAxx') 不是 5-card range。"""
        with pytest.raises(ValueError):
            parse_5card_omaha_range("AAxx")

    def test_invalid_two_same_ranks_in_two_pair(self):
        """AAAAx 不是 two_pair (rank1 == rank2 不允許)。"""
        # 'AAAAx' (5 chars) - char 0,1 same; char 2,3 same; char 4 = 'x'
        # would match TwoPairsX pattern but rank1 == rank2 fails the check
        # Actually 'AAAAx' triggers triple check first (s[0]==s[1]==s[2]) — but s[3] != 'x'
        # So fails triple. Then two_pairs check: s[0]==s[1] and s[2]==s[3] but s[0]==s[2] — rejected
        with pytest.raises(ValueError):
            parse_5card_omaha_range("AAAAx")

    def test_empty(self):
        with pytest.raises(ValueError):
            parse_5card_omaha_range("")


# ---- looks_like ----


class TestLooksLike:
    def test_keywords(self):
        assert looks_like_5card_omaha_range("random")
        assert looks_like_5card_omaha_range("any")

    def test_5char_with_x(self):
        assert looks_like_5card_omaha_range("AAxxx")
        assert looks_like_5card_omaha_range("A2xxx")
        assert looks_like_5card_omaha_range("AAAxx")
        assert looks_like_5card_omaha_range("AAKKx")

    def test_specific_10char_not_range(self):
        """具體 5-card hand (10 chars) 不算 range。"""
        assert not looks_like_5card_omaha_range("AsKsQsJsTs")

    def test_unknown_10char_not_range(self):
        """全未知 (10 chars xxxxxxxxxx) 不算 range。"""
        assert not looks_like_5card_omaha_range("xxxxxxxxxx")

    def test_4char_plo_not_5card_range(self):
        """4-char PLO range (AAxx) 不算 5-card range。"""
        assert not looks_like_5card_omaha_range("AAxx")

    def test_empty_not_range(self):
        assert not looks_like_5card_omaha_range("")


# ---- Sampler 行為 ----


class TestSamplers:
    def setup_method(self):
        self.rng = random.Random(42)

    def test_random_returns_5_unique(self):
        s = RandomFiveSampler()
        for _ in range(20):
            c = s.sample(ALL_CARDS, self.rng)
            assert c is not None
            assert len(c) == 5
            assert len(set(c)) == 5

    def test_pair_AAxxx_always_2_aces(self):
        s = PairXxxSampler(pair_rank="A")
        for _ in range(30):
            c = s.sample(ALL_CARDS, self.rng)
            assert c is not None
            assert len(c) == 5
            ranks = [card[0] for card in c]
            assert ranks.count("A") >= 2  # at least 2 aces

    def test_a2_xxx_has_a_and_2(self):
        s = TwoRanksXxxSampler(rank1="A", rank2="2")
        for _ in range(30):
            c = s.sample(ALL_CARDS, self.rng)
            assert c is not None
            ranks = [card[0] for card in c]
            assert "A" in ranks
            assert "2" in ranks

    def test_triple_AAAxx_has_3_aces(self):
        s = TripleXxSampler(rank="A")
        for _ in range(20):
            c = s.sample(ALL_CARDS, self.rng)
            assert c is not None
            ranks = [card[0] for card in c]
            assert ranks.count("A") >= 3

    def test_two_pairs_AAKKx(self):
        s = TwoPairsXSampler(rank1="A", rank2="K")
        for _ in range(20):
            c = s.sample(ALL_CARDS, self.rng)
            assert c is not None
            ranks = [card[0] for card in c]
            assert ranks.count("A") >= 2
            assert ranks.count("K") >= 2


# ---- Integration with plo5 / bigo / courchevel / courchevel8 ----


def _plo5_with_range(p1, p2, board="", trials=300, seed=42):
    """PLO5 = 5-Card PLO hi-only。"""
    inp = omaha.parse_5card_omaha_input(
        p_hands={"p1": p1, "p2": p2},
        board_str=board,
        trials=trials,
        seed=seed,
    )
    return omaha.calc_plo5_equity(inp)


def _bigo_with_range(p1, p2, board="", trials=300, seed=42):
    """Big O = 5-Card PLO Hi-Lo 8/B split。"""
    inp = omaha.parse_5card_omaha_input(
        p_hands={"p1": p1, "p2": p2},
        board_str=board,
        trials=trials,
        seed=seed,
    )
    return omaha.calc_bigo_equity(inp)


def _courchevel_with_range(p1, p2, board="", trials=300, seed=42):
    inp = omaha.parse_5card_omaha_input(
        p_hands={"p1": p1, "p2": p2},
        board_str=board,
        trials=trials,
        seed=seed,
    )
    return omaha.calc_courchevel_equity(inp)


class TestIntegration:
    def test_plo5_AAxxx_vs_random(self):
        """AAxxx vs random in PLO5 — AA 應略優於 random。"""
        r = _plo5_with_range("AAxxx", "random", trials=300, seed=42)
        assert r["results"][0]["range"] == "AAxxx"
        assert r["results"][1]["range"] == "random"
        # AA + 3 random vs random 5 → 略優（5-card omaha hand strength 分布平均）
        assert r["results"][0]["win"] > r["results"][1]["win"]

    def test_plo5_AAA_xx_vs_random(self):
        """AAAxx (trip aces) vs random in PLO5 — 應略優於 random（5-card variance 大）。

        ⚠️ 5-card omaha hand strength 分布平均（已知性質），AAAxx 優勢有限。
        實測 win ≈ 53%，僅略勝 random。"""
        r = _plo5_with_range("AAAxx", "random", trials=300, seed=42)
        assert r["results"][0]["win"] > 0.5

    def test_bigo_A2xxx_vs_random(self):
        """A2xxx (含 A2) vs random in Big O — A2 lo draw 強。"""
        r = _bigo_with_range("A2xxx", "random", trials=300, seed=42)
        # A2 給 lo side 強 nut draw
        assert r["results"][0]["equity"] > 0.5

    def test_courchevel_AAxxx_with_1board(self):
        """Courchevel 預翻 1 張 + AAxxx range。"""
        r = _courchevel_with_range("AAxxx", "random", board="9d", trials=200, seed=42)
        assert r["results"][0]["range"] == "AAxxx"

    def test_specific_vs_range(self):
        """具體手牌 + range 混用。"""
        r = _plo5_with_range("AsAhAdAcKs", "random", trials=200, seed=42)
        assert r["results"][0]["range"] == ""  # specific
        assert r["results"][1]["range"] == "random"

    def test_warnings_contain_range_note(self):
        r = _plo5_with_range("AAxxx", "random", trials=100, seed=42)
        # range 模式下應有 warning 或 result["results"] 中 range 欄非空
        assert r["results"][0]["range"] != ""


class TestMultiPlayerRange:
    def test_three_way_ranges(self):
        """3 玩家全 range 場景。"""
        inp = omaha.parse_5card_omaha_input(
            p_hands={
                "p1": "AAxxx",
                "p2": "KKxxx",
                "p3": "QQxxx",
            },
            trials=200,
            seed=42,
        )
        r = omaha.calc_plo5_equity(inp)  # hi-only 用 PLO5
        assert len(r["results"]) == 3
        # AAxxx 應略優於 KKxxx 與 QQxxx
        assert r["results"][0]["win"] >= r["results"][1]["win"]
