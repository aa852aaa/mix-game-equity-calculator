"""Badugi 家族 range parser + integration 測試。"""

import random

import pytest

from poker_equity.core.badugi_range import (
    PatBadaceySampler,
    PatBadeuceySampler,
    PatBadugiSampler,
    RandomBadaceySampler,
    RandomBadeuceySampler,
    RandomBadugiSampler,
    looks_like_badugi_range,
    parse_badugi_range,
)
from poker_equity.core.card import ALL_CARDS
from poker_equity.games import badugi_family


# ---- Parser ----


class TestParser:
    def test_random_badugi(self):
        s = parse_badugi_range("random", "badugi")
        assert isinstance(s, RandomBadugiSampler)

    def test_random_badacey(self):
        s = parse_badugi_range("random", "badacey")
        assert isinstance(s, RandomBadaceySampler)

    def test_random_badeucey(self):
        s = parse_badugi_range("random", "badeucey")
        assert isinstance(s, RandomBadeuceySampler)

    def test_nuts_badugi(self):
        s = parse_badugi_range("nuts", "badugi")
        assert isinstance(s, PatBadugiSampler)
        assert s.threshold == 4

    def test_pat_4(self):
        s = parse_badugi_range("pat-4", "badugi")
        assert s.threshold == 4

    def test_pat_9(self):
        s = parse_badugi_range("pat-9", "badugi")
        assert s.threshold == 9

    def test_pat_K(self):
        s = parse_badugi_range("pat-13", "badugi")
        assert s.threshold == 13

    def test_pat_wheel_badacey(self):
        s = parse_badugi_range("pat-wheel", "badacey")
        assert isinstance(s, PatBadaceySampler)
        assert s.threshold == 5

    def test_badacey_pat_5_to_9(self):
        for n in range(5, 10):
            s = parse_badugi_range(f"pat-{n}", "badacey")
            assert isinstance(s, PatBadaceySampler)
            assert s.threshold == n

    def test_badeucey_pat_7_to_9(self):
        for n in range(7, 10):
            s = parse_badugi_range(f"pat-{n}", "badeucey")
            assert isinstance(s, PatBadeuceySampler)

    def test_badugi_pat_out_of_range(self):
        with pytest.raises(ValueError):
            parse_badugi_range("pat-3", "badugi")
        with pytest.raises(ValueError):
            parse_badugi_range("pat-100", "badugi")

    def test_invalid(self):
        with pytest.raises(ValueError):
            parse_badugi_range("garbage", "badugi")


class TestLooksLikeRange:
    def test_keywords(self):
        assert looks_like_badugi_range("random")
        assert looks_like_badugi_range("any")
        assert looks_like_badugi_range("nuts")
        assert looks_like_badugi_range("pat")
        assert looks_like_badugi_range("pat-wheel")
        assert looks_like_badugi_range("pat-7")
        assert looks_like_badugi_range("pat-9")

    def test_specific_not_range(self):
        assert not looks_like_badugi_range("As2h3d4c")
        assert not looks_like_badugi_range("xxxxxxxx")


class TestSamplers:
    def setup_method(self):
        self.rng = random.Random(42)

    def test_pat_4_always_nuts(self):
        """pat-4 應永遠是 A-2-3-4 rainbow（4 種 rank、4 種 suit）。"""
        s = PatBadugiSampler(4)
        for _ in range(30):
            cards = s.sample(ALL_CARDS, self.rng)
            assert cards is not None
            ranks = sorted(c[0] for c in cards)
            assert ranks == ["2", "3", "4", "A"]
            suits = set(c[1] for c in cards)
            assert len(suits) == 4

    def test_pat_9_unpaired_rainbow_max_9(self):
        s = PatBadugiSampler(9)
        for _ in range(30):
            cards = s.sample(ALL_CARDS, self.rng)
            assert cards is not None
            ranks = [c[0] for c in cards]
            assert len(set(ranks)) == 4  # unpaired
            suits = set(c[1] for c in cards)
            assert len(suits) == 4  # rainbow
            # max rank ≤ 9（A=1）
            from poker_equity.core.badugi_range import _RANK_VALUE_LOW
            assert max(_RANK_VALUE_LOW[r] for r in ranks) <= 9

    def test_pat_wheel_badacey_qualifies(self):
        """pat-wheel = 5 張 ≤5 unpaired，含 4-card Badugi。"""
        s = PatBadaceySampler(5)
        for _ in range(30):
            cards = s.sample(ALL_CARDS, self.rng)
            assert cards is not None
            assert len(cards) == 5
            ranks = [c[0] for c in cards]
            assert len(set(ranks)) == 5  # unpaired
            from poker_equity.core.badugi_range import _RANK_VALUE_LOW
            assert max(_RANK_VALUE_LOW[r] for r in ranks) <= 5

    def test_pat_7_badeucey_no_a_no_straight(self):
        """Badeucey pat-7 = 5 張 ≤7、無 A、unpaired、無順無同花。"""
        s = PatBadeuceySampler(7)
        for _ in range(30):
            cards = s.sample(ALL_CARDS, self.rng)
            assert cards is not None
            ranks = [c[0] for c in cards]
            # 不含 A
            assert "A" not in ranks
            # unpaired
            assert len(set(ranks)) == 5
            # max ≤ 7
            from poker_equity.core.badugi_range import _RANK_VALUE_HIGH_A
            vals = sorted(_RANK_VALUE_HIGH_A[r] for r in ranks)
            assert vals[-1] <= 7
            # 不全同花
            suits = set(c[1] for c in cards)
            assert len(suits) > 1


# ---- Integration ----


class TestBadugiIntegration:
    def test_nuts_beats_pat_9_at_showdown(self):
        inp = badugi_family.parse_badugi_input(
            p_hands={"p1": "nuts", "p2": "pat-9"},
            game="badugi",
            draws_left=0,
            trials=1000,
            seed=42,
        )
        r = badugi_family.calc_badugi_equity(inp)
        # nuts 永遠贏 pat-9
        assert r["results"][0]["win"] > 0.95

    def test_pat_7_beats_pat_9(self):
        inp = badugi_family.parse_badugi_input(
            p_hands={"p1": "pat-7", "p2": "pat-9"},
            game="badugi",
            draws_left=0,
            trials=1000,
            seed=42,
        )
        r = badugi_family.calc_badugi_equity(inp)
        assert r["results"][0]["win"] > 0.7

    def test_range_in_result(self):
        inp = badugi_family.parse_badugi_input(
            p_hands={"p1": "nuts", "p2": "random"},
            game="badugi",
            draws_left=3,
            trials=200,
        )
        r = badugi_family.calc_badugi_equity(inp)
        assert r["results"][0]["range"] == "pat-4"
        assert r["results"][1]["range"] == "random"


class TestBadaceyIntegration:
    def test_pat_wheel_dominates_random(self):
        inp = badugi_family.parse_badugi_input(
            p_hands={"p1": "pat-wheel", "p2": "random"},
            game="badacey",
            draws_left=3,
            trials=500,
            seed=42,
        )
        r = badugi_family.calc_badacey_equity(inp)
        assert r["results"][0]["equity"] > 0.95


class TestBadeuceyIntegration:
    def test_pat_7_dominates_random(self):
        inp = badugi_family.parse_badugi_input(
            p_hands={"p1": "pat-7", "p2": "random"},
            game="badeucey",
            draws_left=3,
            trials=500,
            seed=42,
        )
        r = badugi_family.calc_badeucey_equity(inp)
        assert r["results"][0]["equity"] > 0.85
