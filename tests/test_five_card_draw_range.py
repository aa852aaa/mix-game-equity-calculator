"""5-card Draw range（draw_5h / archie / drawmaha）測試。

涵蓋 made-hand category samplers + 共用 5-card omaha syntax + 整合驗證。
"""

import random

import pytest

from poker_equity.core.card import ALL_CARDS
from poker_equity.core.five_card_draw_range import (
    MadeHandPlusSampler,
    PairXxxSampler,
    RandomFiveSampler,
    _hand_category_5,
    looks_like_5card_draw_range,
    parse_5card_draw_range,
)
from poker_equity.games import archie, draw_5h, drawmaha


# ---- Parser ----


class TestParser:
    def test_random(self):
        assert isinstance(parse_5card_draw_range("random"), RandomFiveSampler)

    def test_pair_plus(self):
        s = parse_5card_draw_range("pair+")
        assert isinstance(s, MadeHandPlusSampler)
        assert s.min_category == "pair"

    def test_two_pair_plus(self):
        s = parse_5card_draw_range("2pair+")
        assert isinstance(s, MadeHandPlusSampler)
        assert s.min_category == "two_pair"

    def test_trips_plus(self):
        s = parse_5card_draw_range("trips+")
        assert isinstance(s, MadeHandPlusSampler)
        assert s.min_category == "trips"

    def test_straight_plus(self):
        s = parse_5card_draw_range("straight+")
        assert isinstance(s, MadeHandPlusSampler)
        assert s.min_category == "straight"

    def test_flush_plus(self):
        s = parse_5card_draw_range("flush+")
        assert isinstance(s, MadeHandPlusSampler)
        assert s.min_category == "flush"

    def test_fullhouse_plus(self):
        s = parse_5card_draw_range("fullhouse+")
        assert isinstance(s, MadeHandPlusSampler)
        assert s.min_category == "full_house"

    def test_boat_plus_alias(self):
        s = parse_5card_draw_range("boat+")
        assert s.min_category == "full_house"

    def test_quads_plus(self):
        s = parse_5card_draw_range("quads+")
        assert s.min_category == "quads"

    def test_inherits_5card_omaha_syntax(self):
        """5-card omaha syntax (AAxxx 等) 也接受。"""
        s = parse_5card_draw_range("AAxxx")
        assert isinstance(s, PairXxxSampler)
        assert s.pair_rank == "A"


class TestLooksLike:
    def test_made_hand_keywords(self):
        assert looks_like_5card_draw_range("pair+")
        assert looks_like_5card_draw_range("trips+")
        assert looks_like_5card_draw_range("flush+")
        assert looks_like_5card_draw_range("boat+")

    def test_5card_omaha_syntax(self):
        assert looks_like_5card_draw_range("AAxxx")
        assert looks_like_5card_draw_range("random")

    def test_specific_not_range(self):
        assert not looks_like_5card_draw_range("AsKsQsJsTs")  # 10 chars
        assert not looks_like_5card_draw_range("xxxxxxxxxx")


# ---- Made-hand sampler 行為 ----


class TestMadeHandSamplers:
    def setup_method(self):
        self.rng = random.Random(42)

    def test_pair_plus_always_has_pair(self):
        s = MadeHandPlusSampler(min_category="pair")
        for _ in range(20):
            cards = s.sample(ALL_CARDS, self.rng)
            assert cards is not None
            cat = _hand_category_5(list(cards))
            # category 至少 pair
            from poker_equity.core.five_card_draw_range import _CATEGORY_ORDER
            assert _CATEGORY_ORDER.index(cat) >= _CATEGORY_ORDER.index("pair")

    def test_trips_plus_always_has_trips_or_better(self):
        s = MadeHandPlusSampler(min_category="trips")
        for _ in range(20):
            cards = s.sample(ALL_CARDS, self.rng)
            if cards is None:
                continue  # 稀有 category 可能 sample 失敗
            cat = _hand_category_5(list(cards))
            from poker_equity.core.five_card_draw_range import _CATEGORY_ORDER
            assert _CATEGORY_ORDER.index(cat) >= _CATEGORY_ORDER.index("trips")

    def test_flush_plus_returns_flush_or_better(self):
        s = MadeHandPlusSampler(min_category="flush", max_attempts=2000)
        # flush 較稀有，但 2000 attempts 應能 sample 成功
        cards = s.sample(ALL_CARDS, self.rng)
        if cards is not None:
            cat = _hand_category_5(list(cards))
            from poker_equity.core.five_card_draw_range import _CATEGORY_ORDER
            assert _CATEGORY_ORDER.index(cat) >= _CATEGORY_ORDER.index("flush")


# ---- draw_5h integration ----


