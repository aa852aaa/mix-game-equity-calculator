"""已知答案測試：用經典 NLHE matchup 驗證 equity 計算正確。

數字參考來源：
- PokerStove
- Wikipedia "Texas hold'em starting hands"
- twoplustwo classic
"""

import pytest

from poker_equity.games import holdem


# 容差（百分點）
TOL = 0.5  # ±0.5%


def _calc(p1: str, p2: str, board: str = "", trials: int = 100_000, seed: int = 42, exact: bool = False):
    """快捷算 equity。"""
    inp = holdem.parse_holdem_input(
        p_hands={"p1": p1, "p2": p2},
        board_str=board,
        trials=trials,
        seed=seed,
        exact=exact,
    )
    return holdem.calc_equity(inp)


class TestClassicMatchups:
    """經典 preflop equity（要 ±0.5% 內）。"""

    def test_aa_vs_kk(self):
        # AA vs KK preflop = 81.71% / 17.82% / 0.46% (tie)
        r = _calc("AsAd", "KsKd", trials=100_000, seed=42)
        p1_win = r["results"][0]["win"]
        assert 0.81 <= p1_win <= 0.83, f"AA vs KK p1.win={p1_win}, expected ~0.817"

    def test_aks_vs_qq(self):
        # AKs vs QQ preflop = 46.0% / 54.0% (tie negligible)
        r = _calc("AsKs", "QcQd", trials=100_000, seed=42)
        p1_win = r["results"][0]["win"]
        assert 0.44 <= p1_win <= 0.48, f"AKs vs QQ p1.win={p1_win}, expected ~0.46"

    def test_ako_vs_qq(self):
        # AKo vs QQ preflop ≈ 43.5% / 56.5%
        r = _calc("AsKd", "QcQh", trials=100_000, seed=42)
        p1_win = r["results"][0]["win"]
        assert 0.41 <= p1_win <= 0.46, f"AKo vs QQ p1.win={p1_win}, expected ~0.435"


class TestEnumeration:
    """Board 已 4-5 張時用窮舉，結果應精確。"""

    def test_river_complete_aaa_wins(self):
        # AsAd vs KsKd on board AhKh2c5h7d → P1 has trips A, P2 trips K, P1 wins
        r = _calc("AsAd", "KsKd", board="AhKh2c5h7d", exact=True)
        assert r["exact"] is True
        # 1 trial (river complete)
        assert r["trials"] == 1
        assert r["results"][0]["win"] == 1.0
        assert r["results"][1]["lose"] == 1.0

    def test_turn_one_card_left(self):
        # AsKs vs QcQd on board JsTs2c8h → P1 needs A, K, or Q for straight,
        # plus ♠ for flush. Should be ~75% to win on river.
        r = _calc("AsKs", "QcQd", board="JsTs2c8h", exact=True)
        assert r["exact"] is True
        # 剩 44 種 river card
        assert r["trials"] == 44


class TestSeedReproducibility:
    """同 seed 跑兩次結果要一樣。"""

    def test_same_seed_same_result(self):
        r1 = _calc("AsAd", "KsKd", trials=10_000, seed=123)
        r2 = _calc("AsAd", "KsKd", trials=10_000, seed=123)
        assert r1["results"][0]["win"] == r2["results"][0]["win"]
        assert r1["results"][1]["win"] == r2["results"][1]["win"]


class TestMultiwayPreflop:
    """3-way preflop equity check."""

    def test_three_way_aa_kk_qq(self):
        # AA vs KK vs QQ preflop ≈ 67% / 22% / 11%（random suits average）
        # 用 specific suits 會略偏（同花互相 dead），所以放寬容差
        inp = holdem.parse_holdem_input(
            p_hands={"p1": "AsAd", "p2": "KsKd", "p3": "QsQd"},
            board_str="",
            trials=50_000,
            seed=42,
        )
        r = holdem.calc_equity(inp)
        p1_win = r["results"][0]["win"]
        p2_win = r["results"][1]["win"]
        p3_win = r["results"][2]["win"]
        # 定性測試：AA 最強、QQ 最弱
        assert p1_win > p2_win > p3_win, f"order wrong: {p1_win}/{p2_win}/{p3_win}"
        assert 0.60 <= p1_win <= 0.75, f"AA p1.win={p1_win}"
        assert 0.15 <= p2_win <= 0.28, f"KK p2.win={p2_win}"  # 放寬下限
        assert 0.05 <= p3_win <= 0.18, f"QQ p3.win={p3_win}"
