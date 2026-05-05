"""Hand Range 集成測試：range 參與 Holdem equity 計算。"""

import pytest

from poker_equity.games import holdem


def _calc(p1: str, p2: str, board: str = "", trials: int = 5000, seed: int = 42):
    inp = holdem.parse_holdem_input(
        p_hands={"p1": p1, "p2": p2},
        board_str=board,
        trials=trials,
        seed=seed,
    )
    return holdem.calc_equity(inp)


class TestRangeRecognition:
    def test_range_str_in_result(self):
        """Result 應顯示 range 字串。"""
        r = _calc("AsAd", "QQ+", trials=500)
        assert r["results"][1]["hand"] == "QQ+"
        # QQ+ = QQ + KK + AA = 3 × 6 = 18 combos（未扣除 P1 衝突，sampler 看 raw 數）
        assert r["results"][1]["range_combos"] == 18

    def test_specific_unchanged(self):
        """Specific hand 不變。"""
        r = _calc("AsAd", "KsKd", trials=500)
        assert r["results"][1]["hand"] == "KsKd"
        assert r["results"][1]["range_combos"] == 0

    def test_unknown_works_same(self):
        """xxxx 仍正常。"""
        r = _calc("AsAd", "xxxx", trials=500)
        assert r["results"][1]["unknown_cards"] == 2
        assert r["results"][1]["range_combos"] == 0


class TestRangeEquityValues:
    def test_aks_vs_qq_plus(self):
        """AKs vs QQ+ ≈ 30-37%（被 dominate）。"""
        r = _calc("AsKs", "QQ+", trials=10_000)
        p1_win = r["results"][0]["win"]
        assert 0.27 <= p1_win <= 0.40, f"AKs vs QQ+ p1.win={p1_win}"

    def test_aa_vs_3bet_range(self):
        """AA vs (QQ+, AKs, AKo) ≈ 78-83%。"""
        r = _calc("AsAd", "QQ+, AKs, AKo", trials=10_000)
        p1_win = r["results"][0]["win"]
        assert 0.76 <= p1_win <= 0.84, f"AA vs 3bet range p1.win={p1_win}"

    def test_aa_vs_random(self):
        """AA vs random ≈ 85%（同 unknown 的結果）。"""
        r = _calc("AsAd", "random", trials=10_000)
        p1_win = r["results"][0]["win"]
        assert 0.82 <= p1_win <= 0.88, f"AA vs random p1.win={p1_win}"


class TestRangeVsRange:
    def test_premium_vs_premium(self):
        """JJ+ vs (AKs, AKo, QQ+) ≈ 50/50。"""
        r = _calc("JJ+", "AKs, AKo, QQ+", trials=5_000)
        p1_win = r["results"][0]["win"]
        # 50/50 ± 5%
        assert 0.45 <= p1_win <= 0.58, f"JJ+ vs range p1.win={p1_win}"


class TestRangeWithBoard:
    def test_range_on_flop(self):
        """range vs specific on flop。"""
        # AKs in QQ+ range vs flop K-7-2
        # 對 KK / QQ: AKs 已成 top pair（K kicker） → 領先 KK / 領先 QQ
        # 對 AA: 還落後
        r = _calc("AsKs", "QQ+", board="Kh7c2d", trials=5_000)
        p1_win = r["results"][0]["win"]
        # 應該領先（對 24 combos 中 QQ KK 多數），預期 60%+
        assert p1_win > 0.50, f"AKs vs QQ+ on K72 p1.win={p1_win}"


class TestEdgeCases:
    def test_three_way_with_range(self):
        """3 人池：specific vs range vs unknown。"""
        inp = holdem.parse_holdem_input(
            p_hands={"p1": "AsAd", "p2": "QQ+", "p3": "xxxx"},
            trials=3_000,
            seed=42,
        )
        r = holdem.calc_equity(inp)
        # AA 應該領先（vs QQ+ 大致勝、vs random 大幅勝）
        p1_eq = r["results"][0]["win"] + r["results"][0]["tie"] / 2
        assert p1_eq > 0.55, f"AA in 3-way p1.eq={p1_eq}"
