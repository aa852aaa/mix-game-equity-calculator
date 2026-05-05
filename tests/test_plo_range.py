"""PLO range parser + integration 測試。"""

import random

import pytest

from poker_equity.core.card import ALL_CARDS
from poker_equity.core.plo_range import (
    AADoubleSuited,
    AAKKDoubleSuited,
    PairXXSampler,
    RandomSampler,
    SpecificCombo,
    TwoPairsSampler,
    TwoRanksXXSampler,
    looks_like_plo_range,
    parse_plo_range,
)
from poker_equity.games import omaha


# ----- Parser tests -----


class TestParser:
    def test_random(self):
        s = parse_plo_range("random")
        assert isinstance(s, RandomSampler)

    def test_any(self):
        s = parse_plo_range("any")
        assert isinstance(s, RandomSampler)

    def test_aaxx(self):
        s = parse_plo_range("AAxx")
        assert isinstance(s, PairXXSampler)
        assert s.pair_rank == "A"

    def test_kkxx(self):
        s = parse_plo_range("KKxx")
        assert s.pair_rank == "K"

    def test_akxx(self):
        s = parse_plo_range("AKxx")
        assert isinstance(s, TwoRanksXXSampler)

    def test_a2xx(self):
        s = parse_plo_range("A2xx")
        assert isinstance(s, TwoRanksXXSampler)
        assert s.rank1 == "A"
        assert s.rank2 == "2"

    def test_aakk_double_pair(self):
        s = parse_plo_range("AAKK")
        assert isinstance(s, TwoPairsSampler)
        assert s.rank1 == "A"
        assert s.rank2 == "K"

    def test_aads(self):
        s = parse_plo_range("AAds")
        assert isinstance(s, AADoubleSuited)

    def test_aakkds(self):
        s = parse_plo_range("AAKKds")
        assert isinstance(s, AAKKDoubleSuited)

    def test_specific_combo(self):
        s = parse_plo_range("AsAhKsKh")
        assert isinstance(s, SpecificCombo)
        assert s.cards == ("As", "Ah", "Ks", "Kh")

    def test_invalid(self):
        with pytest.raises(ValueError):
            parse_plo_range("garbage")


# ----- Sampler tests（每個 sampler 抽 100 次，驗證所有 sample 都符合條件）-----


class TestSamplers:
    def setup_method(self):
        self.rng = random.Random(42)

    def test_random_sampler(self):
        s = RandomSampler()
        for _ in range(50):
            combo = s.sample(ALL_CARDS, self.rng)
            assert combo is not None and len(combo) == 4
            assert len(set(combo)) == 4  # 不重複

    def test_aaxx_always_has_pair(self):
        s = PairXXSampler("A")
        for _ in range(50):
            combo = s.sample(ALL_CARDS, self.rng)
            assert combo is not None
            ranks = [c[0] for c in combo]
            assert ranks.count("A") >= 2

    def test_a2xx_always_has_a_and_2(self):
        s = TwoRanksXXSampler("A", "2")
        for _ in range(50):
            combo = s.sample(ALL_CARDS, self.rng)
            assert combo is not None
            ranks = [c[0] for c in combo]
            assert "A" in ranks and "2" in ranks

    def test_aakk_always_has_aa_and_kk(self):
        s = TwoPairsSampler("A", "K")
        for _ in range(50):
            combo = s.sample(ALL_CARDS, self.rng)
            assert combo is not None
            ranks = [c[0] for c in combo]
            assert ranks.count("A") == 2 and ranks.count("K") == 2

    def test_aads_always_double_suited(self):
        s = AADoubleSuited()
        for _ in range(30):
            combo = s.sample(ALL_CARDS, self.rng)
            assert combo is not None
            ranks = [c[0] for c in combo]
            suits = [c[1] for c in combo]
            assert ranks.count("A") == 2
            # 兩 A 不同花
            a_suits = [c[1] for c in combo if c[0] == "A"]
            assert len(set(a_suits)) == 2
            # 另兩張各自 match 一個 A 的花
            non_a = [c for c in combo if c[0] != "A"]
            non_a_suits = [c[1] for c in non_a]
            assert sorted(non_a_suits) == sorted(a_suits)

    def test_aakkds_always_double_suited_pair(self):
        s = AAKKDoubleSuited()
        for _ in range(30):
            combo = s.sample(ALL_CARDS, self.rng)
            assert combo is not None
            ranks = [c[0] for c in combo]
            assert ranks.count("A") == 2 and ranks.count("K") == 2
            a_suits = sorted(c[1] for c in combo if c[0] == "A")
            k_suits = sorted(c[1] for c in combo if c[0] == "K")
            assert a_suits == k_suits  # K 與 A 雙同花配對


