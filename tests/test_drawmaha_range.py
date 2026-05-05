"""Drawmaha 27/Badugi 變體專屬 range 測試（hand_side='27'/'badugi'）。"""

import random

import pytest

from poker_equity.core.card import ALL_CARDS
from poker_equity.core.drawmaha_badugi_range import (
    PatBadugiHoleSampler,
    RandomBadugiHoleSampler,
    looks_like_drawmaha_badugi_range,
    parse_drawmaha_badugi_range,
)
from poker_equity.games import drawmaha


# ---- Drawmaha Badugi range parser ----


class TestBadugiRangeParser:
    def test_random(self):
        s = parse_drawmaha_badugi_range("random")
        assert isinstance(s, RandomBadugiHoleSampler)

    def test_nuts(self):
        s = parse_drawmaha_badugi_range("nuts")
        assert isinstance(s, PatBadugiHoleSampler)
        assert s.threshold == 4

    def test_pat_wheel(self):
        s = parse_drawmaha_badugi_range("pat-wheel")
        assert s.threshold == 4

    def test_pat_alias_to_9(self):
        s = parse_drawmaha_badugi_range("pat")
        assert s.threshold == 9

    def test_pat_5_to_13(self):
        for n in (4, 5, 7, 9, 13):
            s = parse_drawmaha_badugi_range(f"pat-{n}")
            assert s.threshold == n

    def test_invalid_pat_3(self):
        with pytest.raises(ValueError):
            parse_drawmaha_badugi_range("pat-3")

    def test_invalid_pat_14(self):
        with pytest.raises(ValueError):
            parse_drawmaha_badugi_range("pat-14")

    def test_invalid(self):
        with pytest.raises(ValueError):
            parse_drawmaha_badugi_range("garbage")


class TestBadugiLooksLike:
    def test_keywords(self):
        assert looks_like_drawmaha_badugi_range("random")
        assert looks_like_drawmaha_badugi_range("nuts")
        assert looks_like_drawmaha_badugi_range("pat-wheel")
        assert looks_like_drawmaha_badugi_range("pat")
        assert looks_like_drawmaha_badugi_range("pat-7")

    def test_specific_not_range(self):
        assert not looks_like_drawmaha_badugi_range("AsKsQsJsTs")
        assert not looks_like_drawmaha_badugi_range("xxxxxxxxxx")


# ---- Badugi sampler 行為 ----


class TestPatBadugiHoleSampler:
    def setup_method(self):
        self.rng = random.Random(42)

    def test_pat_4_always_a234_rainbow(self):
        """pat-4: 4 張 A-2-3-4 rainbow + 第 5 張任意。"""
        s = PatBadugiHoleSampler(threshold=4)
        for _ in range(20):
            cards = s.sample(ALL_CARDS, self.rng)
            assert cards is not None
            assert len(cards) == 5
            ranks = [c[0] for c in cards]
            # 必含 A, 2, 3, 4
            for r in ["A", "2", "3", "4"]:
                assert r in ranks

    def test_pat_7_max_rank_le_7(self):
        """pat-7: 4 張 Badugi 中 max rank ≤ 7（A=1）。"""
        s = PatBadugiHoleSampler(threshold=7)
        for _ in range(20):
            cards = s.sample(ALL_CARDS, self.rng)
            assert cards is not None
            # 找 4-card Badugi 子集（rainbow + unpaired）+ max ≤ 7
            from itertools import combinations
            from poker_equity.core.drawmaha_badugi_range import _RANK_VALUE_LOW
            found_pat = False
            for sub in combinations(cards, 4):
                ranks_sub = [c[0] for c in sub]
                suits_sub = [c[1] for c in sub]
                if (len(set(ranks_sub)) == 4
                        and len(set(suits_sub)) == 4
                        and max(_RANK_VALUE_LOW[r] for r in ranks_sub) <= 7):
                    found_pat = True
                    break
            assert found_pat, f"pat-7 sample {cards} 應含 4-card Badugi ≤7"


# ---- Drawmaha 27 變體 range routing ----


class TestDrawmaha27RangeRouting:
    def test_pat_7_routes_to_27_sampler(self):
        """hand_side='27' 時 'pat-7' 被路由到 draw_range（27 PatNSampler）。"""
        from poker_equity.games.drawmaha import _try_parse_drawmaha_range
        from poker_equity.core.draw_range import PatNSampler
        s, label = _try_parse_drawmaha_range("pat-7", "27")
        assert s is not None
        assert isinstance(s, PatNSampler)
        assert s.n == 7

    def test_1card_to_7_routes_to_27_sampler(self):
        from poker_equity.games.drawmaha import _try_parse_drawmaha_range
        from poker_equity.core.draw_range import XCardToNSampler
        s, label = _try_parse_drawmaha_range("1card-to-7", "27")
        assert s is not None
        assert isinstance(s, XCardToNSampler)

    def test_random_works_in_27(self):
        from poker_equity.games.drawmaha import _try_parse_drawmaha_range
        s, label = _try_parse_drawmaha_range("random", "27")
        assert s is not None  # 任何 variant 都接 random


# ---- Drawmaha Badugi 變體 range routing ----