class TestDraw5hIntegration:
    def test_AAxxx_vs_random(self):
        """draw_5h: AAxxx pair → 對 random 大幅領先。"""
        inp = draw_5h.parse_draw5h_input(
            p_hands={"p1": "AAxxx", "p2": "random"},
            draws_left=0,
            trials=300,
            seed=42,
        )
        r = draw_5h.calc_draw5h_equity(inp)
        # AAxxx 對 random 在 5-card draw 應 > 80%（AA 強，無 community 變化）
        assert r["results"][0]["win"] > 0.8
        assert r["results"][0]["range"] == "AAxxx"

    def test_trips_plus_vs_random(self):
        """draw_5h: trips+ vs random → trips 強。"""
        inp = draw_5h.parse_draw5h_input(
            p_hands={"p1": "trips+", "p2": "random"},
            draws_left=0,
            trials=300,
            seed=42,
        )
        r = draw_5h.calc_draw5h_equity(inp)
        # trips+ 對 random 應 > 90%（trips 在 5-card draw 中強）
        assert r["results"][0]["win"] > 0.9

    def test_specific_vs_range(self):
        """具體手牌 + range 混用。"""
        inp = draw_5h.parse_draw5h_input(
            p_hands={"p1": "AsKsQsJsTs", "p2": "random"},
            draws_left=0,
            trials=200,
            seed=42,
        )
        r = draw_5h.calc_draw5h_equity(inp)
        # royal flush vs random → 100%
        assert r["results"][0]["win"] > 0.99
        assert r["results"][0]["range"] == ""  # specific


# ---- archie integration ----


class TestArchieIntegration:
    def test_AAxxx_vs_random_66plus(self):
        """archie: AAxxx (qualify hi 66+) vs random。"""
        inp = archie.parse_archie_input(
            p_hands={"p1": "AAxxx", "p2": "random"},
            draws_left=0,
            trials=300,
            seed=42,
            hi_qualifier_rank=6,
        )
        r = archie.calc_archie_equity(inp)
        assert r["results"][0]["range"] == "AAxxx"
        # AAxxx 大概率 hi qualify + 無 lo (paired) → 對 random 領先
        assert r["results"][0]["equity"] > 0.6

    def test_trips_plus_vs_random_archie(self):
        """archie: trips+ → 永遠 hi qualify、永遠無 lo（paired）→ 等 lo qualifier。"""
        inp = archie.parse_archie_input(
            p_hands={"p1": "trips+", "p2": "random"},
            draws_left=0,
            trials=300,
            seed=42,
            hi_qualifier_rank=6,
        )
        r = archie.calc_archie_equity(inp)
        # trips+ vs random，P1 hi 必 qualify 且強 → 至少 50%+ equity
        assert r["results"][0]["equity"] > 0.5


# ---- drawmaha integration ----


class TestDrawmahaIntegration:
    def test_AAxxx_vs_random_hi_variant(self):
        """drawmaha hi: AAxxx vs random。"""
        inp = drawmaha.parse_drawmaha_input(
            p_hands={"p1": "AAxxx", "p2": "random"},
            board_str="9d8d7d2h3h",
            draws_left=0,
            hand_side="hi",
            trials=200,
            seed=42,
        )
        r = drawmaha.calc_drawmaha_equity(inp)
        assert r["results"][0]["range"] == "AAxxx"

    def test_trips_plus_vs_random_drawmaha_hi(self):
        """drawmaha hi: trips+ → hand side 強 + board side 也至少 pair。"""
        inp = drawmaha.parse_drawmaha_input(
            p_hands={"p1": "trips+", "p2": "random"},
            board_str="9d8d7d2h3h",
            draws_left=0,
            hand_side="hi",
            trials=200,
            seed=42,
        )
        r = drawmaha.calc_drawmaha_equity(inp)
        # trips+ 在 drawmaha hi 中 hand side 必贏 → equity ≥ 0.5（拿 hand half）
        assert r["results"][0]["equity"] >= 0.5

    def test_AAxxx_drawmaha_27_variant(self):
        """drawmaha 27: AAxxx (hi-flavored) 在 27 中 hand side 是 pair AA = 弱 lo。

        ⚠️ AAxxx 對 27 hand side 不利（pair + A 是 high）。預期 hand_only 低。
        """
        inp = drawmaha.parse_drawmaha_input(
            p_hands={"p1": "AAxxx", "p2": "random"},
            board_str="9d8d7d2h3h",
            draws_left=0,
            hand_side="27",
            trials=200,
            seed=42,
        )
        r = drawmaha.calc_drawmaha_equity(inp)
        # 不嚴格 assert equity，只確認可運作
        assert r["results"][0]["range"] == "AAxxx"


# ---- Reproducibility ----


class TestReproducibility:
    def test_draw5h_same_seed(self):
        inp1 = draw_5h.parse_draw5h_input(
            p_hands={"p1": "AAxxx", "p2": "random"},
            draws_left=1,
            trials=200,
            seed=99,
        )
        r1 = draw_5h.calc_draw5h_equity(inp1)
        inp2 = draw_5h.parse_draw5h_input(
            p_hands={"p1": "AAxxx", "p2": "random"},
            draws_left=1,
            trials=200,
            seed=99,
        )
        r2 = draw_5h.calc_draw5h_equity(inp2)
        assert r1["results"][0]["win"] == r2["results"][0]["win"]