# ----- looks_like_plo_range -----


class TestLooksLikeRange:
    def test_specific_combo_not_range(self):
        assert not looks_like_plo_range("AsAhKsKh")

    def test_random_is_range(self):
        assert looks_like_plo_range("random")
        assert looks_like_plo_range("any")

    def test_aaxx_is_range(self):
        assert looks_like_plo_range("AAxx")

    def test_a2xx_is_range(self):
        assert looks_like_plo_range("A2xx")

    def test_aakk_is_range(self):
        assert looks_like_plo_range("AAKK")

    def test_aads_is_range(self):
        assert looks_like_plo_range("AAds")

    def test_unknown_8x_not_range(self):
        # xxxxxxxx 是 unknown，不該被 PLO range 認領
        assert not looks_like_plo_range("xxxxxxxx")


# ----- Integration with omaha module -----


class TestPLOIntegration:
    def test_aakk_ds_vs_random(self):
        """AAKK ds vs random ≈ 70%。"""
        inp = omaha.parse_omaha_input(
            p_hands={"p1": "AsAhKsKh", "p2": "random"},
            trials=2_000,
            seed=42,
        )
        r = omaha.calc_plo_equity(inp)
        p1_win = r["results"][0]["win"]
        assert 0.65 <= p1_win <= 0.75, f"AAKKds vs random p1.win={p1_win}"

    def test_aads_vs_a2xx(self):
        """AAds vs A2xx：AAds 強。"""
        inp = omaha.parse_omaha_input(
            p_hands={"p1": "AAds", "p2": "A2xx"},
            trials=1_500,
            seed=42,
        )
        r = omaha.calc_plo_equity(inp)
        p1_win = r["results"][0]["win"]
        assert p1_win > 0.55, f"AAds vs A2xx p1.win={p1_win}"

    def test_specific_unchanged(self):
        """Specific hand 仍正常。"""
        inp = omaha.parse_omaha_input(
            p_hands={"p1": "AsAhKsKh", "p2": "QcQdJcJd"},
            trials=1_000,
            seed=42,
        )
        r = omaha.calc_plo_equity(inp)
        assert r["results"][0]["range"] == ""
        assert r["results"][1]["range"] == ""

    def test_range_in_result(self):
        """Result hand 顯示 range 字串。"""
        inp = omaha.parse_omaha_input(
            p_hands={"p1": "AsAhKsKh", "p2": "AAxx"},
            trials=500,
            seed=42,
        )
        r = omaha.calc_plo_equity(inp)
        assert r["results"][1]["hand"] == "AAxx"
        assert r["results"][1]["range"] == "AAxx"


class TestLO8Integration:
    def test_lo8_range_aa23_vs_a2xx(self):
        """LO8: AA23 vs A2xx specific vs range。"""
        inp = omaha.parse_omaha_input(
            p_hands={"p1": "AsAh2s3h", "p2": "A2xx"},
            trials=1_500,
            seed=42,
        )
        r = omaha.calc_lo8_equity(inp)
        p1_eq = r["results"][0]["equity"]
        # AA23 是怪獸，應該領先 A2xx
        assert p1_eq > 0.6, f"AA23 vs A2xx p1.eq={p1_eq}"

    def test_lo8_random_baseline(self):
        """LO8 A2xx vs random baseline。"""
        inp = omaha.parse_omaha_input(
            p_hands={"p1": "A2xx", "p2": "random"},
            trials=1_500,
            seed=42,
        )
        r = omaha.calc_lo8_equity(inp)
        # A2xx 含 nut low draw，應領先 random PLO8
        p1_eq = r["results"][0]["equity"]
        assert p1_eq > 0.5, f"A2xx vs random p1.eq={p1_eq}"
