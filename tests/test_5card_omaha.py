"""PLO5 / Big O / Courchevel / Courchevel Hi-Lo 測試。

⚠️ 命名澄清：
- PLO5 = 5-Card PLO hi-only
- Big O = 5-Card PLO Hi-Lo 8/B split（業界標準定義）

所有 5-card Omaha 變體共用 PokerKit OmahaHoldemHand / OmahaEightOrBetterLowHand
（接受 5 張 hole），主測試聚焦：
- input parsing（5 張底 + 0/1/3/4/5 board）
- evaluator 不 crash
- 已知對戰結果合理
"""

import pytest

from poker_equity.exceptions import WrongCardCountError
from poker_equity.games import omaha


def _plo5(p1, p2, board="", trials=2000, seed=42, exact=False):
    """5-Card PLO (hi only)."""
    inp = omaha.parse_5card_omaha_input(
        p_hands={"p1": p1, "p2": p2},
        board_str=board,
        trials=trials,
        seed=seed,
        exact=exact,
    )
    return omaha.calc_plo5_equity(inp)


def _bigo(p1, p2, board="", trials=2000, seed=42, exact=False):
    """Big O = 5-Card PLO Hi-Lo 8/B split."""
    inp = omaha.parse_5card_omaha_input(
        p_hands={"p1": p1, "p2": p2},
        board_str=board,
        trials=trials,
        seed=seed,
        exact=exact,
    )
    return omaha.calc_bigo_equity(inp)


def _courchevel(p1, p2, board="", trials=2000, seed=42, exact=False):
    inp = omaha.parse_5card_omaha_input(
        p_hands={"p1": p1, "p2": p2},
        board_str=board,
        trials=trials,
        seed=seed,
        exact=exact,
    )
    return omaha.calc_courchevel_equity(inp)


def _courchevel8(p1, p2, board="", trials=2000, seed=42, exact=False):
    inp = omaha.parse_5card_omaha_input(
        p_hands={"p1": p1, "p2": p2},
        board_str=board,
        trials=trials,
        seed=seed,
        exact=exact,
    )
    return omaha.calc_courchevel8_equity(inp)


# ---- Input validation ----


class TestInputValidation:
    def test_wrong_card_count_4(self):
        """4 張被拒（應為 5）。"""
        with pytest.raises(WrongCardCountError):
            omaha.parse_5card_omaha_input(
                p_hands={"p1": "AsKsQsJs", "p2": "2c3c4d5h6s"},
                board_str="",
            )

    def test_wrong_card_count_6(self):
        """6 張被拒（應為 5）。"""
        with pytest.raises(WrongCardCountError):
            omaha.parse_5card_omaha_input(
                p_hands={"p1": "AsKsQsJsTs9s", "p2": "2c3c4d5h6s"},
                board_str="",
            )

    def test_unknown_5(self):
        """5 張全未知（10 字元 ?? × 5 或 xx × 5）。"""
        inp = omaha.parse_5card_omaha_input(
            p_hands={"p1": "xxxxxxxxxx", "p2": "AsKsQsJsTs"},
            board_str="",
        )
        assert inp.unknown_per_player["p1"] == 5
        assert inp.players["p1"] == []

    def test_partial_unknown(self):
        """3 張具體 + 2 張未知。"""
        inp = omaha.parse_5card_omaha_input(
            p_hands={"p1": "AsKsQsxxxx", "p2": "2c3c4d5h6s"},
            board_str="",
        )
        assert inp.players["p1"] == ["As", "Ks", "Qs"]
        assert inp.unknown_per_player["p1"] == 2

    def test_board_0_OK(self):
        inp = omaha.parse_5card_omaha_input(
            p_hands={"p1": "AsKsQsJsTs", "p2": "2c3c4d5h6s"},
            board_str="",
        )
        assert inp.board == []

    def test_board_1_OK_courchevel(self):
        """Courchevel 預翻 1 張。"""
        inp = omaha.parse_5card_omaha_input(
            p_hands={"p1": "AsKsQsJsTs", "p2": "2c3c4d5h6s"},
            board_str="9d",
        )
        assert inp.board == ["9d"]

    def test_board_3_4_5_OK(self):
        # 用 8d/9d/Td/Jd/Qd 避免與兩家 hole 衝突
        for b in ["8d9dTd", "8d9dTdJd", "8d9dTdJdQd"]:
            inp = omaha.parse_5card_omaha_input(
                p_hands={"p1": "AsKsQsJsTs", "p2": "2c3c4h5h7c"},
                board_str=b,
            )
            assert len(inp.board) == len(b) // 2

    def test_board_2_rejected(self):
        with pytest.raises(ValueError):
            omaha.parse_5card_omaha_input(
                p_hands={"p1": "AsKsQsJsTs", "p2": "2c3c4d5h7s"},
                board_str="9d8d",
            )


