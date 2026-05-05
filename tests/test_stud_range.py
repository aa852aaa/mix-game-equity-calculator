"""Stud range parser + integration 測試。"""

import random

import pytest

from poker_equity.core.card import ALL_CARDS, parse_stud_hand, make_stud_hand
from poker_equity.core.stud_range import (
    BigDownRange,
    LowDownRange,
    PairDownRange,
    WheelDownRange,
    looks_like_stud_down_range,
    parse_stud_down_range,
)
from poker_equity.games import stud


# ----- Parser -----


class TestParser:
    def test_low(self):
        s = parse_stud_down_range("low")
        assert isinstance(s, LowDownRange)

    def test_wheel(self):
        s = parse_stud_down_range("wheel")
        assert isinstance(s, WheelDownRange)

    def test_big(self):
        s = parse_stud_down_range("big")
        assert isinstance(s, BigDownRange)

    def test_pair(self):
        s = parse_stud_down_range("pair")
        assert isinstance(s, PairDownRange)

    def test_any_returns_none(self):
        """any/random alias → None（讓 unknown 處理）。"""
        assert parse_stud_down_range("any") is None
        assert parse_stud_down_range("random") is None

    def test_invalid(self):
        with pytest.raises(ValueError):
            parse_stud_down_range("garbage")


class TestLooksLikeRange:
    def test_keywords(self):
        for kw in ["low", "wheel", "big", "pair", "any", "random"]:
            assert looks_like_stud_down_range(kw)

    def test_not_keyword(self):
        assert not looks_like_stud_down_range("AsKs")
        assert not looks_like_stud_down_range("xx")


# ----- StudHand 解析 -----


class TestStudHandParser:
    def test_parse_keyword_low(self):
        sh = parse_stud_hand("(low)Qc")
        assert sh.down_range is not None
        assert isinstance(sh.down_range, LowDownRange)
        assert sh.up == ["Qc"]
        assert sh.unknown_down == 2  # 預設第三街抽 2 張

    def test_parse_keyword_pair(self):
        sh = parse_stud_hand("(pair)Kd")
        assert sh.down_range is not None
        assert sh.up == ["Kd"]

    def test_str_shows_keyword(self):
        sh = parse_stud_hand("(low)Qc")
        assert str(sh) == "(low)Qc"

    def test_make_with_keyword(self):
        sh = make_stud_hand("low", "Qc")
        assert sh.down_range is not None
        assert isinstance(sh.down_range, LowDownRange)

    def test_specific_unchanged(self):
        sh = parse_stud_hand("(AsKs)Qc")
        assert sh.down_range is None
        assert sh.down == ["As", "Ks"]


# ----- Sampler ground truth -----


class TestSamplers:
    def setup_method(self):
        self.rng = random.Random(42)

    def test_low_all_low_unpaired(self):
        s = LowDownRange()
        for _ in range(50):
            sample = s.sample(ALL_CARDS, ["Qc"], [], 2, self.rng)
            assert sample is not None
            ranks = [c[0] for c in sample]
            for r in ranks:
                assert r in "A2345678"
            assert len(set(ranks)) == 2  # unpaired

    def test_wheel_only_wheel_cards(self):
        s = WheelDownRange()
        for _ in range(50):
            sample = s.sample(ALL_CARDS, ["Qc"], [], 2, self.rng)
            assert sample is not None
            ranks = [c[0] for c in sample]
            for r in ranks:
                assert r in "A2345"

    def test_big_only_high_cards(self):
        s = BigDownRange()
        for _ in range(50):
            sample = s.sample(ALL_CARDS, ["8c"], [], 2, self.rng)
            assert sample is not None
            ranks = [c[0] for c in sample]
            for r in ranks:
                assert r in "JQKA"

    def test_pair_one_matches_up(self):
        s = PairDownRange()
        for _ in range(50):
            sample = s.sample(ALL_CARDS, ["Kc"], [], 2, self.rng)
            assert sample is not None
            ranks = [c[0] for c in sample]
            assert "K" in ranks  # 至少一張 K（與 Kc 成 split pair）

    def test_pair_no_up_returns_none(self):
        """沒明牌時 pair sampler 無法工作。"""
        s = PairDownRange()
        result = s.sample(ALL_CARDS, [], [], 2, self.rng)
        assert result is None


# ----- Integration -----


class TestRazzIntegration:
    def test_a23_specific_vs_low_range(self):
        """A23 領先 random low（兩家都低，但 A23 是頂級起手）。"""
        inp = stud.parse_stud_input(
            shorthand={"p1": "(2c3d)Ah", "p2": "(low)Qc"},
            trials=1000,
            seed=42,
        )
        r = stud.calc_razz_equity(inp)
        # 兩家都 low 起手，A23 略強
        p1_win = r["results"][0]["win"]
        assert p1_win > 0.6, f"A23 vs (low) p1.win={p1_win}"

    def test_wheel_beats_random(self):
        inp = stud.parse_stud_input(
            shorthand={"p1": "(wheel)4h", "p2": "(xx)Qc"},
            trials=1000,
            seed=42,
        )
        r = stud.calc_razz_equity(inp)
        p1_win = r["results"][0]["win"]
        assert p1_win > 0.65, f"wheel vs random p1.win={p1_win}"


class TestStudHighIntegration:
    def test_pair_beats_big_unpaired(self):
        """Split pair (high) 領先 big unpaired draw。"""
        inp = stud.parse_stud_input(
            shorthand={"p1": "(pair)Kc", "p2": "(big)9d"},
            trials=1000,
            seed=42,
        )
        r = stud.calc_stud_equity(inp)
        # split pair K 在 stud high 領先 big unpaired
        p1_win = r["results"][0]["win"]
        assert p1_win > 0.6, f"pair vs big p1.win={p1_win}"


class TestStud8Integration:
    def test_low_starting_dominates_random(self):
        """Low starting hand 在 stud8 應該領先 random。"""
        inp = stud.parse_stud_input(
            shorthand={"p1": "(low)Ac", "p2": "(xx)9h"},
            trials=1000,
            seed=42,
        )
        r = stud.calc_stud8_equity(inp)
        p1_eq = r["results"][0]["equity"]
        assert p1_eq > 0.55, f"low vs random p1.eq={p1_eq}"
