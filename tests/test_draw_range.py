"""Draw range parser + integration 測試。"""

import random

import pytest

from poker_equity.core.card import ALL_CARDS
from poker_equity.core.draw_range import (
    PatNSampler,
    RandomDrawSampler,
    XCardToNSampler,
    _gen_pat_n_rank_tuples,
    _gen_xcard_to_n_rank_tuples,
    _is_pat_n,
    _rank_value_27,
    looks_like_draw_range,
    parse_draw_range,
)
from poker_equity.games import draw_27


class TestRankTuples:
    def test_pat_7_has_4_tuples(self):
        """pat-7 合法 rank-tuple：2-3-4-5-7、2-3-4-6-7、2-3-5-6-7、2-4-5-6-7（除 3-4-5-6-7 順子）。"""
        tuples = _gen_pat_n_rank_tuples(7)
        assert len(tuples) == 4
        for t in tuples:
            assert "7" in t  # 必含 7
            assert len(set(t)) == 5  # unpaired

    def test_pat_8_has_14_tuples(self):
        tuples = _gen_pat_n_rank_tuples(8)
        assert len(tuples) == 14

    def test_no_straights(self):
        """所有 pat-N tuples 不可為順子。"""
        for n in [7, 8, 9]:
            for t in _gen_pat_n_rank_tuples(n):
                vals = sorted(_rank_value_27(r) for r in t)
                # 排除順子：max-min == 4 且 5 個 unique
                if vals[-1] - vals[0] == 4 and len(set(vals)) == 5:
                    pytest.fail(f"pat-{n} 含順子 tuple: {t}")


class TestParser:
    def test_random(self):
        s = parse_draw_range("random")
        assert isinstance(s, RandomDrawSampler)

    def test_pat_7(self):
        s = parse_draw_range("pat-7")
        assert isinstance(s, PatNSampler)
        assert s.n == 7

    def test_pat_8(self):
        s = parse_draw_range("pat-8")
        assert s.n == 8

    def test_1card_to_7(self):
        s = parse_draw_range("1card-to-7")
        assert isinstance(s, XCardToNSampler)
        assert s.x == 1
        assert s.n == 7

    def test_2card_to_8(self):
        s = parse_draw_range("2card-to-8")
        assert s.x == 2
        assert s.n == 8

    def test_invalid(self):
        with pytest.raises(ValueError):
            parse_draw_range("garbage")

    def test_pat_out_of_range(self):
        with pytest.raises(ValueError):
            parse_draw_range("pat-100")


class TestSamplers:
    def setup_method(self):
        self.rng = random.Random(42)

    def test_pat_7_always_pat_7(self):
        """所有 pat-7 sample 都應該是 pat-7（最高 = 7、unpaired、no straight no flush）。"""
        s = PatNSampler(7)
        for _ in range(50):
            combo = s.sample(ALL_CARDS, self.rng)
            assert combo is not None
            assert _is_pat_n(list(combo), 7)

    def test_pat_8_always_pat_8(self):
        s = PatNSampler(8)
        for _ in range(50):
            combo = s.sample(ALL_CARDS, self.rng)
            assert combo is not None
            assert _is_pat_n(list(combo), 8)

    def test_random_sampler(self):
        s = RandomDrawSampler()
        for _ in range(50):
            combo = s.sample(ALL_CARDS, self.rng)
            assert combo is not None and len(combo) == 5
            assert len(set(combo)) == 5  # 不重複

    def test_1card_to_7_correct_structure(self):
        """1card-to-7 應有 4 張 ≤7 + 1 張 high（A 或 ≥8）。"""
        s = XCardToNSampler(x=1, n=7)
        for _ in range(50):
            combo = s.sample(ALL_CARDS, self.rng)
            assert combo is not None
            ranks = [c[0] for c in combo]
            low_count = sum(1 for r in ranks if r != "A" and _rank_value_27(r) <= 7)
            high_count = sum(1 for r in ranks if r == "A" or _rank_value_27(r) > 7)
            assert low_count == 4 and high_count == 1


class TestLooksLikeRange:
    def test_random(self):
        assert looks_like_draw_range("random")
        assert looks_like_draw_range("any")

    def test_pat(self):
        assert looks_like_draw_range("pat-7")
        assert looks_like_draw_range("pat-8")

    def test_xcard(self):
        assert looks_like_draw_range("1card-to-7")
        assert looks_like_draw_range("2card-to-8")

    def test_specific_not_range(self):
        assert not looks_like_draw_range("2c3d4s5h7c")

    def test_unknown_not_range(self):
        assert not looks_like_draw_range("xxxxxxxxxx")


class TestIntegration:
    def test_pat_number_one_beats_pat9_at_showdown(self):
        """draws=0：pat-7 永遠贏 pat-9。"""
        inp = draw_27.parse_draw_input(
            p_hands={"p1": "2c3d4s5h7c", "p2": "pat-9"},
            draws_left=0,
            max_draws=3,
            trials=1000,
            seed=42,
        )
        r = draw_27.calc_27_draw_equity(inp, "27td")
        p1_win = r["results"][0]["win"]
        # 7-low 永遠贏 9-low
        assert p1_win > 0.95, f"pat-7 vs pat-9 at showdown: p1.win={p1_win}"

    def test_pat_7_vs_pat_8_showdown(self):
        """draws=0：pat-7 永遠贏 pat-8。"""
        inp = draw_27.parse_draw_input(
            p_hands={"p1": "pat-7", "p2": "pat-8"},
            draws_left=0,
            max_draws=3,
            trials=500,
            seed=42,
        )
        r = draw_27.calc_27_draw_equity(inp, "27td")
        # pat-7 必贏（7-low > 8-low）
        assert r["results"][0]["win"] == 1.0

    def test_range_in_result(self):
        inp = draw_27.parse_draw_input(
            p_hands={"p1": "2c3d4s5h7c", "p2": "pat-9"},
            draws_left=0,
            max_draws=3,
            trials=100,
        )
        r = draw_27.calc_27_draw_equity(inp, "27td")
        assert r["results"][1]["range"] == "pat-9"
        assert r["results"][1]["hand"] == "pat-9"

    def test_random_works(self):
        inp = draw_27.parse_draw_input(
            p_hands={"p1": "2c3d4s5h7c", "p2": "random"},
            draws_left=3,
            max_draws=3,
            trials=500,
            seed=42,
        )
        r = draw_27.calc_27_draw_equity(inp, "27td")
        # Number One vs random：應幾乎必贏
        assert r["results"][0]["win"] > 0.90