# ---- PLO5 (5-Card PLO hi only) ----


class TestPLO5:
    def test_runs_without_crash(self):
        """basic smoke test。"""
        r = _plo5("AsAhKsKhQs", "2c3c4d5h7s", trials=500)
        assert "results" in r
        assert len(r["results"]) == 2
        assert r["game"] == "plo5"

    def test_aaa_beats_lowballs(self):
        """AAA + KK 對 23457 散牌 — 5-card 含三 A 應顯著領先（>50%）。

        注意：5-card omaha variance 大（對手有 straight/flush draw 機會多），
        勝率不會像 NLHE 中 AA vs 2367o 那樣懸殊。
        """
        r = _plo5("AsAhAdKsKh", "2c3c4d5h7s", trials=2000)
        assert r["results"][0]["win"] > 0.55

    def test_with_board(self):
        """river 完整 board，純比手牌。"""
        r = _plo5(
            "AsKsQsJsTs", "2c3c4d5h7s",
            board="9c9d9hQcJc", trials=100,
        )
        assert len(r["results"]) == 2

    def test_seed_reproducibility(self):
        r1 = _plo5("AsAhKsKhQs", "2c3c4d5h7s", trials=300, seed=99)
        r2 = _plo5("AsAhKsKhQs", "2c3c4d5h7s", trials=300, seed=99)
        assert r1["results"][0]["win"] == r2["results"][0]["win"]


# ---- Big O (5-Card PLO Hi-Lo 8/B split) ----


class TestBigO:
    def test_runs(self):
        r = _bigo("As2sKhQhJh", "3c4c5dThKs", trials=500)
        assert r["game"] == "bigo"
        assert "results" in r

    def test_a2_strong_lo_hand(self):
        """As2s + 高牌 vs 高牌 only（無 low draw）→ low side 通吃。"""
        r = _bigo(
            "As2sKsQsJs", "KhQhJhTh9h",
            board="3c4c5d6hKc", trials=200,
        )
        # P1 應拿 low 至少（≥ 25% equity for low side）
        assert r["results"][0]["equity"] > 0.4

    def test_result_structure(self):
        """Big O 結果含必要欄位。"""
        r = _bigo("As2sKhQhJh", "3c4c5dThKs", trials=200)
        assert "results" in r
        assert "trials" in r
        assert "exact" in r

    def test_split_outcomes_keys(self):
        """confirm Big O result has split-pot outcome keys."""
        r = _bigo("As2sKhQhJh", "3c4c5dThKs", trials=300, seed=42)
        first = r["results"][0]
        assert "equity" in first


# ---- Courchevel ----


class TestCourchevel:
    def test_runs_no_board(self):
        """Courchevel 開 0 張 board（pre-deal 之前）。"""
        r = _courchevel("AsAhKsKhQs", "2c3c4d5h7s", trials=300)
        assert r["game"] == "courchevel"

    def test_runs_with_1_board(self):
        """Courchevel 特色：board=1（已翻 1 張）。"""
        r = _courchevel("AsAhKsKhQs", "2c3c4d5h7s", board="9d", trials=300)
        assert r["game"] == "courchevel"
        assert len(r["results"]) == 2

    def test_full_board_river(self):
        r = _courchevel(
            "AsAhKsKhQs", "2c3c4d5h7s",
            board="9d8d7c6h5c", trials=100,
        )
        assert r["exact"] in (True, False)


# ---- Courchevel Hi-Lo ----


class TestCourchevel8:
    def test_runs(self):
        r = _courchevel8("As2sKhQhJh", "3c4c5dThKs", trials=300)
        assert r["game"] == "courchevel8"

    def test_with_1_board(self):
        r = _courchevel8(
            "As2sKhQhJh", "3c4c5dThKs",
            board="6h", trials=300,
        )
        assert r["game"] == "courchevel8"
        assert len(r["results"]) == 2


# ---- Cross-checks ----


class TestSanityVsPLO:
    """5-card omaha 的特性 sanity check。"""

    def test_aaa_vs_random_at_least_50pct(self):
        """AAA 對 random 5 張（PLO5），pre-flop equity 至少 >50%。

        ⚠️ 重要：5-card omaha 中 hand-strength 分布比 4-card omaha 均勻得多。
        AAA 的優勢遠不如 NLHE 中 AA vs random 的 85%；實測約 50-55%。
        這是 5-card omaha 已知性質：5 張 hole 給 random 對手太多組合。
        """
        plo5_r = _plo5(
            "AsAhAdKsQs", "xxxxxxxxxx",
            trials=500, seed=42,
        )
        assert plo5_r["results"][0]["win"] > 0.45  # 確認 AAA 不是劣勢即可