class TestDrawmahaBadugiRangeRouting:
    def test_pat_7_routes_to_badugi_sampler(self):
        """hand_side='badugi' 時 'pat-7' 被路由到 drawmaha_badugi_range。"""
        from poker_equity.games.drawmaha import _try_parse_drawmaha_range
        s, label = _try_parse_drawmaha_range("pat-7", "badugi")
        assert s is not None
        assert isinstance(s, PatBadugiHoleSampler)
        assert s.threshold == 7

    def test_nuts_routes_to_badugi_pat4(self):
        from poker_equity.games.drawmaha import _try_parse_drawmaha_range
        s, label = _try_parse_drawmaha_range("nuts", "badugi")
        assert s is not None
        assert isinstance(s, PatBadugiHoleSampler)
        assert s.threshold == 4


# ---- Drawmaha hi variant 不受影響 ----


class TestDrawmahaHiRangeUnchanged:
    def test_pat_7_not_routed_in_hi(self):
        """hand_side='hi' 時 'pat-7' 不被當 range（looks_like_5card_draw_range = False）。"""
        from poker_equity.games.drawmaha import _try_parse_drawmaha_range
        s, label = _try_parse_drawmaha_range("pat-7", "hi")
        assert s is None  # hi 變體不接受 27/badugi syntax

    def test_AAxxx_works_in_hi(self):
        from poker_equity.games.drawmaha import _try_parse_drawmaha_range
        s, label = _try_parse_drawmaha_range("AAxxx", "hi")
        assert s is not None
        assert label == "AAxxx"

    def test_trips_plus_works_in_hi(self):
        from poker_equity.games.drawmaha import _try_parse_drawmaha_range
        s, label = _try_parse_drawmaha_range("trips+", "hi")
        assert s is not None


# ---- 5-card omaha syntax 跨變體 fallback ----


class TestSharedSyntaxFallback:
    def test_AAxxx_works_in_27(self):
        """5-card omaha syntax 在 27 變體也能用作 fallback。"""
        from poker_equity.games.drawmaha import _try_parse_drawmaha_range
        s, label = _try_parse_drawmaha_range("AAxxx", "27")
        assert s is not None

    def test_AAxxx_works_in_badugi(self):
        """5-card omaha syntax 在 badugi 變體也能用作 fallback。"""
        from poker_equity.games.drawmaha import _try_parse_drawmaha_range
        s, label = _try_parse_drawmaha_range("AAxxx", "badugi")
        assert s is not None


# ---- Integration: 整個 calc 跑通 ----


class TestDrawmaha27Integration:
    def test_pat_7_vs_random_27_variant(self):
        """drawmaha 27: pat-7 (27 made-hand) vs random。"""
        inp = drawmaha.parse_drawmaha_input(
            p_hands={"p1": "pat-7", "p2": "random"},
            board_str="9d8d2c",  # flop（避開低牌花卡衝突）
            draws_left=1,
            hand_side="27",
            trials=200,
            seed=42,
        )
        r = drawmaha.calc_drawmaha_equity(inp)
        assert r["results"][0]["range"] == "pat-7"
        # pat-7 在 hand side 27 中是強 lo hand → 應拿 hand half
        assert r["results"][0]["hand_win_rate"] > 0.5

    def test_pat_8_vs_random_27(self):
        inp = drawmaha.parse_drawmaha_input(
            p_hands={"p1": "pat-8", "p2": "random"},
            board_str="",
            draws_left=1,
            hand_side="27",
            trials=200,
            seed=42,
        )
        r = drawmaha.calc_drawmaha_equity(inp)
        assert r["results"][0]["range"] == "pat-8"


class TestDrawmahaBadugiIntegration:
    def test_nuts_vs_random_badugi(self):
        """drawmaha badugi: nuts (4-card Badugi A234 rainbow) vs random。"""
        inp = drawmaha.parse_drawmaha_input(
            p_hands={"p1": "nuts", "p2": "random"},
            board_str="9d8d7d",
            draws_left=1,
            hand_side="badugi",
            trials=200,
            seed=42,
        )
        r = drawmaha.calc_drawmaha_equity(inp)
        assert r["results"][0]["range"] == "pat-4"
        # nuts 4-card Badugi vs random → hand side 必贏
        assert r["results"][0]["hand_win_rate"] > 0.85

    def test_pat_7_badugi_dominates(self):
        """drawmaha badugi: pat-7 vs random → hand side 強。"""
        inp = drawmaha.parse_drawmaha_input(
            p_hands={"p1": "pat-7", "p2": "random"},
            board_str="",
            draws_left=1,
            hand_side="badugi",
            trials=200,
            seed=42,
        )
        r = drawmaha.calc_drawmaha_equity(inp)
        assert r["results"][0]["range"] == "pat-7"
        # pat-7 4-card Badugi 對 random 應大幅領先 hand side
        assert r["results"][0]["hand_win_rate"] > 0.7


# ---- Reproducibility ----


class TestReproducibility:
    def test_drawmaha_27_seed(self):
        for hand_side, range_str in [("27", "pat-7"), ("badugi", "nuts")]:
            inp1 = drawmaha.parse_drawmaha_input(
                p_hands={"p1": range_str, "p2": "random"},
                board_str="",
                draws_left=1,
                hand_side=hand_side,
                trials=100,
                seed=99,
            )
            r1 = drawmaha.calc_drawmaha_equity(inp1)
            inp2 = drawmaha.parse_drawmaha_input(
                p_hands={"p1": range_str, "p2": "random"},
                board_str="",
                draws_left=1,
                hand_side=hand_side,
                trials=100,
                seed=99,
            )
            r2 = drawmaha.calc_drawmaha_equity(inp2)
            assert r1["results"][0]["equity"] == r2["results"][0]["equity"]
